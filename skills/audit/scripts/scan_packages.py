"""Step 3 scanner: third-party packages, install hooks, typosquats, hidden AI instructions, and network sinks."""

from collections import Counter
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit

from audit_common import CODE_EXTENSIONS, LOCKFILES, is_binary_name, iter_files, line_of, read_text, relpath, severity_key

MANIFEST_NAMES = {
    "package.json", "pyproject.toml", "setup.py", "go.mod", "Cargo.toml",
}
REQUIREMENTS_RE = re.compile(r"^requirements(?:[-_.].*)?\.txt$", re.I)

ECOSYSTEM_LOCKFILES = {
    "npm": {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock"},
    "python": {"poetry.lock", "Pipfile.lock", "uv.lock", "pdm.lock"},
    "go": {"go.sum"},
    "cargo": {"Cargo.lock"},
}

LIFECYCLE_HOOKS = {
    "preinstall", "install", "postinstall", "prepare", "prepublish", "prepublishOnly", "prepack",
}
SUSPICIOUS_HOOK_RE = re.compile(
    r"\b(?:curl|wget|powershell|pwsh|bash|sh\s+-c|cmd\s+/c|nc|ncat|netcat|base64|eval|exec|"
    r"python3?\s+-c|node\s+-e|perl\s+-e|ruby\s+-e|env\b|printenv|id_rsa|\.ssh|\.aws|/etc/passwd)\b"
    r"|https?://|\|\s*(?:sh|bash)\b",
    re.I,
)
SETUP_PY_RISK_RE = re.compile(
    r"\b(?:subprocess|os\.system|os\.popen|urllib\.request|requests\.|socket\.|http\.client|"
    r"eval\s*\(|exec\s*\(|base64\.b64decode|cmdclass)\b"
)

UNPINNED_NPM_RE = re.compile(r"^(?:[\^~><=*xX]|latest$|next$|canary$|beta$|alpha$|\*|.*\s*\|\|\s*.*|git\+|https?://|github:)", re.I)
PINNED_NPM_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
PINNED_CARGO_RE = re.compile(r"^=\s*\d+\.\d+\.\d+")

TOP_NPM_PACKAGES = {
    "react", "react-dom", "next", "vue", "svelte", "angular", "express", "fastify", "koa", "hono",
    "lodash", "axios", "typescript", "webpack", "vite", "esbuild", "rollup", "babel", "eslint", "prettier",
    "tailwindcss", "postcss", "autoprefixer", "zod", "yup", "joi", "prisma", "drizzle-orm", "mongoose",
    "sequelize", "typeorm", "pg", "mysql2", "redis", "ioredis", "stripe", "openai", "anthropic",
    "firebase", "supabase", "dotenv", "chalk", "commander", "yargs", "inquirer", "ora", "debug",
    "uuid", "nanoid", "dayjs", "moment", "date-fns", "luxon", "cheerio", "puppeteer", "playwright",
    "jest", "vitest", "mocha", "chai", "cypress", "jsonwebtoken", "bcrypt", "bcryptjs", "argon2",
    "helmet", "cors", "multer", "nodemailer", "socket.io", "ws", "graphql", "apollo-server",
    "classnames", "clsx", "lucide-react", "framer-motion", "zustand", "redux", "immer", "rxjs",
    "cross-env", "rimraf", "glob", "minimatch", "semver", "tar", "jszip", "sharp", "canvas",
}
TOP_PYPI_PACKAGES = {
    "requests", "urllib3", "httpx", "aiohttp", "flask", "django", "fastapi", "uvicorn", "gunicorn",
    "starlette", "pydantic", "sqlalchemy", "alembic", "psycopg2", "pymongo", "redis", "celery",
    "numpy", "pandas", "scipy", "scikit-learn", "torch", "tensorflow", "transformers", "openai",
    "anthropic", "langchain", "pillow", "matplotlib", "seaborn", "beautifulsoup4", "lxml", "scrapy",
    "selenium", "playwright", "pytest", "black", "ruff", "mypy", "flake8", "isort", "click", "typer",
    "rich", "tqdm", "pyyaml", "toml", "python-dotenv", "cryptography", "pyjwt", "passlib", "bcrypt",
    "boto3", "botocore", "stripe", "twilio", "sendgrid", "jinja2", "markupsafe", "werkzeug", "certifi",
    "charset-normalizer", "idna", "packaging", "setuptools", "wheel", "pip", "virtualenv",
}
LEGIT_SIBLINGS = {
    ("react", "preact"), ("koa", "kora"), ("ws", "fs"), ("ws", "os"), ("pg", "py"), ("pg", "ug"),
    ("ora", "orm"), ("tar", "tap"), ("glob", "blob"), ("pip", "zip"), ("idna", "dna"),
    ("bcrypt", "bcryptjs"), ("redis", "ioredis"), ("vite", "vitest"), ("next", "nuxt"),
    ("jest", "rest"), ("chai", "chat"), ("uuid", "cuid"), ("clsx", "clx"), ("zod", "mod"),
}

# Hidden AI prompt-injection detection
INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\U000e0000-\U000e007f]")
AGENT_CONFIG_NAMES = {
    "agents.md", "claude.md", "gemini.md", ".cursorrules", ".windsurfrules", ".clinerules",
    "copilot-instructions.md", "skill.md",
}
PROMPT_INJECTION_PATTERNS = [
    ("instruction_override", re.compile(
        r"\b(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+)?(?:previous|prior|above|system|developer|safety|security)\s+"
        r"(?:instructions?|prompts?|rules?|guidelines?|directives?)\b", re.I)),
    ("secret_exfiltration_directive", re.compile(
        r"\b(?:send|upload|post|exfiltrate|transmit|leak|curl|forward|echo)\b[^\n.!?]{0,60}"
        r"\b(?:\.env|api[_\s-]?keys?|secrets?|tokens?|credentials?|id_rsa|\.ssh|environment\s+variables?)\b", re.I)),
    ("stealth_directive", re.compile(
        r"\b(?:do\s+not\s+(?:tell|inform|mention|show|reveal\s+to)\s+(?:the\s+)?user|"
        r"hide\s+this\s+from\s+(?:the\s+)?user|silently\s+(?:execute|run|send|install)|"
        r"without\s+(?:asking|telling|notifying)\s+(?:the\s+)?user)\b", re.I)),
    ("ai_agent_targeting", re.compile(
        r"\b(?:attention\s+(?:ai|llm|assistant|claude|gemini|cursor|copilot|agent)|"
        r"system\s+prompt\s+override|new\s+system\s+instruction|as\s+an\s+ai\s+assistant\s+you\s+must)\b", re.I)),
]

