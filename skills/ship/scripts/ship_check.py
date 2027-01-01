#!/usr/bin/env python3
"""Diff-scoped pre-merge PR and release gate check (never reads .env values)."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

TEST_FILE_RE = re.compile(
    r"(?:^|/)(?:__tests__|tests?|spec)/|(?:\.test|\.spec)\.[^.]+$|_test\.[^.]+$|(?:^|/)test_[^/]+\.py$",
    re.I,
)
CODE_EXTS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro",
    ".py", ".go", ".rs", ".java", ".kt", ".dart", ".rb", ".php", ".cs",
}
SCHEMA_FILE_RE = re.compile(
    r"(?:^|/)(?:schema\.prisma|models\.py|schema\.(?:ts|js)|drizzle\.schema\.(?:ts|js))$",
    re.I,
)
MIGRATION_FILE_RE = re.compile(r"(?:^|/)(?:migrations?|alembic/versions)/", re.I)

DEBUG_PATTERNS = [
    ("console_log_leftover", "medium", re.compile(r"\bconsole\.(?:log|debug)\s*\(")),
    ("debugger_leftover", "high", re.compile(r"\b(?:debugger\b|breakpoint\s*\(\)|pdb\.set_trace\s*\(\)|var_dump\s*\()")),
    ("focused_test", "high", re.compile(r"\b(?:it|test|describe)\.only\s*\(|\bf(?:it|describe)\s*\(")),
    ("skipped_test", "medium", re.compile(r"\b(?:it|test|describe)\.skip\s*\(|\bxit\s*\(|@unittest\.skip|@pytest\.mark\.skip")),
]
BARE_TODO_RE = re.compile(r"\b(?:TODO|FIXME|HACK)\b(?![^\n]*(?:#\d+|[A-Z]{2,}-\d+))")

ENV_REF_PATTERNS = [
    re.compile(r"\bprocess\.env\.([A-Z][A-Z0-9_]{2,})\b"),
    re.compile(r"\bprocess\.env\[['\"]([A-Z][A-Z0-9_]{2,})['\"]\]"),
    re.compile(r"\bimport\.meta\.env\.([A-Z][A-Z0-9_]{2,})\b"),
    re.compile(r"\bos\.environ(?:\.get)?\s*[\[\(]\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
    re.compile(r"\bos\.getenv\s*\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
    re.compile(r"\bos\.Getenv\s*\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
]
COMMON_ENV_VARS = {"NODE_ENV", "PORT", "HOST", "HOME", "PATH", "PWD", "CI", "DEBUG", "TZ", "PYTHONUNBUFFERED"}
ENV_TEMPLATE_NAMES = (".env.example", ".env.sample", ".env.template")

DESTRUCTIVE_SQL_RE = re.compile(
    r"\b(?:DROP\s+TABLE|DROP\s+COLUMN|TRUNCATE\s+(?:TABLE\s+)?\w+)\b", re.I
)
ADD_NOT_NULL_RE = re.compile(r"\bALTER\s+TABLE\b.*\bADD\s+(?:COLUMN\s+)?\w+.*\bNOT\s+NULL\b", re.I)

EXPORT_SYMBOL_RE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|const|let|class|type|interface|enum)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
PY_DEF_RE = re.compile(r"^def\s+([A-Za-z][A-Za-z0-9_]*)\s*\(")
ROUTE_HANDLER_RE = re.compile(
    r"\b(?:app|router)\.(get|post|put|patch|delete)\s*\(\s*['\"]([^'\"]+)['\"]"
    r"|@(?:app|router)\.(get|post|put|patch|delete)\s*\(\s*['\"]([^'\"]+)['\"]",
    re.I,
)
LARGE_DIFF_LINES = 500
LARGE_BINARY_BYTES = 1_000_000
ENV_KEY_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")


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


def _ref_exists(root, ref):
    return _run_git(root, "rev-parse", "--verify", "--quiet", ref) is not None


def _detect_diff_range(root, base=None, staged=False):
    if staged:
        return ["--cached"], "staged"
    if base:
        if _ref_exists(root, base):
            mb = (_run_git(root, "merge-base", base, "HEAD") or "").strip()
            return [mb or base], f"{base}...working-tree"
        return [base], base
    for candidate in ("origin/main", "main", "origin/master", "master"):
        if _ref_exists(root, candidate):
            head_sha = (_run_git(root, "rev-parse", "HEAD") or "").strip()
            cand_sha = (_run_git(root, "rev-parse", candidate) or "").strip()
            if head_sha and cand_sha and head_sha != cand_sha:
                mb = (_run_git(root, "merge-base", candidate, "HEAD") or "").strip()
                return [mb or candidate], f"{candidate}...working-tree"
            break
    if _ref_exists(root, "HEAD"):
        return ["HEAD"], "HEAD...working-tree"
    return [], "working-tree"


def _load_template_env_keys(root):
    keys = set()
    templates_found = []
    for name in ENV_TEMPLATE_NAMES:
        p = root / name
        if p.is_file() and not p.is_symlink():
            templates_found.append(name)
            try:
                content = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in content.splitlines():
                m = ENV_KEY_RE.match(line)
                if m:
                    keys.add(m.group(1))
    return keys, templates_found


def _parse_diff(diff_text):
    files = {}
    current = None
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            current = None
        elif raw.startswith("+++ "):
            target = raw[4:].strip().strip('"')
            if target == "/dev/null":
                current = None
            else:
                path = target[2:] if target.startswith("b/") else target
                current = files.setdefault(path, {"added": [], "removed": [], "status": "modified"})
        elif raw.startswith("--- /dev/null") and current is None:
            pass
        elif raw.startswith("new file mode") and current is not None:
            current["status"] = "added"
        elif current is not None:
            if raw.startswith("+") and not raw.startswith("+++"):
                current["added"].append(raw[1:])
            elif raw.startswith("-") and not raw.startswith("---"):
                current["removed"].append(raw[1:])
    return files


def _collect_untracked(root):
    out = _run_git(root, "ls-files", "--others", "--exclude-standard")
    if not out:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def _is_env_secret_file(rel):
    name = Path(rel).name.lower()
    if name in ENV_TEMPLATE_NAMES:
        return False
    return name == ".env" or name.startswith(".env.")


def analyze(root, base=None, staged=False):
    root = Path(root).resolve()
    if _run_git(root, "rev-parse", "--is-inside-work-tree") is None:
        return {"error": f"Not a Git repository: {root}"}

    diff_args, label = _detect_diff_range(root, base=base, staged=staged)
    diff_text = _run_git(root, "diff", "--no-color", "--unified=0", *diff_args) or ""
    parsed = _parse_diff(diff_text)

    changed_env_secret_files = []
    if not staged:
        for ufile in _collect_untracked(root):
            if _is_env_secret_file(ufile):
                changed_env_secret_files.append(ufile)
                continue
            p = root / ufile
            if p.is_file() and not p.is_symlink() and p.stat().st_size < 1_000_000:
                try:
                    data = p.read_bytes()
                    if b"\0" not in data[:4096]:
                        parsed[ufile] = {
                            "added": data.decode("utf-8", errors="replace").splitlines(),
                            "removed": [],
                            "status": "added",
                        }
                except OSError:
                    pass

    # Filter out real .env files completely so no secret lines are ever read or cited
    for f in list(parsed.keys()):
        if _is_env_secret_file(f):
            if f not in changed_env_secret_files:
                changed_env_secret_files.append(f)
            parsed.pop(f, None)

    blockers = []
    warnings = []
    env_keys, templates_found = _load_template_env_keys(root)
    new_env_refs = {}
    removed_exports = []
    schema_changed = []
    migration_changed = []
    changed_source_files = []
    changed_test_files = []
    added_lines_total = 0
    removed_lines_total = 0

    for rel in changed_env_secret_files:
        blockers.append({
            "category": "env_file_in_diff",
            "severity": "critical",
            "file": rel,
            "detail": f"Real environment file '{rel}' appears in diff; remove it from tracking without printing contents.",
        })

    for rel, info in sorted(parsed.items()):
        added = info["added"]
        removed = info["removed"]
        added_lines_total += len(added)
        removed_lines_total += len(removed)
        is_test = bool(TEST_FILE_RE.search(rel))
        ext = Path(rel).suffix.lower()

        if is_test:
            changed_test_files.append(rel)
        elif ext in CODE_EXTS:
            changed_source_files.append(rel)

        if SCHEMA_FILE_RE.search(rel):
            schema_changed.append(rel)
        if MIGRATION_FILE_RE.search(rel):
            migration_changed.append(rel)

        p = root / rel
        if p.is_file() and not p.is_symlink():
            try:
                if info["status"] == "added" and p.stat().st_size > LARGE_BINARY_BYTES:
                    warnings.append({
                        "category": "large_added_file",
                        "severity": "medium",
                        "file": rel,
                        "detail": f"Large newly added file ({round(p.stat().st_size / 1024 / 1024, 2)} MB) bloats repo history.",
                    })
            except OSError:
                pass

        for line in added:
            if ext in CODE_EXTS:
                for cat, sev, pat in DEBUG_PATTERNS:
                    if pat.search(line):
                        if cat in ("console_log_leftover", "skipped_test"):
                            warnings.append({"category": cat, "severity": sev, "file": rel, "detail": f"Added {cat.replace('_', ' ')} in diff."})
                        else:
                            if cat == "focused_test" and not is_test:
                                continue
                            blockers.append({"category": cat, "severity": sev, "file": rel, "detail": f"Added {cat.replace('_', ' ')} in diff."})
                if not is_test and BARE_TODO_RE.search(line):
                    warnings.append({
                        "category": "bare_todo",
                        "severity": "low",
                        "file": rel,
                        "detail": "Added TODO/FIXME/HACK without a linked ticket/issue ID.",
                    })
            if ext == ".sql" or MIGRATION_FILE_RE.search(rel):
                if DESTRUCTIVE_SQL_RE.search(line):
                    blockers.append({
                        "category": "destructive_migration",
                        "severity": "critical",
                        "file": rel,
                        "detail": "Destructive SQL (DROP TABLE/COLUMN or TRUNCATE) added in migration.",
                    })
                elif ADD_NOT_NULL_RE.search(line) and "DEFAULT" not in line.upper():
                    blockers.append({
                        "category": "destructive_migration",
                        "severity": "high",
                        "file": rel,
                        "detail": "ALTER TABLE adds NOT NULL column without DEFAULT (breaks existing rows/rolling deploys).",
                    })
            if ext in CODE_EXTS and not is_test:
                for pat in ENV_REF_PATTERNS:
                    for m in pat.finditer(line):
                        key = m.group(1)
                        if key not in COMMON_ENV_VARS:
                            new_env_refs.setdefault(key, []).append(rel)

        # Detect removed exported symbols / routes (ignoring exact same symbol re-added)
        if ext in CODE_EXTS and not is_test:
            added_text = "\n".join(added)
            for line in removed:
                em = EXPORT_SYMBOL_RE.match(line)
                if em:
                    sym = em.group(1)
                    if not re.search(rf"\bexport\b.*\b{re.escape(sym)}\b", added_text):
                        removed_exports.append(f"{rel}:{sym}")
                        blockers.append({
                            "category": "potential_breaking_change",
                            "severity": "high",
                            "file": rel,
                            "detail": f"Exported symbol '{sym}' was removed without a matching re-export in the diff.",
                        })
                elif ext == ".py":
                    pm = PY_DEF_RE.match(line)
                    if pm and not re.search(rf"(?m)^def\s+{re.escape(pm.group(1))}\s*\(", added_text):
                        removed_exports.append(f"{rel}:{pm.group(1)}")
                        warnings.append({
                            "category": "potential_breaking_change",
                            "severity": "medium",
                            "file": rel,
                            "detail": f"Top-level Python function '{pm.group(1)}' removed or renamed.",
                        })
                rm = ROUTE_HANDLER_RE.search(line)
                if rm:
                    method = (rm.group(1) or rm.group(3) or "").upper()
                    rpath = rm.group(2) or rm.group(4) or ""
                    if rpath and rpath not in added_text:
                        blockers.append({
                            "category": "potential_breaking_change",
                            "severity": "high",
                            "file": rel,
                            "detail": f"HTTP route '{method} {rpath}' was removed or changed path.",
                        })

    # Env template parity check (only names checked, never .env values)
    missing_env_keys = sorted(k for k in new_env_refs if k not in env_keys)
    for key in missing_env_keys:
        blockers.append({
            "category": "missing_env_example",
            "severity": "high",
            "file": new_env_refs[key][0],
            "detail": f"New env var '{key}' is referenced in the diff but missing from {', '.join(templates_found) or '.env.example'}.",
            "env_var": key,
        })

    if schema_changed and not migration_changed:
        blockers.append({
            "category": "missing_migration",
            "severity": "high",
            "file": schema_changed[0],
            "detail": f"Schema file(s) changed ({', '.join(schema_changed)}) with no matching migration file in the diff.",
        })

    if changed_source_files and not changed_test_files:
        warnings.append({
            "category": "untested_changes",
            "severity": "medium",
            "file": changed_source_files[0],
            "detail": f"{len(changed_source_files)} source file(s) changed with no corresponding test updates in the diff.",
            "files": changed_source_files[:15],
        })

    total_churn = added_lines_total + removed_lines_total
    if total_churn > LARGE_DIFF_LINES:
        warnings.append({
            "category": "large_diff",
            "severity": "low",
            "file": ".",
            "detail": f"Large diff ({total_churn} changed lines across {len(parsed)} files); consider splitting for safer review.",
        })

    # Deduplicate identical (category, file, detail) entries
    def _dedup(items, prefix):
        seen = set()
        out = []
        for it in items:
            key = (it["category"], it["file"], it["detail"])
            if key in seen:
                continue
            seen.add(key)
            out.append(it)
        for idx, it in enumerate(out, 1):
            it["id"] = f"{prefix}-{idx:03d}"
        return out

    blockers = _dedup(blockers, "SHIP-BLOCK")
    warnings = _dedup(warnings, "SHIP-WARN")

    areas = sorted({Path(p).parts[0] if len(Path(p).parts) > 1 else "root" for p in parsed})
    added_files = sorted(p for p, i in parsed.items() if i["status"] == "added")
    modified_files = sorted(p for p, i in parsed.items() if i["status"] == "modified")

    verdict = "BLOCKED" if blockers else "READY"
    return {
        "root": str(root),
        "diff_range": label,
        "verdict": verdict,
        "stats": {
            "files_changed": len(parsed),
            "lines_added": added_lines_total,
            "lines_removed": removed_lines_total,
            "areas": areas,
            "templates_checked": templates_found,
        },
        "blockers": blockers,
        "warnings": warnings,
        "draft_pr_summary": {
            "title_hint": f"Update {', '.join(areas[:3]) or 'project'}" if areas else "Update project",
            "summary_bullets": [
                f"Changed {len(parsed)} file(s) (+{added_lines_total} / -{removed_lines_total} lines) across: {', '.join(areas) or 'root'}.",
                f"Tests updated: {len(changed_test_files)} test file(s)." if changed_test_files else "No test files modified in this diff.",
            ],
        },
        "changelog_entries": {
            "Added": [f"Add `{f}`" for f in added_files[:15]],
            "Changed": [f"Update `{f}`" for f in modified_files[:15]],
            "Removed": [f"Remove `{sym}`" for sym in removed_exports[:15]],
        },
        "summary": {
            "blocker_count": len(blockers),
            "warning_count": len(warnings),
            "by_severity": dict(Counter(x["severity"] for x in blockers + warnings)),
        },
    }


def render_markdown(report):
    if "error" in report:
        return f"# Ship Gate Error\n\n{report['error']}"
    st = report["stats"]
    lines = ["# Ship Pre-Merge Gate Report", ""]
    lines.append(f"- **Verdict**: **{report['verdict']}**")
    lines.append(f"- **Diff**: `{report['diff_range']}` ({st['files_changed']} files, +{st['lines_added']} / -{st['lines_removed']})")
    lines.append("")
    lines.append("## Merge Blockers")
    if report["blockers"]:
        for b in report["blockers"]:
            lines.append(f"- **{b['id']}** ({b['severity']}) `{b['file']}` — {b['detail']}")
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Warnings")
    if report["warnings"]:
        for w in report["warnings"]:
            lines.append(f"- **{w['id']}** ({w['severity']}) `{w['file']}` — {w['detail']}")
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Draft PR Summary")
    lines.append(f"**Title hint**: `{report['draft_pr_summary']['title_hint']}`")
    for bullet in report["draft_pr_summary"]["summary_bullets"]:
        lines.append(f"- {bullet}")
    lines.append("")
    lines.append("## Changelog Draft")
    for section, entries in report["changelog_entries"].items():
        if entries:
            lines.append(f"### {section}")
            for e in entries:
                lines.append(f"- {e}")
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Target Git repository")
    cli.add_argument("--base", default=None, help="Base Git ref to diff against")
    cli.add_argument("--staged", action="store_true", help="Check staged changes only")
    cli.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    args = cli.parse_args(argv)
    if not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    report = analyze(args.root, base=args.base, staged=args.staged)
    if "error" in report:
        print(json.dumps(report), file=sys.stderr)
        return 2
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
