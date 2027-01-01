#!/usr/bin/env python3
"""Read-only AI, cloud, and API cost-trap scanner with monthly spend projections."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", ".tox",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", ".nuxt", ".output",
    "dist", "build", "out", "coverage", "target", ".dart_tool", "Pods",
}
CODE_EXTS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro",
    ".py", ".go", ".rb", ".php", ".java", ".kt", ".dart", ".rs", ".sql",
}
STATIC_DIRS = {"public", "static", "assets", "media", "images"}
MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".mp4", ".mov", ".webm", ".avi"}
LARGE_ASSET_BYTES = 500 * 1024

LLM_CALL_RE = re.compile(
    r"(?:chat\.completions\.create|responses\.create|messages\.create|generate_content"
    r"|generateContent|generateText|streamText|openrouter\.ai/api/v1/chat/completions)\s*"
)
MAX_TOKENS_RE = re.compile(r"\b(?:max_tokens|max_output_tokens|maxTokens|maxOutputTokens)\b")
TIMEOUT_RE = re.compile(r"\b(?:timeout|request_timeout|signal\s*:|AbortSignal\.timeout)\b")
CACHE_RE = re.compile(r"\b(?:cache_control|cachedContent|prompt_cache|cached_content)\b")
HEAVY_MODEL_RE = re.compile(
    r"""['"]([^'"]*(?:gpt-4o(?!-mini)|gpt-4-turbo|\bo1(?:-[a-z0-9]+)?\b|\bo3(?:-[a-z0-9]+)?\b|claude-3-opus|claude-opus|gemini-2\.5-pro|gemini-3[^'"]*pro)[^'"]*)['"]""",
    re.I,
)
MAX_RETRIES_RE = re.compile(r"\b(?:maxRetries|max_retries)\s*[:=]\s*(\d+)")
LOOP_HEADER_RE = re.compile(r"\b(?:for|while)\s*\(?.*?(?:\{|:\s*$)|\.forEach\s*\(|\.map\s*\(|\.flatMap\s*\(")
AWAIT_DB_HTTP_RE = re.compile(
    r"\bawait\s+(?:fetch\s*\(|axios\.|prisma\.|supabase\.from\s*\(|db\.query\s*\(|"
    r"cursor\.execute\s*\(|getDoc\s*\(|Model\.objects\.|client\.chat\.completions)"
)
SELECT_STAR_RE = re.compile(r"\bSELECT\s+\*\s+FROM\s+[A-Za-z0-9_.\"`']+", re.I)
FIRESTORE_GETDOCS_RE = re.compile(r"\bgetDocs\s*\(\s*collection\s*\(")
SERVERLESS_CONFIG_NAMES = {
    "apphosting.yaml", "serverless.yml", "serverless.yaml", "vercel.json",
    "wrangler.toml", "wrangler.jsonc", "cloudbuild.yaml", "service.yaml", "template.yaml",
}
SCALING_CAP_RE = re.compile(
    r"\b(?:maxInstances|max-instances|max_instances|reservedConcurrentExecutions|"
    r"maxDuration|limits\s*=\s*\{[^}]*cpu_ms|concurrency)\b",
    re.S,
)
CLOUD_SERVICE_RE = re.compile(
    r"\b(?:runConfig|functions|google_cloud_run_service|google_cloud_run_v2_service|"
    r"aws_lambda_function|AWS::Serverless::Function|service:\s|routes|crons)\b"
)
SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def iter_files(root):
    for current, dirs, files in os.walk(root):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = here / name
            if not path.is_symlink() and path.is_file():
                yield path


def read_text(path, limit=2_000_000):
    try:
        if path.stat().st_size > limit:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def relpath(path, root):
    return path.relative_to(root).as_posix()


def _in_enclosing_loop(lines, lineno_zero):
    start = max(0, lineno_zero - 8)
    target_indent = len(lines[lineno_zero]) - len(lines[lineno_zero].lstrip())
    for i in range(lineno_zero - 1, start - 1, -1):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped:
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent <= target_indent and LOOP_HEADER_RE.search(stripped):
            return True
    return False


