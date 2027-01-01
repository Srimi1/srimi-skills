#!/usr/bin/env python3
"""Read-only speed, JS bundle bloat, request waterfall, DB query/index, and memory-leak scanner."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", ".tox",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", "coverage", "target", ".dart_tool", "Pods",
}
BUILD_DIRS = {"dist", "build", ".next", ".nuxt", ".output", "out"}
STATIC_DIRS = {"public", "static", "assets", "images", "media"}
CODE_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro", ".py", ".go", ".rb"}
JS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp"}

LARGE_CHUNK_BYTES = 250 * 1024
LARGE_IMAGE_BYTES = 300 * 1024

HEAVY_PACKAGES = {
    "moment": "Consider dayjs or date-fns (much smaller bundle footprint).",
    "lodash": "Use lodash-es / per-method imports or native JS array/object helpers.",
    "request": "Deprecated and heavy; replace with native fetch / undici.",
    "jquery": "Legacy heavyweight DOM library; consider native DOM APIs or framework primitives.",
}
DUPLICATE_GROUPS = [
    ("date library", ("moment", "dayjs", "date-fns", "luxon")),
    ("HTTP client", ("axios", "got", "ky", "superagent", "node-fetch")),
    ("utility library", ("lodash", "lodash-es", "underscore", "ramda")),
]

WILDCARD_IMPORT_RE = re.compile(
    r"""import\s+\*\s+as\s+[A-Za-z_$][A-Za-z0-9_$]*\s+from\s+['"](lodash|lucide-react|@mui/icons-material|rxjs)['"]"""
)
AWAIT_ASSIGN_RE = re.compile(
    r"^\s*(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*await\s+(?:fetch\s*\(|axios\.|prisma\.|supabase\.from\s*\(|httpx\.)"
    r"|^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*await\s+(?:fetch\s*\(|httpx\.|client\.get\s*\(|session\.execute\s*\()"
)
AWAIT_BARE_RE = re.compile(r"^\s*await\s+(?:fetch\s*\(|axios\.|prisma\.|supabase\.from\s*\(|httpx\.)")
LOOP_HEADER_RE = re.compile(r"\b(?:for|while)\s*\(?.*?(?:\{|:\s*$)|\.forEach\s*\(|\.map\s*\(")
DB_CALL_RE = re.compile(r"\bawait\s+(?:prisma\.|supabase\.from\s*\(|db\.query\s*\(|cursor\.execute\s*\(|getDoc\s*\(|Model\.objects\.)")
SELECT_STAR_RE = re.compile(r"\bSELECT\s+\*\s+FROM\s+[A-Za-z0-9_.\"`']+", re.I)
BLOCKING_SYNC_JS_RE = re.compile(r"\b(?:fs\.(?:readFileSync|writeFileSync)|execSync|spawnSync)\s*\(")
ASYNC_DEF_RE = re.compile(r"^\s*async\s+def\s+")
TIME_SLEEP_RE = re.compile(r"\btime\.sleep\s*\(")
GLOBAL_CACHE_RE = re.compile(r"^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:new\s+Map\s*\(|new\s+Set\s*\(|\{\s*\})", re.M)
CREATE_TABLE_RE = re.compile(r"(?is)CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w+)[\"`\]]?\s*\((.*?)\);")
CREATE_INDEX_RE = re.compile(r"(?is)CREATE\s+(?:UNIQUE\s+)?INDEX\b[^;]*?\bON\s+(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w+)[\"`\]]?\s*\(([^)]+)\)")
FK_COL_RE = re.compile(r"(?i)^\s*[\"`\[]?(\w+_id)[\"`\]]?\s+[^\n,]*(?:REFERENCES\b)?")

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def _read_text(path, limit=2_000_000):
    try:
        if path.stat().st_size > limit:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def _in_enclosing_loop(lines, idx):
    target_indent = len(lines[idx]) - len(lines[idx].lstrip())
    for i in range(idx - 1, max(-1, idx - 9), -1):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped:
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent <= target_indent and LOOP_HEADER_RE.search(stripped):
            return True
    return False


