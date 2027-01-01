"""Shared helpers for the Audit scanners (Python standard library only)."""

import os
from pathlib import Path
import subprocess

MAX_FILE_BYTES = 5_000_000

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", ".tox", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", ".gradle", ".idea", ".dart_tool", "Pods", ".terraform",
    ".turbo", ".cache", ".parcel-cache", ".pnpm-store", ".yarn",
}

GENERATED_DIRS = {
    "dist", "build", "out", ".next", ".nuxt", ".output", ".svelte-kit", ".vercel", ".netlify",
    "storybook-static", "coverage", "target", ".expo", "web-build",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tif", ".tiff", ".psd", ".avif",
    ".heic", ".pdf", ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".jar", ".war", ".class",
    ".so", ".dylib", ".dll", ".exe", ".bin", ".o", ".a", ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp3", ".mp4", ".mov", ".avi", ".wav", ".ogg", ".webm", ".flac", ".sqlite", ".sqlite3", ".db",
    ".pyc", ".lockb", ".wasm", ".node", ".icns", ".car",
}

LOCKFILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock",
    "poetry.lock", "Pipfile.lock", "uv.lock", "Cargo.lock", "go.sum", "composer.lock", "Gemfile.lock",
    "pubspec.lock", "Podfile.lock",
}

CODE_EXTENSIONS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro", ".py", ".dart", ".go",
    ".kt", ".kts", ".swift", ".rb", ".php", ".java", ".cs", ".rs",
}


def is_binary_name(name):
    return Path(name).suffix.lower() in BINARY_EXTENSIONS


def iter_files(root, include_generated=True, include_node_modules=False):
    """Yield regular files under ``root`` in a stable order, skipping tool and cache folders."""
    root = Path(root)
    for current, dirs, files in os.walk(root):
        here = Path(current)
        keep = []
        for name in dirs:
            if name == "node_modules":
                if include_node_modules:
                    keep.append(name)
                continue
            if name in SKIP_DIRS:
                continue
            if not include_generated and name in GENERATED_DIRS:
                continue
            if name == "cache" and here.name == ".next":
                continue
            if (here / name / "pyvenv.cfg").exists():
                continue
            keep.append(name)
        dirs[:] = sorted(keep)
        for name in sorted(files):
            path = here / name
            if path.is_symlink() or not path.is_file():
                continue
            yield path


def read_text(path, limit=MAX_FILE_BYTES):
    """Return decoded text, or ``None`` for unreadable, oversized, or binary files."""
    try:
        if path.stat().st_size > limit:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def relpath(path, root):
    return Path(path).relative_to(root).as_posix()


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def run_git(root, *args, timeout=60):
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def is_git_repo(root):
    out = run_git(root, "rev-parse", "--is-inside-work-tree")
    return out is not None and out.strip() == b"true"


def tracked_files(root):
    out = run_git(root, "ls-files", "-z")
    if out is None:
        return None
    return {item for item in out.decode("utf-8", errors="replace").split("\0") if item}


def is_ignored(root, rel):
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "-q", rel], capture_output=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    return None


SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def severity_key(finding):
    return (SEVERITY_RANK.get(finding.get("severity"), 9), finding.get("file") or "", finding.get("line") or 0)
