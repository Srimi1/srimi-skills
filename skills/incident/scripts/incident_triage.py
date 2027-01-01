#!/usr/bin/env python3
"""Read-only incident triage: secret-safe log/traceback parser and suspect-commit correlator."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

REDACTED = "<REDACTED>"

REDACTION_PATTERNS = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,'\"]+"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"), rf"\1{REDACTED}"),
    (re.compile(r"\b(?:sk-ant-|sk-or-v1-|sk-proj-|sk_live_|rk_live_|sk-|ghp_|github_pat_|AKIA|ASIA|AIza|xox[abprs]-)[A-Za-z0-9_\-]{12,}"), REDACTED),
    (re.compile(r"((?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|rediss?)://[^\s:/@'\"]+:)([^\s@/'\"]+)(@)"), rf"\1{REDACTED}\3"),
    (re.compile(r"""(?i)\b(password|passwd|pwd|secret|token|api[_\-]?key|access[_\-]?key)(['"]?\s*[:=]\s*['"]?)([^\s,'";}&]{4,})"""), rf"\1\2{REDACTED}"),
]

TIMESTAMP_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\b")
PY_FRAME_RE = re.compile(r'File\s+"([^"]+)",\s+line\s+(\d+)(?:,\s+in\s+([^\s]+))?')
JS_FRAME_RE = re.compile(r"\bat\s+(?:([^\s(]+)\s+\()?((?:[A-Za-z]:)?[^():\n]+\.(?:js|jsx|ts|tsx|mjs|cjs)):(\d+)(?::\d+)?\)?")
GO_FRAME_RE = re.compile(r"^\s*([^\s:]+\.go):(\d+)\b")
ERROR_LINE_RE = re.compile(
    r"(?:ERROR|FATAL|CRITICAL|Exception|Error:|Traceback|panic:|UnhandledPromiseRejection)",
    re.I,
)
CONFIG_DRIFT_RE = re.compile(
    r"(?:package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|requirements.*\.txt|"
    r"pyproject\.toml|poetry\.lock|go\.mod|Cargo\.toml|Dockerfile|migrations/|\.env\.example)$",
    re.I,
)


def redact_text(text):
    out = text
    for pat, repl in REDACTION_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _run_git(root, *args):
    try:
        res = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    return res.stdout


def _map_local_path(raw_path, root):
    raw_path = raw_path.strip().replace("\\", "/")
    if raw_path.startswith("file://"):
        raw_path = raw_path[7:]
    candidate = Path(raw_path)
    if candidate.is_absolute():
        try:
            rel = candidate.resolve().relative_to(root)
            if (root / rel).is_file():
                return rel.as_posix()
        except ValueError:
            pass
    # Try direct relative match or suffix match
    rel_clean = raw_path.lstrip("./")
    if rel_clean and (root / rel_clean).is_file():
        return Path(rel_clean).as_posix()
    # Try matching trailing path segments inside root
    parts = Path(rel_clean).parts
    for i in range(1, len(parts)):
        tail = "/".join(parts[i:])
        if tail and (root / tail).is_file():
            return tail
    return None


def _parse_log_text(raw_text, root):
    frames = []
    local_files = Counter()
    signatures = {}
    for lineno, raw_line in enumerate(raw_text.splitlines(), 1):
        safe_line = redact_text(raw_line).strip()
        if not safe_line:
            continue
        ts_match = TIMESTAMP_RE.search(safe_line)
        ts = ts_match.group(1) if ts_match else None

        py_m = PY_FRAME_RE.search(safe_line)
        js_m = JS_FRAME_RE.search(safe_line) if not py_m else None
        go_m = GO_FRAME_RE.search(safe_line) if not (py_m or js_m) else None

        if py_m:
            raw_file, frame_line, func = py_m.group(1), int(py_m.group(2)), py_m.group(3)
            local = _map_local_path(raw_file, root)
            if local:
                local_files[local] += 1
            frames.append({"lang": "python", "file": local or raw_file, "local": bool(local), "line": frame_line, "function": func})
        elif js_m:
            func, raw_file, frame_line = js_m.group(1), js_m.group(2), int(js_m.group(3))
            local = _map_local_path(raw_file, root)
            if local:
                local_files[local] += 1
            frames.append({"lang": "js", "file": local or raw_file, "local": bool(local), "line": frame_line, "function": func})
        elif go_m:
            raw_file, frame_line = go_m.group(1), int(go_m.group(2))
            local = _map_local_path(raw_file, root)
            if local:
                local_files[local] += 1
            frames.append({"lang": "go", "file": local or raw_file, "local": bool(local), "line": frame_line, "function": None})

        if ERROR_LINE_RE.search(safe_line):
            norm = TIMESTAMP_RE.sub("", safe_line)
            norm = re.sub(r"\b\d{4,}\b", "<N>", norm)
            norm = re.sub(r"\s+", " ", norm).strip()[:160]
            if norm:
                entry = signatures.setdefault(norm, {
                    "signature": norm,
                    "count": 0,
                    "first_seen": ts,
                    "last_seen": ts,
                    "sample_line": lineno,
                })
                entry["count"] += 1
                if ts:
                    entry["first_seen"] = entry["first_seen"] or ts
                    entry["last_seen"] = ts

    sorted_sigs = sorted(signatures.values(), key=lambda s: (-s["count"], s["sample_line"]))
    return {
        "frames": frames[:40],
        "local_files_hit": [{"file": f, "hits": c} for f, c in local_files.most_common(20)],
        "error_signatures": sorted_sigs[:20],
    }


def _correlate_commits(root, local_files_set, query, limit):
    marker = "@@INCIDENT-COMMIT@@"
    out = _run_git(root, "log", f"-n{limit}", "--name-only", f"--format={marker}%h|%cs|%an|%s")
    if not out:
        return []
    commits = []
    current = None
    for raw in out.splitlines():
        if raw.startswith(marker):
            if current:
                commits.append(current)
            parts = raw[len(marker):].split("|", 3)
            current = {
                "sha": parts[0] if len(parts) > 0 else "",
                "date": parts[1] if len(parts) > 1 else "",
                "author": parts[2] if len(parts) > 2 else "",
                "subject": redact_text(parts[3]) if len(parts) > 3 else "",
                "files": [],
            }
        elif current is not None and raw.strip():
            current["files"].append(raw.strip())
    if current:
        commits.append(current)

    q_lower = query.lower().strip() if query else ""
    scored = []
    for recency_idx, c in enumerate(commits):
        score = 0
        reasons = []
        overlap = sorted(f for f in c["files"] if f in local_files_set)
        if overlap:
            score += 5 * len(overlap)
            reasons.append(f"Touches stack-trace file(s): {', '.join(overlap[:5])}")
        if q_lower:
            if q_lower in c["subject"].lower() or any(q_lower in f.lower() for f in c["files"]):
                score += 4
                reasons.append(f"Matches query '{query}'")
        drift_files = sorted(f for f in c["files"] if CONFIG_DRIFT_RE.search(f))
        if drift_files:
            score += 2
            reasons.append(f"Config/dependency change: {', '.join(drift_files[:3])}")
        if score > 0:
            # Slight tie-breaker favoring newer commits
            score += max(0, (limit - recency_idx) * 0.01)
            scored.append({
                "sha": c["sha"],
                "date": c["date"],
                "author": c["author"],
                "subject": c["subject"],
                "score": round(score, 2),
                "reasons": reasons,
                "files_changed": c["files"][:15],
            })
    scored.sort(key=lambda x: -x["score"])
    return scored[:10]


def triage(root, log_path=None, error_text=None, query=None, commits=25):
    root = Path(root).resolve()
    combined = []
    sources = []
    if log_path:
        lp = Path(log_path)
        if not lp.is_file():
            return {"error": f"Log file does not exist: {lp}"}
        try:
            combined.append(lp.read_text(encoding="utf-8", errors="replace"))
            sources.append(str(lp))
        except OSError as exc:
            return {"error": f"Could not read log file: {exc}"}
    if error_text:
        combined.append(error_text)
        sources.append("inline_error")

    parsed = _parse_log_text("\n".join(combined), root) if combined else {
        "frames": [], "local_files_hit": [], "error_signatures": [],
    }
    local_set = {item["file"] for item in parsed["local_files_hit"]}

    is_git = _run_git(root, "rev-parse", "--is-inside-work-tree") is not None
    workspace = {"git_repository": is_git, "branch": None, "head": None, "dirty_files_count": 0}
    suspects = []
    if is_git:
        workspace["branch"] = (_run_git(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip() or None
        workspace["head"] = (_run_git(root, "rev-parse", "--short", "HEAD") or "").strip() or None
        status_out = _run_git(root, "status", "--porcelain") or ""
        workspace["dirty_files_count"] = len([ln for ln in status_out.splitlines() if ln.strip()])
        suspects = _correlate_commits(root, local_set, query, commits)

    return {
        "root": str(root),
        "redaction": "Bearer tokens, API keys, DB passwords, and secret assignments are scrubbed to <REDACTED>.",
        "sources": sources,
        "workspace": workspace,
        "error_signatures": parsed["error_signatures"],
        "stack_frames": parsed["frames"],
        "local_files_hit": parsed["local_files_hit"],
        "suspect_commits": suspects,
    }


def render_markdown(report):
    if "error" in report:
        return f"# Incident Triage Error\n\n{report['error']}"
    ws = report["workspace"]
    lines = ["# Incident Triage Report (Redacted)", ""]
    lines.append(f"- **Target**: `{report['root']}`")
    lines.append(f"- **Git**: branch `{ws['branch']}`, HEAD `{ws['head']}`, dirty files: {ws['dirty_files_count']}")
    lines.append("")
    lines.append("## Error Signatures")
    if report["error_signatures"]:
        for sig in report["error_signatures"]:
            lines.append(f"- **({sig['count']}x)** `{sig['signature']}`")
    else:
        lines.append("- None parsed.")
    lines.append("")
    lines.append("## Local Files Referenced in Stack Trace")
    if report["local_files_hit"]:
        for item in report["local_files_hit"]:
            lines.append(f"- `{item['file']}` ({item['hits']} frame(s))")
    else:
        lines.append("- None matched local files.")
    lines.append("")
    lines.append("## Suspect Commits (Ranked)")
    if report["suspect_commits"]:
        for c in report["suspect_commits"]:
            lines.append(f"- **`{c['sha']}`** ({c['date']}, score {c['score']}): {c['subject']} — {'; '.join(c['reasons'])}")
    else:
        lines.append("- No correlated commits found.")
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Target repository directory")
    cli.add_argument("--log", type=Path, default=None, help="Path to crash log or stack trace file")
    cli.add_argument("--error", default=None, help="Inline error text or stack trace")
    cli.add_argument("--query", default=None, help="Optional endpoint/symbol keyword to correlate with commits")
    cli.add_argument("--commits", type=int, default=25, help="Number of recent commits to inspect")
    cli.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    args = cli.parse_args(argv)
    if not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    report = triage(args.root, log_path=args.log, error_text=args.error, query=args.query, commits=max(1, args.commits))
    if "error" in report:
        print(json.dumps(report), file=sys.stderr)
        return 2
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
