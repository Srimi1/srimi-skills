#!/usr/bin/env python3
"""Read-only codebase architecture mapper (never reads real .env files)."""

import argparse
from collections import Counter, defaultdict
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
    ".py", ".go", ".rs", ".java", ".kt", ".dart", ".rb", ".php", ".cs", ".sql",
}
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}

FRAMEWORK_SIGNATURES = {
    "next": "Next.js", "react": "React", "vue": "Vue", "svelte": "Svelte", "astro": "Astro",
    "express": "Express", "fastify": "Fastify", "hono": "Hono", "koa": "Koa",
    "prisma": "Prisma", "@prisma/client": "Prisma", "drizzle-orm": "Drizzle ORM",
    "@supabase/supabase-js": "Supabase", "firebase": "Firebase", "firebase-admin": "Firebase Admin",
    "tailwindcss": "Tailwind CSS", "zod": "Zod", "stripe": "Stripe", "openai": "OpenAI",
    "@anthropic-ai/sdk": "Anthropic", "fastapi": "FastAPI", "django": "Django", "flask": "Flask",
    "sqlalchemy": "SQLAlchemy", "pydantic": "Pydantic", "celery": "Celery",
}

ENTRYPOINT_NAMES = {
    "main.py", "app.py", "server.py", "manage.py", "wsgi.py", "asgi.py",
    "index.ts", "index.js", "server.ts", "server.js", "app.ts", "app.js", "main.ts", "main.js",
    "main.go", "main.rs", "lib.rs", "main.dart",
}
SCHEMA_FILE_RE = re.compile(
    r"(?:^|/)(?:schema\.prisma|models\.py|schema\.(?:ts|js)|firestore\.rules|storage\.rules|.*\.sql)$",
    re.I,
)
AUTH_MARKER_RE = re.compile(
    r"\b(?:jwt|jsonwebtoken|oauth|passport|next-auth|nextauth|getServerSession|verifyIdToken|"
    r"rbac|isAdmin|requireAuth|authMiddleware|Depends\s*\(\s*get_current_user|login_required)\b",
    re.I,
)
ROUTE_PATTERNS = [
    ("js", re.compile(r"\b(?:app|router)\.(get|post|put|patch|delete|all)\s*\(\s*['\"]([^'\"]+)['\"]", re.I)),
    ("py", re.compile(r"@(?:app|router|bp|blueprint)\.(get|post|put|patch|delete|route)\s*\(\s*['\"]([^'\"]+)['\"]", re.I)),
    ("go", re.compile(r"\b(?:HandleFunc|Handle|GET|POST|PUT|PATCH|DELETE)\s*\(\s*['\"]([^'\"]+)['\"]")),
]
ENV_REF_PATTERNS = [
    re.compile(r"\bprocess\.env\.([A-Z][A-Z0-9_]{2,})\b"),
    re.compile(r"\bprocess\.env\[['\"]([A-Z][A-Z0-9_]{2,})['\"]\]"),
    re.compile(r"\bimport\.meta\.env\.([A-Z][A-Z0-9_]{2,})\b"),
    re.compile(r"\bos\.environ(?:\.get)?\s*[\[\(]\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
    re.compile(r"\bos\.getenv\s*\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
    re.compile(r"\bos\.Getenv\s*\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]"),
]
ENV_KEY_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
MAKE_TARGET_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(?!=)")
REL_IMPORT_RE = re.compile(
    r"""(?:from\s+['"](\.[^'"]+)['"]|require\s*\(\s*['"](\.[^'"]+)['"]\s*\)|import\s*\(\s*['"](\.[^'"]+)['"]\s*\))"""
)


def _is_secret_env_file(name):
    lower = name.lower()
    if lower in ENV_TEMPLATES:
        return False
    return lower == ".env" or lower.startswith(".env.") or lower.endswith(".env") or lower == ".dev.vars"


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


def _norm_posix(path_str):
    parts = []
    for part in path_str.split("/"):
        if not part or part == ".":
            continue
        if part == ".." and parts:
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def _module_bucket(rel):
    parts = Path(rel).parts
    if len(parts) == 1:
        return "root"
    if parts[0] == "src" and len(parts) > 2:
        return f"src/{parts[1]}"
    return parts[0]


def _build_mermaid(edges):
    if not edges:
        return ""
    nodes = sorted({e["from"] for e in edges} | {e["to"] for e in edges})
    ids = {name: f"M{idx}" for idx, name in enumerate(nodes, 1)}
    lines = ["flowchart LR"]
    for name in nodes:
        safe = name.replace('"', "'")
        lines.append(f'    {ids[name]}["{safe}"]')
    for edge in edges[:25]:
        lines.append(f'    {ids[edge["from"]]} -->|"{edge["count"]}"| {ids[edge["to"]]}')
    return "\n".join(lines)


def analyze(root, max_depth=3):
    root = Path(root).resolve()
    lang_counts = Counter()
    lang_loc = Counter()
    dir_file_counts = Counter()
    frameworks = set()
    workspaces = []
    commands = {}
    ci_workflows = []
    entrypoints = []
    routes = []
    schema_files = []
    auth_files = []
    env_refs = defaultdict(list)
    env_template_keys = {}
    module_edges = Counter()
    infra_tools = set()
    total_files = 0

    for current, dirs, files in os.walk(root):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        rel_dir = here.relative_to(root).as_posix()
        depth = 0 if rel_dir == "." else len(Path(rel_dir).parts)

        for name in sorted(files):
            path = here / name
            if path.is_symlink() or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            total_files += 1

            # Record directory counts up to max_depth
            if depth <= max_depth:
                dir_file_counts[rel_dir] += 1
            else:
                clipped = "/".join(Path(rel).parts[:max_depth])
                dir_file_counts[clipped] += 1

            # Strictly skip real .env files (zero contents ever read!)
            if _is_secret_env_file(name):
                continue

            if name in ENV_TEMPLATES:
                text = _read_text(path) or ""
                keys = []
                for line in text.splitlines():
                    m = ENV_KEY_RE.match(line)
                    if m:
                        keys.append(m.group(1))
                env_template_keys[rel] = sorted(set(keys))
                continue

            if name in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml"):
                infra_tools.add("Docker")
            if path.suffix.lower() == ".tf":
                infra_tools.add("Terraform")
            if name == "package.json":
                text = _read_text(path)
                if text:
                    try:
                        pkg = json.loads(text)
                        if isinstance(pkg, dict):
                            ws = pkg.get("workspaces")
                            if isinstance(ws, list):
                                workspaces.extend(str(w) for w in ws)
                            elif isinstance(ws, dict) and isinstance(ws.get("packages"), list):
                                workspaces.extend(str(w) for w in ws["packages"])
                            for sec in ("dependencies", "devDependencies"):
                                deps = pkg.get(sec)
                                if isinstance(deps, dict):
                                    for d in deps:
                                        if d in FRAMEWORK_SIGNATURES:
                                            frameworks.add(FRAMEWORK_SIGNATURES[d])
                            scripts = pkg.get("scripts")
                            if isinstance(scripts, dict) and scripts:
                                commands[rel] = {k: str(v)[:120] for k, v in scripts.items()}
                    except json.JSONDecodeError:
                        pass
                continue
            if name == "Makefile":
                text = _read_text(path) or ""
                targets = []
                for line in text.splitlines():
                    m = MAKE_TARGET_RE.match(line)
                    if m and not m.group(1).startswith("."):
                        targets.append(m.group(1))
                if targets:
                    commands[rel] = {"targets": targets[:30]}
                continue
            if name == "pyproject.toml":
                text = _read_text(path) or ""
                for key, label in FRAMEWORK_SIGNATURES.items():
                    if re.search(rf"""['"]{re.escape(key)}(?:[\[\s<>=!~'"])""", text, re.I):
                        frameworks.add(label)
                continue
            if name == "go.mod":
                frameworks.add("Go")
            if name == "Cargo.toml":
                frameworks.add("Rust")
            if name == "pubspec.yaml":
                frameworks.add("Flutter/Dart")
            if rel.startswith(".github/workflows/") and path.suffix.lower() in (".yml", ".yaml"):
                text = _read_text(path) or ""
                nm = re.search(r"(?m)^name:\s*(.+)$", text)
                ci_workflows.append({
                    "file": rel,
                    "name": nm.group(1).strip().strip("'\"") if nm else path.stem,
                })
                continue

            if SCHEMA_FILE_RE.search(rel):
                schema_files.append(rel)

            ext = path.suffix.lower()
            if ext not in CODE_EXTS:
                continue

            text = _read_text(path)
            if text is None:
                continue
            non_empty = sum(1 for ln in text.splitlines() if ln.strip())
            lang_counts[ext] += 1
            lang_loc[ext] += non_empty

            if name in ENTRYPOINT_NAMES or rel.startswith(("cmd/", "bin/")):
                if len(rel.split("/")) <= 3 or name in ("main.go", "main.rs"):
                    entrypoints.append(rel)

            # Next.js App Router / Pages Router conventions
            if re.search(r"(?:^|/)app/.*/route\.(?:ts|js|tsx|jsx)$", rel):
                route_path = "/" + re.sub(r"(?:^.*)?app/|/route\.(?:ts|js|tsx|jsx)$", "", rel)
                routes.append({"method": "ROUTE", "path": route_path or "/", "file": rel, "line": 1})
            elif re.search(r"(?:^|/)app/.*/page\.(?:ts|js|tsx|jsx)$", rel):
                route_path = "/" + re.sub(r"(?:^.*)?app/|/page\.(?:ts|js|tsx|jsx)$", "", rel)
                routes.append({"method": "PAGE", "path": route_path or "/", "file": rel, "line": 1})

            for lineno, line in enumerate(text.splitlines(), 1):
                for kind, pat in ROUTE_PATTERNS:
                    m = pat.search(line)
                    if m:
                        if kind == "go":
                            routes.append({"method": "HANDLER", "path": m.group(1), "file": rel, "line": lineno})
                        else:
                            routes.append({"method": m.group(1).upper(), "path": m.group(2), "file": rel, "line": lineno})
                        break
                for epat in ENV_REF_PATTERNS:
                    for em in epat.finditer(line):
                        var = em.group(1)
                        loc = f"{rel}:{lineno}"
                        if loc not in env_refs[var] and len(env_refs[var]) < 10:
                            env_refs[var].append(loc)

            if AUTH_MARKER_RE.search(text):
                auth_files.append(rel)

            # Relative import edges between top-level module buckets
            src_bucket = _module_bucket(rel)
            src_dir = Path(rel).parent
            for im in REL_IMPORT_RE.finditer(text):
                spec = next((g for g in im.groups() if g), "")
                if spec:
                    resolved = _norm_posix((src_dir / spec).as_posix())
                    dst_bucket = _module_bucket(resolved)
                    if dst_bucket != src_bucket and dst_bucket:
                        module_edges[(src_bucket, dst_bucket)] += 1

    edge_list = [
        {"from": src, "to": dst, "count": cnt}
        for (src, dst), cnt in sorted(module_edges.items(), key=lambda x: (-x[1], x[0]))
    ]
    all_env_names = sorted(set(env_refs.keys()) | {k for vals in env_template_keys.values() for k in vals})

    return {
        "root": str(root),
        "total_files_scanned": total_files,
        "stack": {
            "languages": [
                {"extension": ext, "files": cnt, "non_empty_loc": lang_loc[ext]}
                for ext, cnt in lang_counts.most_common()
            ],
            "frameworks": sorted(frameworks),
            "infra": sorted(infra_tools),
            "workspaces": workspaces,
        },
        "directory_overview": [
            {"directory": d, "files": c} for d, c in sorted(dir_file_counts.items())
        ],
        "commands": commands,
        "ci_workflows": ci_workflows,
        "entrypoints": sorted(set(entrypoints)),
        "routes": routes[:80],
        "auth_boundary_files": sorted(set(auth_files))[:40],
        "data_schema_files": sorted(set(schema_files)),
        "env_var_names_only": {
            "note": "Names only — real .env files are never read.",
            "template_keys": env_template_keys,
            "code_references": {k: env_refs[k] for k in sorted(env_refs)},
            "all_names": all_env_names,
        },
        "module_dependencies": {
            "edges": edge_list[:30],
            "mermaid": _build_mermaid(edge_list),
        },
    }


def render_markdown(report):
    lines = ["# Repository Architecture Map", ""]
    lines.append(f"- **Target**: `{report['root']}`")
    lines.append(f"- **Files scanned**: {report['total_files_scanned']}")
    lines.append(f"- **Frameworks**: {', '.join(report['stack']['frameworks']) or 'None detected'}")
    lines.append(f"- **Infra**: {', '.join(report['stack']['infra']) or 'None detected'}")
    lines.append("")
    lines.append("## Languages")
    for item in report["stack"]["languages"][:10]:
        lines.append(f"- `{item['extension']}`: {item['files']} files ({item['non_empty_loc']} LOC)")
    lines.append("")
    lines.append("## Entrypoints")
    for ep in report["entrypoints"] or ["(none detected)"]:
        lines.append(f"- `{ep}`")
    lines.append("")
    lines.append("## Routes (sample)")
    for r in report["routes"][:25]:
        lines.append(f"- `{r['method']} {r['path']}` — `{r['file']}:{r['line']}`")
    if not report["routes"]:
        lines.append("- None detected.")
    lines.append("")
    lines.append("## Auth & Data Boundaries")
    lines.append(f"- **Schema/rules files**: {', '.join(f'`{s}`' for s in report['data_schema_files']) or 'None'}")
    lines.append(f"- **Auth-marker files**: {', '.join(f'`{a}`' for a in report['auth_boundary_files'][:15]) or 'None'}")
    lines.append("")
    lines.append("## Env Var Names (Zero Values Read)")
    lines.append(", ".join(f"`{n}`" for n in report["env_var_names_only"]["all_names"]) or "None detected.")
    if report["module_dependencies"]["mermaid"]:
        lines.append("")
        lines.append("## Module Dependency Graph")
        lines.append("```mermaid")
        lines.append(report["module_dependencies"]["mermaid"])
        lines.append("```")
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Target repository directory")
    cli.add_argument("--max-depth", type=int, default=3, help="Directory summary max depth")
    cli.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    args = cli.parse_args(argv)
    if not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    report = analyze(args.root, max_depth=max(1, args.max_depth))
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