def _scan_code_file(rel, text, findings):
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        lineno = idx + 1
        window = "\n".join(lines[idx : min(len(lines), idx + 25)])
        prev_window = "\n".join(lines[max(0, idx - 8) : min(len(lines), idx + 25)])

        if LLM_CALL_RE.search(line):
            if not MAX_TOKENS_RE.search(window):
                findings.append({
                    "category": "unbounded_llm_tokens",
                    "severity": "high",
                    "file": rel,
                    "line": lineno,
                    "detail": "LLM call has no explicit max_tokens / max_output_tokens cap in the call window.",
                    "fix": "Set a strict max_tokens / max_output_tokens bound tailored to the task.",
                })
            if not TIMEOUT_RE.search(window):
                findings.append({
                    "category": "missing_llm_timeout",
                    "severity": "medium",
                    "file": rel,
                    "line": lineno,
                    "detail": "LLM call has no explicit timeout configured; hung requests hold worker capacity.",
                    "fix": "Pass a per-request timeout (e.g., 15s-60s) and cancel on client disconnect.",
                })
            retry_match = MAX_RETRIES_RE.search(prev_window)
            high_retry = retry_match and int(retry_match.group(1)) > 3
            if high_retry or _in_enclosing_loop(lines, idx):
                findings.append({
                    "category": "llm_in_loop_or_retry",
                    "severity": "high",
                    "file": rel,
                    "line": lineno,
                    "detail": (
                        f"LLM call uses high maxRetries ({retry_match.group(1)})."
                        if high_retry
                        else "LLM call appears inside a loop; fan-out multiplies token bills per request."
                    ),
                    "fix": "Cap retries to <= 2 with exponential backoff and batch/cap loop iterations.",
                })
            model_match = HEAVY_MODEL_RE.search(window)
            if model_match and not CACHE_RE.search(window):
                findings.append({
                    "category": "uncached_or_heavy_model",
                    "severity": "medium",
                    "file": rel,
                    "line": lineno,
                    "detail": f"Heavy model '{model_match.group(1)}' used without prompt caching markers.",
                    "fix": "Enable prompt caching for repeated prefixes or route simple tasks to a smaller model.",
                })

        if AWAIT_DB_HTTP_RE.search(line) and _in_enclosing_loop(lines, idx):
            findings.append({
                "category": "n_plus_one_loop",
                "severity": "high",
                "file": rel,
                "line": lineno,
                "detail": "Awaited database or HTTP call detected inside a loop (potential N+1 latency & cost trap).",
                "fix": "Batch with WHERE IN / findMany / JOIN or bound concurrency before issuing requests.",
            })

        if SELECT_STAR_RE.search(line) and not re.search(r"\bLIMIT\b", "\n".join(lines[idx : idx + 4]), re.I):
            findings.append({
                "category": "unbounded_query",
                "severity": "medium",
                "file": rel,
                "line": lineno,
                "detail": "SELECT * query without an explicit LIMIT can transfer unexpectedly large result sets.",
                "fix": "Select only required columns and add pagination (LIMIT / cursor).",
            })

        if FIRESTORE_GETDOCS_RE.search(line) and not re.search(r"\blimit\s*\(", window):
            findings.append({
                "category": "unbounded_query",
                "severity": "medium",
                "file": rel,
                "line": lineno,
                "detail": "Firestore getDocs(collection(...)) without limit() reads every document in the collection.",
                "fix": "Add limit(N) and cursor pagination (startAfter).",
            })


