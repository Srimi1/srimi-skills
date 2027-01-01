#!/usr/bin/env python3
"""Read-only migration baseline inventory, blast-radius wave planner, and deprecation scanner."""

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", ".tox",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", ".nuxt", ".output",
    "dist", "build", "out", "coverage", "target", ".dart_tool", "Pods",
}
CODE_EXTS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro",
    ".py", ".go", ".rs", ".java", ".kt", ".dart", ".rb", ".php", ".cs",
}

BUILTIN_DEPRECATIONS = [
    ("react_lifecycle_legacy", re.compile(r"\b(?:componentWillMount|componentWillReceiveProps|componentWillUpdate)\s*\("),
     "Legacy React lifecycle method removed in React 18/19."),
    ("react_dom_render", re.compile(r"\bReactDOM\.render\s*\("),
     "ReactDOM.render() was replaced by createRoot() in React 18+."),
    ("node_new_buffer", re.compile(r"\bnew\s+Buffer\s*\("),
     "Deprecated/unsafe Node new Buffer(); use Buffer.from() or Buffer.alloc()."),
    ("node_url_parse", re.compile(r"\burl\.parse\s*\("),
     "Deprecated Node url.parse(); use WHATWG new URL()."),
    ("py_datetime_utcnow", re.compile(r"\bdatetime\.utcnow\s*\("),
     "Deprecated in Python 3.12+; use datetime.now(timezone.utc)."),
    ("py_get_event_loop", re.compile(r"\basyncio\.get_event_loop\s*\("),
     "Deprecated outside running loop in Python 3.12+; use asyncio.run() / get_running_loop()."),
    ("py_pkg_resources", re.compile(r"\b(?:import\s+pkg_resources|from\s+pkg_resources\b)"),
     "pkg_resources is deprecated; use importlib.metadata."),
    ("pydantic_v1_validator", re.compile(r"^\s*@validator\s*\(", re.M),
     "Pydantic v1 @validator; migrate to @field_validator in Pydantic v2."),
    ("pydantic_v1_dict", re.compile(r"\.dict\s*\(\s*\)"),
     "Potential Pydantic v1 .dict() call; migrate to .model_dump() in v2."),
    ("sqlalchemy_query_get", re.compile(r"\.query\([^)]*\)\.get\s*\("),
     "SQLAlchemy 1.x Query.get(); migrate to Session.get() in 2.x."),
]

IMPORT_SPEC_RE = re.compile(
    r"""(?:from\s+['"]([^'"]+)['"]|require\s*\(\s*['"]([^'"]+)['"]\s*\)|import\s*\(\s*['"]([^'"]+)['"]\s*\)|"""
    r"""^\s*import\s+['"]([^'"]+)['"]|^\s*from\s+([A-Za-z0-9_.]+)\s+import\b|^\s*import\s+([A-Za-z0-9_.]+))""",
    re.M,
)
DOCKER_FROM_RE = re.compile(r"(?im)^FROM\s+(\S+)")
MAKE_TARGET_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(?!=)")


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