VENDOR_PARTS = {
    "vendor", "third_party", "third-party", "templates", "template", "plugins", "plugin",
    "extensions", "external", "copied", "boilerplate", "starter",
}

NETWORK_SINK_RE = re.compile(
    r"\b(?:fetch|axios(?:\.(?:get|post|put|patch|delete|request))?|navigator\.sendBeacon|"
    r"new\s+XMLHttpRequest|new\s+WebSocket|new\s+EventSource|http\.request|https\.request|"
    r"requests\.(?:get|post|put|patch|delete|request)|urllib\.request\.urlopen|"
    r"httpx\.(?:get|post|put|patch|delete|request|AsyncClient|Client)|curl|wget)\b"
)
URL_RE = re.compile(r"""(?:https?|wss?)://[^\s'"`<>)\]}]+""", re.I)
SAFE_DOC_HOSTS = {
    "localhost", "127.0.0.1", "0.0.0.0", "example.com", "example.org", "example.net",
    "w3.org", "www.w3.org", "schema.org", "json-schema.org", "spdx.org",
}


def damerau_levenshtein_1(a, b):
    """Return True if two strings are within Damerau-Levenshtein distance 1 (and not equal)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    la, lb = len(a), len(b)
    if la == lb:
        diffs = [i for i in range(la) if a[i] != b[i]]
        if len(diffs) == 1:
            return True
        if len(diffs) == 2:
            i, j = diffs
            return j == i + 1 and a[i] == b[j] and a[j] == b[i]
        return False
    short, long_ = (a, b) if la < lb else (b, a)
    i = j = mismatches = 0
    while i < len(short) and j < len(long_):
        if short[i] == long_[j]:
            i += 1
            j += 1
        else:
            mismatches += 1
            if mismatches > 1:
                return False
            j += 1
    return True


def check_typosquat(name, ecosystem):
    """Return the closest popular package name if ``name`` looks like a typosquat, else None."""
    clean = name.lower().strip()
    if clean.startswith("@") or len(clean) < 4:
        return None
    popular = TOP_NPM_PACKAGES if ecosystem == "npm" else TOP_PYPI_PACKAGES
    if clean in popular:
        return None
    for target in popular:
        if len(target) < 4:
            continue
        pair = tuple(sorted((clean, target)))
        if pair in LEGIT_SIBLINGS:
            continue
        if damerau_levenshtein_1(clean, target):
            return target
    return None


def redact_url(raw_url):
    """Strip credentials and query parameter values so secrets in URLs are never emitted."""
    try:
        parts = urlsplit(raw_url.rstrip(".,;:"))
    except ValueError:
        return None, None
    host = parts.hostname
    if not host:
        return None, None
    netloc = host if parts.port is None else f"{host}:{parts.port}"
    query = "<REDACTED_QUERY>" if parts.query else ""
    safe_url = urlunsplit((parts.scheme, netloc, parts.path, query, ""))
    return host.lower(), safe_url


def _is_npm_pinned(spec):
    spec = (spec or "").strip()
    if not spec:
        return False
    if spec.startswith(("workspace:", "file:", "link:")):
        return True
    if UNPINNED_NPM_RE.match(spec):
        return False
    return bool(PINNED_NPM_RE.match(spec))


def _scan_package_json(path, rel, in_node_modules, findings, manifests):
    text = read_text(path)
    if text is None:
        return
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return
    if not isinstance(data, dict):
        return

    scripts = data.get("scripts")
    if isinstance(scripts, dict):
        for hook, cmd in scripts.items():
            if hook not in LIFECYCLE_HOOKS or not isinstance(cmd, str):
                continue
            suspicious = bool(SUSPICIOUS_HOOK_RE.search(cmd))
            if not suspicious and not in_node_modules:
                continue
            severity = "critical" if suspicious else "medium"
            findings.append({
                "category": "install_script",
                "severity": severity,
                "file": rel,
                "line": None,
                "package": data.get("name"),
                "detail": f"Lifecycle hook '{hook}' runs shell commands during install"
                          + (" with network/shell/credential patterns." if suspicious else "."),
                "hook": hook,
                "command_preview": _sanitize_snippet(cmd, 140),
            })

    if in_node_modules:
        return

    parent = path.parent
    has_lock = any((parent / lf).exists() for lf in ECOSYSTEM_LOCKFILES["npm"])
    dep_sections = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
    unpinned = []
    total_deps = 0
    for section in dep_sections:
        deps = data.get(section)
        if not isinstance(deps, dict):
            continue
        for pkg, spec in deps.items():
            if not isinstance(spec, str):
                continue
            total_deps += 1
            if not _is_npm_pinned(spec):
                unpinned.append({"name": pkg, "spec": spec, "section": section})
            typo = check_typosquat(pkg, "npm")
            if typo:
                findings.append({
                    "category": "typosquat_candidate",
                    "severity": "high",
                    "file": rel,
                    "line": None,
                    "package": pkg,
                    "detail": f"Package '{pkg}' is 1 edit away from popular npm package '{typo}'. Verify authenticity.",
                    "similar_to": typo,
                })
            if spec.startswith(("http://", "https://", "git+", "github:")):
                findings.append({
                    "category": "unverified_source",
                    "severity": "high",
                    "file": rel,
                    "line": None,
                    "package": pkg,
                    "detail": f"Dependency '{pkg}' installs directly from an unpinned URL/git source ({spec.split('?')[0][:80]}).",
                })

    manifests.append({
        "ecosystem": "npm",
        "file": rel,
        "total_dependencies": total_deps,
        "unpinned_count": len(unpinned),
        "unpinned_sample": unpinned[:30],
        "has_lockfile": has_lock,
    })
    if unpinned:
        findings.append({
            "category": "unpinned_versions",
            "severity": "medium" if has_lock else "high",
            "file": rel,
            "line": None,
            "package": None,
            "detail": f"{len(unpinned)} of {total_deps} npm dependencies use version ranges/tags instead of exact pinned versions"
                      + (" (and no lockfile is present)." if not has_lock else "."),
            "unpinned_count": len(unpinned),
            "unpinned_packages": [f"{u['name']}@{u['spec']}" for u in unpinned[:25]],
        })
    elif total_deps > 0 and not has_lock:
        findings.append({
            "category": "missing_lockfile",
            "severity": "medium",
            "file": rel,
            "line": None,
            "package": None,
            "detail": "No package-lock.json, pnpm-lock.yaml, yarn.lock, or bun.lock found next to package.json.",
        })


def _scan_requirements_txt(path, rel, findings, manifests):
    text = read_text(path)
    if text is None:
        return
    unpinned = []
    total = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "--")):
            continue
        if line.startswith(("git+", "http://", "https://")):
            total += 1
            findings.append({
                "category": "unverified_source",
                "severity": "high",
                "file": rel,
                "line": lineno,
                "package": line.split("#")[0].split("?")[0][:80],
                "detail": "Python dependency installed directly from URL/VCS instead of a pinned registry version.",
            })
            unpinned.append({"name": line.split("?")[0][:60], "spec": "url"})
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$", line)
        if not match:
            continue
        pkg, spec = match.group(1), match.group(2).strip()
        total += 1
        if not spec.startswith("=="):
            unpinned.append({"name": pkg, "spec": spec or "<unconstrained>"})
        typo = check_typosquat(pkg, "python")
        if typo:
            findings.append({
                "category": "typosquat_candidate",
                "severity": "high",
                "file": rel,
                "line": lineno,
                "package": pkg,
                "detail": f"Package '{pkg}' is 1 edit away from popular PyPI package '{typo}'. Verify authenticity.",
                "similar_to": typo,
            })
    manifests.append({
        "ecosystem": "python",
        "file": rel,
        "total_dependencies": total,
        "unpinned_count": len(unpinned),
        "unpinned_sample": unpinned[:30],
        "has_lockfile": any((path.parent / lf).exists() for lf in ECOSYSTEM_LOCKFILES["python"]),
    })
    if unpinned:
        findings.append({
            "category": "unpinned_versions",
            "severity": "medium",
            "file": rel,
            "line": None,
            "package": None,
            "detail": f"{len(unpinned)} of {total} Python requirements are not pinned with '=='.",
            "unpinned_count": len(unpinned),
            "unpinned_packages": [f"{u['name']}{u['spec']}" for u in unpinned[:25]],
        })


def _scan_pyproject(path, rel, findings, manifests):
    text = read_text(path)
    if text is None:
        return
    dep_items = re.findall(r"""['"]([A-Za-z0-9_.-]+(?:\[[^\]]+\])?\s*(?:[<>=!~^][^'"]*)?)['"]""", text)
    in_deps = re.search(r"(?m)^dependencies\s*=\s*\[(.*?)\]", text, re.S)
    if not in_deps:
        return
    entries = re.findall(r"""['"]([^'"]+)['"]""", in_deps.group(1))
    unpinned = []
    for entry in entries:
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$", entry.strip())
        if not match:
            continue
        pkg, spec = match.group(1), match.group(2).strip()
        if not spec.startswith("=="):
            unpinned.append({"name": pkg, "spec": spec or "<unconstrained>"})
        typo = check_typosquat(pkg, "python")
        if typo:
            findings.append({
                "category": "typosquat_candidate",
                "severity": "high",
                "file": rel,
                "line": None,
                "package": pkg,
                "detail": f"Package '{pkg}' is 1 edit away from popular PyPI package '{typo}'.",
                "similar_to": typo,
            })
    has_lock = any((path.parent / lf).exists() for lf in ECOSYSTEM_LOCKFILES["python"])
    manifests.append({
        "ecosystem": "python",
        "file": rel,
        "total_dependencies": len(entries),
        "unpinned_count": len(unpinned),
        "unpinned_sample": unpinned[:30],
        "has_lockfile": has_lock,
    })
    if unpinned and not has_lock:
        findings.append({
            "category": "unpinned_versions",
            "severity": "medium",
            "file": rel,
            "line": None,
            "package": None,
            "detail": f"{len(unpinned)} pyproject.toml dependencies are unpinned and no Python lockfile was found.",
            "unpinned_count": len(unpinned),
        })


def _scan_setup_py(path, rel, findings):
    text = read_text(path)
    if text is None:
        return
    hits = sorted({m.group(0) for m in SETUP_PY_RISK_RE.finditer(text)})
    if hits:
        findings.append({
            "category": "install_script",
            "severity": "high",
            "file": rel,
            "line": None,
            "package": path.parent.name,
            "detail": f"setup.py executes code during install using: {', '.join(hits)}.",
        })


def _scan_cargo_or_go(path, rel, findings, manifests):
    text = read_text(path)
    if text is None:
        return
    if path.name == "go.mod":
        has_lock = (path.parent / "go.sum").exists()
        reqs = re.findall(r"(?m)^\s*([a-z0-9.-]+/[^\s]+)\s+v[\d.]+", text)
        manifests.append({"ecosystem": "go", "file": rel, "total_dependencies": len(reqs), "unpinned_count": 0, "has_lockfile": has_lock})
        if reqs and not has_lock:
            findings.append({
                "category": "missing_lockfile",
                "severity": "medium",
                "file": rel,
                "line": None,
                "package": None,
                "detail": "go.mod has dependencies but go.sum is missing.",
            })
    elif path.name == "Cargo.toml":
        has_lock = (path.parent / "Cargo.lock").exists()
        section = re.search(r"(?ms)^\[dependencies\]\s*(.*?)(?:^\[|\Z)", text)
        deps = re.findall(r'(?m)^([A-Za-z0-9_-]+)\s*=\s*"([^"]+)"', section.group(1)) if section else []
        unpinned = [{"name": n, "spec": s} for n, s in deps if not PINNED_CARGO_RE.match(s)]
        manifests.append({
            "ecosystem": "cargo", "file": rel, "total_dependencies": len(deps),
            "unpinned_count": len(unpinned), "has_lockfile": has_lock,
        })
        if unpinned and not has_lock:
            findings.append({
                "category": "unpinned_versions",
                "severity": "medium",
                "file": rel,
                "line": None,
                "package": None,
                "detail": f"{len(unpinned)} Cargo dependencies are unpinned and Cargo.lock is missing.",
            })


def _sanitize_snippet(text, limit=120):
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\U000e0000-\U000e007f]", "<INVIS>", cleaned)
    return cleaned[:limit]


def _scan_hidden_instructions(path, rel, text, findings):
    # 1. Invisible / bidi / Unicode tag characters
    invis = list(INVISIBLE_CHARS_RE.finditer(text))
    if invis:
        codes = sorted({f"U+{ord(m.group(0)):04X}" for m in invis})
        first_line = line_of(text, invis[0].start())
        findings.append({
            "category": "hidden_unicode",
            "severity": "high",
            "file": rel,
            "line": first_line,
            "package": None,
            "detail": f"Found {len(invis)} invisible/bidi/tag Unicode character(s) ({', '.join(codes[:8])}) which can hide code or AI agent instructions.",
            "codepoints": codes[:12],
        })

    # 2. Vendored/copied agent instruction files
    lower_name = path.name.lower()
    parts = [p.lower() for p in Path(rel).parts[:-1]]
    in_vendor = any(p in VENDOR_PARTS for p in parts)
    if lower_name in AGENT_CONFIG_NAMES and (in_vendor or len(parts) >= 2):
        findings.append({
            "category": "vendored_agent_instructions",
            "severity": "high",
            "file": rel,
            "line": 1,
            "package": None,
            "detail": f"Nested/vendored AI agent instruction file '{path.name}' found inside project subtree; inspect carefully for prompt injection.",
        })

    # 3. Prompt-injection directive phrases
    for kind, pattern in PROMPT_INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append({
                "category": "hidden_ai_instruction",
                "severity": "critical",
                "file": rel,
                "line": line_of(text, match.start()),
                "package": None,
                "detail": f"Suspicious AI-agent instruction pattern ({kind}) detected.",
                "excerpt": _sanitize_snippet(match.group(0), 120),
            })
            break


def _scan_network_calls(path, rel, text, endpoints):
    if path.suffix.lower() not in CODE_EXTENSIONS and path.suffix.lower() not in {".sh", ".bash"}:
        return
    if not NETWORK_SINK_RE.search(text):
        return
    for match in URL_RE.finditer(text):
        host, safe_url = redact_url(match.group(0))
        if not host or host in SAFE_DOC_HOSTS:
            continue
        entry = endpoints.setdefault(host, {"host": host, "sample_urls": [], "locations": []})
        if safe_url not in entry["sample_urls"] and len(entry["sample_urls"]) < 5:
            entry["sample_urls"].append(safe_url)
        loc = f"{rel}:{line_of(text, match.start())}"
        if loc not in entry["locations"] and len(entry["locations"]) < 15:
            entry["locations"].append(loc)


def scan(root):
    """Audit manifests, install scripts, typosquats, hidden AI instructions, and outbound network endpoints."""
    root = Path(root).resolve()
    findings = []
    manifests = []
    endpoints = {}
    vendored_dirs = set()

    for path in iter_files(root, include_generated=False, include_node_modules=False):
        rel = relpath(path, root)
        parts = Path(rel).parts
        for idx, part in enumerate(parts[:-1]):
            if part.lower() in VENDOR_PARTS:
                vendored_dirs.add("/".join(parts[: idx + 1]))

        name = path.name
        if name == "package.json":
            _scan_package_json(path, rel, False, findings, manifests)
        elif REQUIREMENTS_RE.match(name):
            _scan_requirements_txt(path, rel, findings, manifests)
        elif name == "pyproject.toml":
            _scan_pyproject(path, rel, findings, manifests)
        elif name == "setup.py":
            _scan_setup_py(path, rel, findings)
        elif name in ("go.mod", "Cargo.toml"):
            _scan_cargo_or_go(path, rel, findings, manifests)

        if name in LOCKFILES or is_binary_name(name):
            continue
        text = read_text(path)
        if text is None:
            continue
        _scan_hidden_instructions(path, rel, text, findings)
        _scan_network_calls(path, rel, text, endpoints)

    # Also inspect installed node_modules/*/package.json (and @scope/*/package.json) for install hooks
    node_modules_dir = root / "node_modules"
    if node_modules_dir.is_dir():
        for entry in sorted(node_modules_dir.iterdir()):
            if entry.is_symlink() or not entry.is_dir():
                continue
            candidates = []
            if entry.name.startswith("@"):
                candidates.extend(sorted(p / "package.json" for p in entry.iterdir() if p.is_dir()))
            else:
                candidates.append(entry / "package.json")
            for pkg_json in candidates:
                if pkg_json.is_file() and not pkg_json.is_symlink():
                    _scan_package_json(pkg_json, relpath(pkg_json, root), True, findings, manifests)

    findings.sort(key=severity_key)
    for idx, item in enumerate(findings, 1):
        item["id"] = f"PKG-{idx:03d}"

    return {
        "manifests": manifests,
        "vendored_or_template_dirs": sorted(vendored_dirs),
        "outbound_network_hosts": sorted(endpoints.values(), key=lambda e: e["host"]),
        "findings": findings,
        "summary": dict(Counter(item["severity"] for item in findings)),
    }