def _scan_package_json(rel, text, findings):
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return
    if not isinstance(data, dict):
        return
    deps = {}
    for sec in ("dependencies", "devDependencies"):
        if isinstance(data.get(sec), dict):
            deps.update(data[sec])
    for pkg, advice in HEAVY_PACKAGES.items():
        if pkg in deps:
            findings.append({
                "category": "heavy_dependency",
                "severity": "medium",
                "file": rel,
                "line": None,
                "detail": f"Heavy/legacy dependency '{pkg}' detected. {advice}",
            })
    for label, group in DUPLICATE_GROUPS:
        present = sorted(p for p in group if p in deps)
        if len(present) >= 2:
            findings.append({
                "category": "duplicate_library",
                "severity": "medium",
                "file": rel,
                "line": None,
                "detail": f"Duplicate {label} packages installed ({', '.join(present)}); consolidate to shrink bundle size.",
            })


def _scan_code(rel, ext, text, findings):
    lines = text.splitlines()
    in_async_py = False
    prev_await = None

    for idx, line in enumerate(lines):
        lineno = idx + 1
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#")):
            continue

        if ext in JS_EXTS:
            wm = WILDCARD_IMPORT_RE.search(line)
            if wm:
                findings.append({
                    "category": "barrel_wildcard_import",
                    "severity": "medium",
                    "file": rel,
                    "line": lineno,
                    "detail": f"Wildcard import from '{wm.group(1)}' defeats tree-shaking and bloats client bundles.",
                })
            if BLOCKING_SYNC_JS_RE.search(line) and not rel.lower().startswith(("scripts/", "bin/")):
                findings.append({
                    "category": "blocking_sync_io",
                    "severity": "high",
                    "file": rel,
                    "line": lineno,
                    "detail": "Synchronous blocking filesystem/process call stalls the Node.js event loop.",
                })

        if ext == ".py":
            if ASYNC_DEF_RE.match(line):
                in_async_py = True
            elif re.match(r"^(?:def|class)\s+", line):
                in_async_py = False
            if in_async_py and TIME_SLEEP_RE.search(line):
                findings.append({
                    "category": "blocking_sync_io",
                    "severity": "high",
                    "file": rel,
                    "line": lineno,
                    "detail": "Blocking time.sleep() inside async def freezes the event loop; use await asyncio.sleep().",
                })

        # Sequential independent await waterfall
        am = AWAIT_ASSIGN_RE.match(line)
        bm = AWAIT_BARE_RE.match(line) if not am else None
        if am or bm:
            var_name = (am.group(1) or am.group(2)) if am else None
            if prev_await is not None:
                prev_line, prev_var = prev_await
                if lineno - prev_line <= 4 and (not prev_var or not re.search(rf"\b{re.escape(prev_var)}\b", line)):
                    findings.append({
                        "category": "sequential_await_waterfall",
                        "severity": "high",
                        "file": rel,
                        "line": lineno,
                        "detail": f"Independent awaited I/O after line {prev_line} runs sequentially; parallelize with Promise.all / asyncio.gather.",
                    })
            prev_await = (lineno, var_name)
        elif stripped.startswith(("return ", "if ", "for ", "while ", "try", "catch", "except", "def ", "function ", "export ")):
            prev_await = None

        if DB_CALL_RE.search(line) and _in_enclosing_loop(lines, idx):
            findings.append({
                "category": "n_plus_one_query",
                "severity": "high",
                "file": rel,
                "line": lineno,
                "detail": "Awaited database query inside a loop creates an N+1 query hotspot.",
            })

        if SELECT_STAR_RE.search(line):
            findings.append({
                "category": "select_star",
                "severity": "medium",
                "file": rel,
                "line": lineno,
                "detail": "SELECT * fetches unnecessary columns and increases DB/network payload.",
            })

    # Memory leak patterns (JS/TS)
    if ext in JS_EXTS:
        if "addEventListener(" in text and "removeEventListener" not in text:
            findings.append({
                "category": "missing_listener_cleanup",
                "severity": "medium",
                "file": rel,
                "line": None,
                "detail": "addEventListener() called without a matching removeEventListener() in the same file.",
            })
        if "setInterval(" in text and "clearInterval" not in text:
            findings.append({
                "category": "missing_listener_cleanup",
                "severity": "medium",
                "file": rel,
                "line": None,
                "detail": "setInterval() called without a matching clearInterval() in the same file.",
            })
        for gm in GLOBAL_CACHE_RE.finditer(text):
            name = gm.group(1)
            mutated = re.search(rf"\b{re.escape(name)}\.(?:set|add)\s*\(", text)
            evicted = re.search(rf"\b{re.escape(name)}\.(?:delete|clear)\s*\(|LRU|maxSize|MAX_CACHE", text, re.I)
            if mutated and not evicted:
                findings.append({
                    "category": "unbounded_memory_cache",
                    "severity": "medium",
                    "file": rel,
                    "line": text.count("\n", 0, gm.start()) + 1,
                    "detail": f"Module-level collection '{name}' grows via .set/.add without eviction or size cap.",
                })