def _scan_infra_file(rel, path, text, findings):
    if path.name not in SERVERLESS_CONFIG_NAMES and path.suffix.lower() != ".tf":
        return
    if CLOUD_SERVICE_RE.search(text) and not SCALING_CAP_RE.search(text):
        findings.append({
            "category": "missing_scaling_cap",
            "severity": "high",
            "file": rel,
            "line": 1,
            "detail": f"Serverless/infra config '{path.name}' defines compute services without maxInstances / concurrency / duration caps.",
            "fix": "Set explicit maxInstances, concurrency, and maxDuration limits to stop traffic-spike bill shock.",
        })


def _scan_assets(rel, path, findings):
    parts = {p.lower() for p in Path(rel).parts[:-1]}
    if not (parts & STATIC_DIRS) or path.suffix.lower() not in MEDIA_EXTS:
        return
    try:
        size = path.stat().st_size
    except OSError:
        return
    if size > LARGE_ASSET_BYTES:
        size_kb = round(size / 1024, 1)
        findings.append({
            "category": "large_static_asset",
            "severity": "medium",
            "file": rel,
            "line": None,
            "size_kb": size_kb,
            "detail": f"Uncompressed/large static asset ({size_kb} KB) increases bandwidth egress on every cold load.",
            "fix": "Compress or convert to AVIF/WebP/optimized MP4 and serve behind CDN caching headers.",
        })


def estimate_projections(findings, tiers):
    counts = Counter(f["category"] for f in findings)
    llm_sites = counts["unbounded_llm_tokens"] + counts["uncached_or_heavy_model"] + counts["llm_in_loop_or_retry"]
    n_plus_one = counts["n_plus_one_loop"]
    unbounded_q = counts["unbounded_query"]
    large_assets = [f for f in findings if f["category"] == "large_static_asset"]
    asset_mb = sum(f.get("size_kb", 0) for f in large_assets) / 1024.0

    # Transparent baseline assumptions per monthly active user (MAU)
    sessions_per_user_mo = 20
    llm_calls_per_session = 2 if llm_sites else 0
    avg_uncapped_cost_per_llm_call = 0.015  # e.g., ~2.5k in + 1.5k out on frontier tier with retries
    avg_capped_cost_per_llm_call = 0.003    # capped output + prompt caching / smaller routing tier
    db_cost_per_1k_reads = 0.06
    egress_cost_per_gb = 0.09

    projections = []
    for users in tiers:
        llm_before = users * sessions_per_user_mo * llm_calls_per_session * avg_uncapped_cost_per_llm_call * max(1, min(llm_sites, 3) / 1.5) if llm_sites else 0.0
        llm_after = users * sessions_per_user_mo * llm_calls_per_session * avg_capped_cost_per_llm_call * max(1, min(llm_sites, 3) / 1.5) if llm_sites else 0.0

        reads_before_k = users * sessions_per_user_mo * (n_plus_one * 25 + unbounded_q * 5) / 1000.0
        reads_after_k = users * sessions_per_user_mo * (n_plus_one * 2 + unbounded_q * 1) / 1000.0
        db_before = reads_before_k * db_cost_per_1k_reads
        db_after = reads_after_k * db_cost_per_1k_reads

        egress_gb_before = users * (sessions_per_user_mo * 0.5) * asset_mb / 1024.0
        egress_gb_after = egress_gb_before * 0.2  # ~80% reduction via compression + CDN cache hits
        egress_before = egress_gb_before * egress_cost_per_gb
        egress_after = egress_gb_after * egress_cost_per_gb

        before_total = round(llm_before + db_before + egress_before, 2)
        after_total = round(llm_after + db_after + egress_after, 2)
        projections.append({
            "monthly_active_users": users,
            "before_monthly_usd": before_total,
            "after_capped_monthly_usd": after_total,
            "breakdown_before_usd": {
                "llm": round(llm_before, 2),
                "database_reads": round(db_before, 2),
                "egress": round(egress_before, 2),
            },
            "breakdown_after_usd": {
                "llm": round(llm_after, 2),
                "database_reads": round(db_after, 2),
                "egress": round(egress_after, 2),
            },
        })

    return {
        "assumptions": {
            "sessions_per_user_per_month": sessions_per_user_mo,
            "llm_calls_per_session": llm_calls_per_session,
            "uncapped_llm_call_usd": avg_uncapped_cost_per_llm_call,
            "capped_llm_call_usd": avg_capped_cost_per_llm_call,
            "db_cost_per_1k_reads_usd": db_cost_per_1k_reads,
            "egress_cost_per_gb_usd": egress_cost_per_gb,
            "note": "Directional order-of-magnitude estimates derived from static hotspots; confirm against provider billing dashboards.",
        },
        "tiers": projections,
    }