def _extract_baseline(root):
    baseline = {"runtimes": {}, "docker_images": [], "dependencies": {}, "verification_commands": []}
    for name in (".nvmrc", ".node-version", ".python-version"):
        p = root / name
        if p.is_file() and not p.is_symlink():
            baseline["runtimes"][name] = p.read_text(encoding="utf-8", errors="replace").strip()[:40]

    pkg_path = root / "package.json"
    if pkg_path.is_file() and not pkg_path.is_symlink():
        text = _read_text(pkg_path)
        if text:
            try:
                data = json.loads(text)
                if isinstance(data, dict):
                    if isinstance(data.get("engines"), dict):
                        baseline["runtimes"]["package.json:engines"] = data["engines"]
                    deps = {}
                    for sec in ("dependencies", "devDependencies"):
                        if isinstance(data.get(sec), dict):
                            deps.update({k: str(v) for k, v in data[sec].items()})
                    baseline["dependencies"]["npm"] = dict(sorted(deps.items()))
                    scripts = data.get("scripts")
                    if isinstance(scripts, dict):
                        for k in ("test", "build", "lint", "typecheck", "check"):
                            if k in scripts:
                                baseline["verification_commands"].append(f"npm run {k}")
            except json.JSONDecodeError:
                pass

    req_path = root / "requirements.txt"
    if req_path.is_file() and not req_path.is_symlink():
        text = _read_text(req_path) or ""
        py_deps = {}
        for ln in text.splitlines():
            clean = ln.split("#", 1)[0].strip()
            if clean and not clean.startswith("-"):
                m = re.match(r"^([A-Za-z0-9_.-]+)(.*)$", clean)
                if m:
                    py_deps[m.group(1)] = m.group(2).strip() or "*"
        if py_deps:
            baseline["dependencies"]["python"] = dict(sorted(py_deps.items()))

    for name in ("go.mod", "Cargo.toml", "pyproject.toml"):
        p = root / name
        if p.is_file() and not p.is_symlink():
            text = _read_text(p) or ""
            if name == "go.mod":
                gm = re.search(r"(?m)^go\s+([\d.]+)", text)
                if gm:
                    baseline["runtimes"]["go.mod"] = gm.group(1)
            elif name == "pyproject.toml":
                pm = re.search(r'(?m)^requires-python\s*=\s*"([^"]+)"', text)
                if pm:
                    baseline["runtimes"]["pyproject.toml:requires-python"] = pm.group(1)

    for df in ("Dockerfile", "docker/Dockerfile"):
        p = root / df
        if p.is_file() and not p.is_symlink():
            text = _read_text(p) or ""
            for m in DOCKER_FROM_RE.finditer(text):
                baseline["docker_images"].append({"file": df, "image": m.group(1)})

    mk = root / "Makefile"
    if mk.is_file() and not mk.is_symlink():
        text = _read_text(mk) or ""
        for ln in text.splitlines():
            m = MAKE_TARGET_RE.match(ln)
            if m and m.group(1) in ("test", "build", "lint", "check"):
                baseline["verification_commands"].append(f"make {m.group(1)}")

    return baseline


def _collect_inbound_refs(file_texts):
    all_files = list(file_texts.keys())
    inbound = defaultdict(set)
    for src, text in file_texts.items():
        src_dir = Path(src).parent
        for m in IMPORT_SPEC_RE.finditer(text):
            spec = next((g for g in m.groups() if g), "")
            if not spec:
                continue
            if spec.startswith("."):
                norm = _norm_posix((src_dir / spec).as_posix())
                for cand in all_files:
                    if cand == src:
                        continue
                    no_ext = cand.rsplit(".", 1)[0]
                    if cand == norm or no_ext == norm or no_ext == f"{norm}/index":
                        inbound[cand].add(src)
            else:
                tail = spec.replace(".", "/").split("/")[-1]
                for cand in all_files:
                    if cand == src:
                        continue
                    if Path(cand).stem == tail and (tail != "index" or spec.replace(".", "/") in cand):
                        inbound[cand].add(src)
    return {k: sorted(v) for k, v in inbound.items()}


def _classify_wave(inbound_count):
    if inbound_count == 0:
        return "wave_1_leaf"
    if inbound_count <= 3:
        return "wave_2_internal"
    return "wave_3_core"


def _package_matches(spec, target):
    if not spec or spec.startswith("."):
        return False
    return spec == target or spec.startswith(target + "/") or spec.startswith(target + ".")