def _scan_sql_indexes(sql_files, findings):
    indexed = set()
    tables = []
    for rel, text in sql_files:
        for im in CREATE_INDEX_RE.finditer(text):
            table = im.group(1).lower()
            cols = [c.strip().strip('"`[]').split()[0].lower() for c in im.group(2).split(",")]
            if cols:
                indexed.add((table, cols[0]))
        for tm in CREATE_TABLE_RE.finditer(text):
            table = tm.group(1).lower()
            body = tm.group(2)
            for raw_line in body.splitlines():
                line = raw_line.strip().rstrip(",")
                if not line or line.upper().startswith(("PRIMARY", "UNIQUE", "CONSTRAINT", "FOREIGN", "CHECK")):
                    continue
                if re.search(r"\b(?:PRIMARY\s+KEY|UNIQUE)\b", line, re.I):
                    continue
                fm = FK_COL_RE.match(line)
                if fm:
                    col = fm.group(1).lower()
                    tables.append((rel, table, col))
    for rel, table, col in tables:
        if (table, col) not in indexed:
            findings.append({
                "category": "missing_fk_index",
                "severity": "high",
                "file": rel,
                "line": None,
                "detail": f"Table '{table}' foreign-key/ID column '{col}' has no matching leading CREATE INDEX across SQL files.",
            })


def scan(root):
    root = Path(root).resolve()
    findings = []
    sql_files = []
    files_scanned = 0

    for current, dirs, files in os.walk(root):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = here / name
            if path.is_symlink() or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            parts = set(Path(rel).parts[:-1])
            ext = path.suffix.lower()

            # Built JS/CSS chunk size check
            if (parts & BUILD_DIRS) and ext in (".js", ".css"):
                try:
                    sz = path.stat().st_size
                except OSError:
                    continue
                if sz > LARGE_CHUNK_BYTES:
                    findings.append({
                        "category": "large_bundle_chunk",
                        "severity": "high",
                        "file": rel,
                        "line": None,
                        "detail": f"Built bundle chunk is {round(sz / 1024, 1)} KB (> 250 KB threshold); split routes or lazy-load.",
                    })
                continue

            if parts & BUILD_DIRS:
                continue

            # Unoptimized large raw images
            if (parts & STATIC_DIRS) and ext in IMAGE_EXTS:
                try:
                    sz = path.stat().st_size
                except OSError:
                    continue
                if sz > LARGE_IMAGE_BYTES:
                    findings.append({
                        "category": "unoptimized_image",
                        "severity": "medium",
                        "file": rel,
                        "line": None,
                        "detail": f"Large raw image ({round(sz / 1024, 1)} KB); convert to WebP/AVIF and add responsive sizing.",
                    })
                continue

            if name == "package.json":
                text = _read_text(path)
                if text:
                    _scan_package_json(rel, text, findings)
                continue

            if ext == ".sql":
                text = _read_text(path)
                if text:
                    sql_files.append((rel, text))
                    files_scanned += 1
                    for lineno, line in enumerate(text.splitlines(), 1):
                        if SELECT_STAR_RE.search(line):
                            findings.append({
                                "category": "select_star",
                                "severity": "medium",
                                "file": rel,
                                "line": lineno,
                                "detail": "SELECT * in SQL file fetches all columns; project only needed columns.",
                            })
                continue

            if ext in CODE_EXTS:
                text = _read_text(path)
                if text is not None:
                    files_scanned += 1
                    _scan_code(rel, ext, text, findings)

    _scan_sql_indexes(sql_files, findings)
    findings.sort(key=lambda f: (SEVERITY_RANK.get(f["severity"], 9), f["file"], f.get("line") or 0))
    for idx, item in enumerate(findings, 1):
        item["id"] = f"PERF-{idx:03d}"

    return {
        "root": str(root),
        "files_scanned": files_scanned,
        "findings": findings,
        "summary": {
            "by_severity": dict(Counter(f["severity"] for f in findings)),
            "by_category": dict(Counter(f["category"] for f in findings)),
        },
    }


def render_markdown(report):
    lines = ["# Performance Audit Report", ""]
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
        lines.append("No static performance bottlenecks flagged.")
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Target repository directory")
    cli.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    args = cli.parse_args(argv)
    if not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    report = scan(args.root)
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