def scan(root, tiers=(100, 1000, 10000)):
    root = Path(root).resolve()
    findings = []
    files_scanned = 0

    for path in iter_files(root):
        rel = relpath(path, root)
        _scan_assets(rel, path, findings)
        is_infra = path.name in SERVERLESS_CONFIG_NAMES or path.suffix.lower() == ".tf"
        if path.suffix.lower() not in CODE_EXTS and not is_infra:
            continue
        text = read_text(path)
        if text is None:
            continue
        files_scanned += 1
        if is_infra:
            _scan_infra_file(rel, path, text, findings)
        if path.suffix.lower() in CODE_EXTS:
            _scan_code_file(rel, text, findings)

    findings.sort(key=lambda f: (SEVERITY_RANK.get(f["severity"], 9), f["file"], f.get("line") or 0))
    for idx, item in enumerate(findings, 1):
        item["id"] = f"COST-{idx:03d}"

    return {
        "root": str(root),
        "files_scanned": files_scanned,
        "findings": findings,
        "projections": estimate_projections(findings, tiers),
        "summary": {
            "by_severity": dict(Counter(f["severity"] for f in findings)),
            "by_category": dict(Counter(f["category"] for f in findings)),
        },
    }


def render_markdown(report):
    lines = ["# Cost Guard Audit Report", ""]
    lines.append(f"- **Target**: `{report['root']}`")
    lines.append(f"- **Files scanned**: {report['files_scanned']}")
    lines.append(f"- **Findings**: {len(report['findings'])}")
    lines.append("")
    if report["findings"]:
        lines.append("| ID | Severity | Category | Location | Issue |")
        lines.append("| --- | --- | --- | --- | --- |")
        for f in report["findings"]:
            loc = f["file"] + (f":{f['line']}" if f.get("line") else "")
            lines.append(f"| {f['id']} | {f['severity']} | {f['category']} | `{loc}` | {f['detail']} |")
    else:
        lines.append("No static cost traps detected.")
    lines.append("")
    lines.append("## Directional Monthly Spend Estimates")
    lines.append("")
    lines.append("| MAU | Before (USD/mo) | After Caps (USD/mo) | LLM (Before → After) | DB (Before → After) | Egress (Before → After) |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for tier in report["projections"]["tiers"]:
        b = tier["breakdown_before_usd"]
        a = tier["breakdown_after_usd"]
        lines.append(
            f"| {tier['monthly_active_users']:,} | ${tier['before_monthly_usd']:.2f} | "
            f"${tier['after_capped_monthly_usd']:.2f} | ${b['llm']:.2f} → ${a['llm']:.2f} | "
            f"${b['database_reads']:.2f} → ${a['database_reads']:.2f} | ${b['egress']:.2f} → ${a['egress']:.2f} |"
        )
    lines.append("")
    lines.append(f"_{report['projections']['assumptions']['note']}_")
    return "\n".join(lines)


def _parse_tiers(raw):
    out = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        val = int(part)
        if val <= 0:
            raise ValueError("User tiers must be positive integers.")
        out.append(val)
    return tuple(out) if out else (100, 1000, 10000)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Target repository directory")
    cli.add_argument("--users", default="100,1000,10000", help="Comma-separated monthly active user tiers")
    cli.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    args = cli.parse_args(argv)
    if not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    try:
        tiers = _parse_tiers(args.users)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    report = scan(args.root, tiers=tiers)
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