def inventory(root, packages=None, custom_patterns=None):
    root = Path(root).resolve()
    packages = list(packages or [])
    compiled_custom = []
    for raw in custom_patterns or []:
        compiled_custom.append((raw, re.compile(raw)))

    baseline = _extract_baseline(root)

    is_git = _run_git(root, "rev-parse", "--is-inside-work-tree") is not None
    git_state = {"git_repository": is_git, "branch": None, "head": None, "dirty": False, "dirty_count": 0}
    if is_git:
        git_state["branch"] = (_run_git(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip() or None
        git_state["head"] = (_run_git(root, "rev-parse", "--short", "HEAD") or "").strip() or None
        st = _run_git(root, "status", "--porcelain") or ""
        dirty_lines = [ln for ln in st.splitlines() if ln.strip()]
        git_state["dirty"] = bool(dirty_lines)
        git_state["dirty_count"] = len(dirty_lines)

    file_texts = {}
    for current, dirs, files in os.walk(root):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = here / name
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix.lower() not in CODE_EXTS:
                continue
            text = _read_text(path)
            if text is not None:
                file_texts[path.relative_to(root).as_posix()] = text

    inbound = _collect_inbound_refs(file_texts)

    # Track package usages (either explicitly requested or top external imports)
    target_sites = defaultdict(list)
    ext_counts = Counter()
    for rel, text in sorted(file_texts.items()):
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in IMPORT_SPEC_RE.finditer(line):
                spec = next((g for g in m.groups() if g), "")
                if not spec or spec.startswith("."):
                    continue
                if packages:
                    for pkg in packages:
                        if _package_matches(spec, pkg):
                            target_sites[pkg].append({"file": rel, "line": lineno, "specifier": spec})
                else:
                    root_pkg = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0].split(".")[0]
                    ext_counts[root_pkg] += 1

    # Deprecation burn-down scanner
    deprecations = []
    affected_files = set()
    for rel, text in sorted(file_texts.items()):
        for key, pat, advice in BUILTIN_DEPRECATIONS:
            hits = list(pat.finditer(text))
            if hits:
                affected_files.add(rel)
                deprecations.append({
                    "kind": key,
                    "source": "builtin",
                    "file": rel,
                    "count": len(hits),
                    "first_line": text.count("\n", 0, hits[0].start()) + 1,
                    "advice": advice,
                })
        for raw_pat, pat in compiled_custom:
            hits = list(pat.finditer(text))
            if hits:
                affected_files.add(rel)
                deprecations.append({
                    "kind": f"custom:{raw_pat}",
                    "source": "custom",
                    "file": rel,
                    "count": len(hits),
                    "first_line": text.count("\n", 0, hits[0].start()) + 1,
                    "advice": f"Matches custom migration pattern /{raw_pat}/.",
                })

    for sites in target_sites.values():
        for s in sites:
            affected_files.add(s["file"])

    # Assign wave classification to every affected file
    waves = {"wave_1_leaf": [], "wave_2_internal": [], "wave_3_core": []}
    for rel in sorted(affected_files):
        refs = inbound.get(rel, [])
        wave = _classify_wave(len(refs))
        waves[wave].append({"file": rel, "inbound_ref_count": len(refs), "referenced_by": refs[:10]})

    for idx, item in enumerate(deprecations, 1):
        item["id"] = f"MIG-{idx:03d}"

    return {
        "root": str(root),
        "git_preflight": git_state,
        "baseline": baseline,
        "target_packages": {k: v for k, v in sorted(target_sites.items())},
        "top_imported_packages": [{"package": p, "imports": c} for p, c in ext_counts.most_common(15)] if not packages else [],
        "deprecations": deprecations,
        "migration_waves": waves,
        "summary": {
            "total_deprecation_hits": sum(d["count"] for d in deprecations),
            "affected_files": len(affected_files),
            "wave_counts": {k: len(v) for k, v in waves.items()},
        },
    }


def render_markdown(report):
    gp = report["git_preflight"]
    lines = ["# Migration Inventory & Wave Plan", ""]
    lines.append(f"- **Target**: `{report['root']}`")
    lines.append(f"- **Git**: branch `{gp['branch']}`, HEAD `{gp['head']}`, dirty={gp['dirty']} ({gp['dirty_count']} file(s))")
    lines.append(f"- **Verification commands**: {', '.join(f'`{c}`' for c in report['baseline']['verification_commands']) or 'None detected'}")
    lines.append("")
    if report["baseline"]["runtimes"] or report["baseline"]["docker_images"]:
        lines.append("## Runtime Baseline")
        for k, v in report["baseline"]["runtimes"].items():
            lines.append(f"- `{k}`: `{v}`")
        for img in report["baseline"]["docker_images"]:
            lines.append(f"- `{img['file']}`: `{img['image']}`")
        lines.append("")
    lines.append("## Deprecation Hits (Burn-Down)")
    if report["deprecations"]:
        lines.append("| ID | Kind | File | Count | Advice |")
        lines.append("| --- | --- | --- | --- | --- |")
        for d in report["deprecations"]:
            lines.append(f"| {d['id']} | `{d['kind']}` | `{d['file']}:{d['first_line']}` | {d['count']} | {d['advice']} |")
    else:
        lines.append("No deprecated API hits detected.")
    lines.append("")
    lines.append("## Reversible Migration Waves")
    for wave_name, items in report["migration_waves"].items():
        lines.append(f"### `{wave_name}` ({len(items)} file(s))")
        for it in items:
            lines.append(f"- `{it['file']}` (inbound refs: {it['inbound_ref_count']})")
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Target repository directory")
    cli.add_argument("--package", action="append", default=[], help="Package name to trace (repeatable)")
    cli.add_argument("--pattern", action="append", default=[], help="Custom deprecation regex (repeatable)")
    cli.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    args = cli.parse_args(argv)
    if not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    try:
        report = inventory(args.root, packages=args.package, custom_patterns=args.pattern)
    except re.error as exc:
        print(json.dumps({"error": f"Invalid --pattern regex: {exc}"}), file=sys.stderr)
        return 2
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
