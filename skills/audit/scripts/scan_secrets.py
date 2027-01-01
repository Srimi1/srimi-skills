"""Step 1 scanner: find exposed secrets without ever emitting their values.

Findings carry location metadata only (file, line, commit, key name, provider,
value length, and a salted per-run fingerprint). Matched values stay inside this
module, except for the ``guard_values`` set that the CLI uses to scrub its own
output as a second line of defence. That set is never printed.
"""

import base64
import hashlib
import hmac
import json
import math
import re
import secrets as _random
import subprocess
import time
from collections import Counter
from pathlib import Path

from audit_common import (
    LOCKFILES, is_binary_name, is_git_repo, is_ignored, iter_files, read_text, relpath,
    severity_key, tracked_files,
)

REDACTED = "<REDACTED>"

PROVIDER_PATTERNS = [
    ("Anthropic", "anthropic_api_key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenRouter", "openrouter_api_key", re.compile(r"\bsk-or-v1-[A-Za-z0-9]{32,}")),
    ("Stripe", "stripe_secret_key", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("OpenAI", "openai_api_key", re.compile(r"\bsk-(?!ant-|or-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{20,}")),
    ("Google", "google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}")),
    ("AWS", "aws_access_key_id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub", "github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("npm", "npm_token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("Slack", "slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("SendGrid", "sendgrid_api_key", re.compile(r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}")),
    ("Supabase", "supabase_secret_key", re.compile(r"\bsb_secret_[A-Za-z0-9_\-]{16,}")),
    ("Resend", "resend_api_key", re.compile(r"\bre_[A-Za-z0-9_]{20,}")),
    ("Twilio", "twilio_api_key", re.compile(r"\bSK[0-9a-f]{32}\b")),
    ("Private key", "private_key_block", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    ("Database", "database_url_with_password", re.compile(
        r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|rediss?|amqps?)://[^\s:/@'\"]+:([^\s@/'\"]+)@"
    )),
    ("JWT", "jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
]
NEEDS_ENTROPY = {"resend_api_key", "twilio_api_key"}

SENSITIVE_RE = re.compile(
    r"api[_\-]?key|apikey|secret|token|passw(?:or)?d|passwd|pwd|private[_\-]?key|access[_\-]?key"
    r"|client[_\-]?secret|auth[_\-]?key|credential|service[_\-]?role"
    r"|(?:encryption|signing|session|master|jwt|hmac|webhook)[_\-]?(?:key|secret)|salt",
    re.I,
)
CODE_ASSIGN_RE = re.compile(r"""\b([A-Za-z_][A-Za-z0-9_.\-]*)['"]?\s*(?::=|=>|:|=)\s*(['"`])([^'"`\s]{8,})\2""")
ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.\-]*)\s*=\s*(.*?)\s*$")
KEY_BEFORE_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.\-]*)['\"]?\s*(?:=>|:=|=|:)\s*['\"`]?\s*$")
PUBLIC_ENV_RE = re.compile(r"\b(NEXT_PUBLIC_|VITE_|REACT_APP_|EXPO_PUBLIC_|NUXT_PUBLIC_|GATSBY_|VUE_APP_|PUBLIC_)([A-Z0-9_]+)\b")
PUBLIC_SENSITIVE_RE = re.compile(r"SECRET|PRIVATE|PASSWORD|SERVICE_ROLE|API_KEY|TOKEN|ACCESS_KEY|CREDENTIAL")
PUBLIC_BY_DESIGN_RE = re.compile(
    r"ANON|PUBLISHABLE|PUBLIC_KEY|SITE_KEY|FIREBASE|MEASUREMENT|MAPS|RECAPTCHA|POSTHOG|SENTRY|ALGOLIA_SEARCH|MAPBOX"
)
PLACEHOLDER_RE = re.compile(
    r"your[_\-]?|example|sample|placeholder|change[_\-]?me|dummy|redacted|xxxx|\*\*\*|<[^>]*>|\$\{|\{\{|%\("
    r"|replace[_\-]?(?:me|with)|insert[_\-]?|todo|fake|mock|lorem|^test$|^demo$|here$",
    re.I,
)
WEAK_PLACEHOLDERS = {"password", "secret", "pass", "changeme", "postgres", "root", "admin", "user", "token"}
TEMPLATE_ENV_RE = re.compile(r"example|sample|template|dist|defaults?$", re.I)
SENSITIVE_FILE_RE = re.compile(
    r"(?i)(?:\.pem|\.key|\.p12|\.pfx|\.keystore|\.jks|^id_rsa|^id_ed25519|^id_ecdsa|firebase-adminsdk.*\.json"
    r"|service[-_]?account.*\.json|^credentials\.json|^\.htpasswd)$"
)
LOG_NAME_RE = re.compile(r"\.log(?:\.\d+)?$|\.log\.txt$", re.I)

SHIPPED_PARTS = {
    "dist", "build", "out", ".next", ".nuxt", ".output", ".svelte-kit", ".vercel", ".netlify",
    "storybook-static", "web-build", "public", "static", "www",
}
FRONTEND_EXT = {".jsx", ".tsx", ".vue", ".svelte", ".astro", ".html", ".htm", ".dart"}
FRONTEND_PARTS = {"client", "frontend", "web", "components", "hooks", "ui", "views", "screens", "widgets", "app-client"}
SERVER_PARTS = {"api", "server", "backend", "functions", "supabase", "lambda", "workers", "worker", "cmd", "internal"}

PROVIDER_FROM_NAME = [
    ("OPENROUTER", "OpenRouter"), ("OPENAI", "OpenAI"), ("ANTHROPIC", "Anthropic"), ("CLAUDE", "Anthropic"),
    ("GEMINI", "Google"), ("GOOGLE", "Google"), ("FIREBASE", "Google"), ("GCP", "Google"), ("MAPS", "Google"),
    ("STRIPE", "Stripe"), ("SUPABASE", "Supabase"), ("AWS", "AWS"), ("GITHUB", "GitHub"), ("TWILIO", "Twilio"),
    ("SENDGRID", "SendGrid"), ("RESEND", "Resend"), ("CLOUDFLARE", "Cloudflare"), ("VERCEL", "Vercel"),
    ("SLACK", "Slack"), ("NEON", "Database"), ("DATABASE", "Database"), ("POSTGRES", "Database"),
    ("MONGO", "Database"), ("MYSQL", "Database"), ("REDIS", "Database"), ("DB_", "Database"), ("JWT", "JWT"),
    ("SESSION", "App signing secret"), ("CLERK", "Clerk"), ("AUTH0", "Auth0"), ("REPLICATE", "Replicate"),
    ("ELEVENLABS", "ElevenLabs"), ("GROQ", "Groq"), ("MAILGUN", "Mailgun"), ("POSTMARK", "Postmark"),
]

SURFACE_LABELS = {
    "git_history": "Git history",
    "shipped_bundle": "shipped/build file",
    "frontend_code": "frontend code",
    "log_file": "log file",
    "env_file": ".env file",
    "server_code": "server code",
}


def entropy(value):
    if not value:
        return 0.0
    counts = Counter(value)
    total = len(value)
    return -sum((n / total) * math.log2(n / total) for n in counts.values())


def is_placeholder(value):
    if value.lower() in WEAK_PLACEHOLDERS:
        return True
    if PLACEHOLDER_RE.search(value):
        return True
    if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", value):
        return True
    return set(value) <= set("x*.-_0X")


def looks_benign(value):
    if value.startswith(("http://", "https://", "/", "./", "../", "#")) or "://" in value:
        return True
    if re.fullmatch(r"[a-z]+(?:[-_.][a-z0-9]+)*", value):
        return True
    if re.fullmatch(r"[A-Za-z]+", value) and len(value) < 24:
        return True
    return bool(re.fullmatch(r"[\d.:\-]+", value))


def provider_from_name(name, default="Generic"):
    upper = (name or "").upper()
    for token, provider in PROVIDER_FROM_NAME:
        if token in upper:
            return provider
    return default


def key_name_before(text, start):
    match = KEY_BEFORE_RE.search(text[max(0, start - 160):start])
    return match.group(1)[-80:] if match else None


def jwt_role(token):
    """Return the ``role`` claim (for Supabase anon vs service_role keys) without exposing the token."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    except (IndexError, ValueError, UnicodeDecodeError):
        return None
    role = data.get("role") if isinstance(data, dict) else None
    if isinstance(role, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,32}", role):
        return role
    return None


def is_env_name(name):
    lower = name.lower()
    return lower == ".env" or lower.startswith(".env.") or lower.endswith(".env") or lower == ".dev.vars"


def classify(rel, text=""):
    parts = rel.lower().split("/")
    name = parts[-1]
    if is_env_name(name):
        return "env_file"
    if LOG_NAME_RE.search(name) or "logs" in parts[:-1]:
        return "log_file"
    if name.endswith(".map") or any(part in SHIPPED_PARTS for part in parts[:-1]):
        return "shipped_bundle"
    if any(part in SERVER_PARTS for part in parts[:-1]):
        return "server_code"
    suffix = Path(name).suffix
    if suffix in FRONTEND_EXT or any(part in FRONTEND_PARTS for part in parts[:-1]):
        return "frontend_code"
    if "use client" in text[:300]:
        return "frontend_code"
    return "server_code"


def assess(surface, tracked, ignored, provider, role, template):
    """Return (severity, rotation, note) for one exposure."""
    if role in ("anon", "authenticated"):
        return "info", "not_needed", "JWT role is public by design (e.g. Supabase anon key); keep RLS strict."
    if role == "service_role":
        base = ("critical", "required", "Service-role key bypasses Row Level Security; it must never leave the server.")
        return base if surface != "env_file" or tracked else ("medium", "recommended", base[2])
    public_google = provider == "Google" and surface in ("frontend_code", "shipped_bundle")
    if surface == "git_history":
        return "critical", "required", "Removed files stay readable in Git history; rotate even if the file is gone."
    if surface in ("frontend_code", "shipped_bundle"):
        if public_google:
            return "medium", "recommended", "Browser Google/Firebase keys can be public only with API + referrer restrictions."
        return "critical", "required", "Anything in frontend code or shipped files is readable by every visitor."
    if surface == "log_file":
        return "high", "required", "Logs are copied to many places; treat logged credentials as leaked."
    if surface == "env_file":
        if tracked:
            return "critical", "required", "This env file is committed to Git."
        if template:
            return "high", "recommended", "Template env files should hold placeholders only."
        if ignored is False:
            return "medium", "not_needed", "Env file is not ignored by Git yet; add it to .gitignore before the next commit."
        return "info", "not_needed", "Stored correctly in an ignored env file; set the same value in the server host's environment."
    if tracked:
        return "high", "required", "Hardcoded in server code that is committed to Git; move it to an environment variable."
    return "medium", "recommended", "Hardcoded in server code; move it to an environment variable."


class _Collector:
    def __init__(self, salt):
        self.salt = salt
        self.findings = {}
        self.history = {}
        self.guard_values = set()

    def fingerprint(self, value):
        return hmac.new(self.salt, value.encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:10]

    def add(self, provider, kind, value, key_name, ctx, role=None, guard=True):
        if guard:
            self.guard_values.add(value)
            fp = self.fingerprint(value)
            length = len(value)
        else:
            fp = self.fingerprint(f"{kind}:{ctx['file']}:{ctx.get('line')}")
            length = None
        if provider == "Generic":
            provider = provider_from_name(key_name)
        record = {
            "provider": provider,
            "kind": kind,
            "key_name": key_name,
            "surface": ctx["surface"],
            "file": ctx["file"],
            "line": ctx.get("line"),
            "commit": ctx.get("commit"),
            "value": REDACTED,
            "value_length": length,
            "fingerprint": fp,
            "tracked_in_git": ctx.get("tracked"),
            "gitignored": ctx.get("ignored"),
        }
        if role:
            record["jwt_role"] = role
        severity, rotation, note = assess(
            ctx["surface"], ctx.get("tracked"), ctx.get("ignored"), provider, role, ctx.get("template", False)
        )
        record.update(severity=severity, rotation=rotation, note=note)
        if ctx["surface"] == "git_history":
            key = (fp, ctx["file"])
            existing = self.history.get(key)
            if existing:
                existing["commits_containing"] += 1
                existing["introduced_in"] = ctx.get("commit")
            else:
                record["commits_containing"] = 1
                record["introduced_in"] = ctx.get("commit")
                self.history[key] = record
        else:
            self.findings.setdefault((ctx["file"], ctx.get("line"), fp), record)

    def scan_line(self, text, ctx):
        if not text or len(text) < 8:
            return
        spans = []
        for provider, kind, pattern in PROVIDER_PATTERNS:
            for match in pattern.finditer(text):
                if kind == "database_url_with_password":
                    value, span = match.group(1), match.span(1)
                else:
                    value, span = match.group(0), match.span()
                if kind in NEEDS_ENTROPY and entropy(value) < 3.5:
                    continue
                if kind != "private_key_block" and is_placeholder(value):
                    continue
                if any(span[0] < other[1] and other[0] < span[1] for other in spans):
                    continue
                spans.append(span)
                role = jwt_role(value) if kind == "jwt" else None
                self.add(provider, kind, value, key_name_before(text, match.start()), ctx, role=role,
                         guard=kind != "private_key_block")
        if ctx.get("is_env"):
            match = ENV_LINE_RE.match(text)
            if match and not spans and SENSITIVE_RE.search(match.group(1)):
                value = _clean_env_value(match.group(2))
                if value and len(value) >= 6 and not is_placeholder(value) and not value.startswith(("http://", "https://")):
                    self.add("Generic", "named_secret", value, match.group(1), ctx)
            return
        for match in CODE_ASSIGN_RE.finditer(text):
            name, value, span = match.group(1), match.group(3), match.span(3)
            if not SENSITIVE_RE.search(name):
                continue
            if any(span[0] < other[1] and other[0] < span[1] for other in spans):
                continue
            if is_placeholder(value) or looks_benign(value) or entropy(value) < 3.0:
                continue
            spans.append(span)
            self.add("Generic", "named_secret", value, name, ctx)


def _clean_env_value(raw):
    value = raw.strip()
    if value[:1] in ("'", '"'):
        quote = value[0]
        end = value.find(quote, 1)
        return value[1:end] if end > 0 else value[1:]
    return value.split(" #", 1)[0].strip()


def _scan_history(root, collector, max_bytes, timeout):
    marker = "@@AUDIT-COMMIT@@"
    cmd = ["git", "-C", str(root), "log", "--all", "-p", "--no-color", "--no-ext-diff", "--unified=0",
           f"--format={marker}%H"]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace")
    except OSError:
        return {"scanned": False, "reason": "git is not available"}
    deadline = time.monotonic() + timeout
    consumed = 0
    commits = 0
    truncated = False
    commit = None
    path = None
    try:
        for raw in proc.stdout:
            consumed += len(raw)
            if consumed > max_bytes or time.monotonic() > deadline:
                truncated = True
                break
            if raw.startswith(marker):
                commit = raw[len(marker):].strip()[:12]
                commits += 1
                path = None
            elif raw.startswith("+++ "):
                target = raw[4:].rstrip("\n").strip('"')
                path = target[2:] if target.startswith("b/") else None
            elif raw.startswith("+") and path and "node_modules/" not in path:
                name = path.rsplit("/", 1)[-1]
                if name in LOCKFILES:
                    continue
                collector.scan_line(raw[1:].rstrip("\n"), {
                    "surface": "git_history", "file": path, "line": None, "commit": commit,
                    "is_env": is_env_name(name), "tracked": True,
                })
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
    return {"scanned": True, "commits_scanned": commits, "truncated": truncated}


def scan(root, git_history=True, max_history_mb=200, history_timeout=180):
    """Scan the working tree (and optionally all Git history). Returns ``(report, guard_values)``."""
    root = Path(root).resolve()
    collector = _Collector(_random.token_bytes(16))
    git = is_git_repo(root)
    tracked = tracked_files(root) if git else None
    public_names = {}
    sensitive_files = []
    files_scanned = 0
    skipped = 0

    for path in iter_files(root, include_generated=True):
        name = path.name
        rel = relpath(path, root)
        is_tracked = (rel in tracked) if tracked is not None else None
        if SENSITIVE_FILE_RE.search(name):
            surface = classify(rel)
            sensitive_files.append({"file": rel, "surface": surface, "tracked_in_git": is_tracked})
        if name in LOCKFILES or is_binary_name(name):
            continue
        text = read_text(path)
        if text is None:
            skipped += 1
            continue
        files_scanned += 1
        surface = classify(rel, text)
        is_env = surface == "env_file"
        ignored = is_ignored(root, rel) if (git and is_env and not is_tracked) else None
        base_ctx = {
            "surface": surface, "file": rel, "is_env": is_env, "tracked": is_tracked, "ignored": ignored,
            "template": bool(is_env and TEMPLATE_ENV_RE.search(name.lower().replace(".env", ""))),
        }
        for lineno, line in enumerate(text.splitlines(), 1):
            ctx = dict(base_ctx, line=lineno)
            collector.scan_line(line, ctx)
            if surface in ("env_file", "frontend_code", "server_code", "shipped_bundle"):
                for match in PUBLIC_ENV_RE.finditer(line):
                    rest = match.group(2)
                    if PUBLIC_SENSITIVE_RE.search(rest) and not PUBLIC_BY_DESIGN_RE.search(rest):
                        full = match.group(0)
                        public_names.setdefault(full, []).append(f"{rel}:{lineno}")

    history_info = {"scanned": False, "reason": "disabled" if not git_history else "not a Git repository"}
    if git_history and git:
        history_info = _scan_history(root, collector, max_history_mb * 1024 * 1024, history_timeout)

    findings = list(collector.findings.values())
    working_fps = {item["fingerprint"] for item in findings}
    for record in collector.history.values():
        record["still_in_working_tree"] = record["fingerprint"] in working_fps
        findings.append(record)

    for item in sensitive_files:
        severity = "critical" if item["tracked_in_git"] or item["surface"] == "shipped_bundle" else "medium"
        findings.append({
            "provider": provider_from_name(item["file"], "Key file"), "kind": "sensitive_file", "key_name": None,
            "surface": item["surface"], "file": item["file"], "line": None, "commit": None, "value": REDACTED,
            "value_length": None, "fingerprint": collector.fingerprint("file:" + item["file"]),
            "tracked_in_git": item["tracked_in_git"], "gitignored": None, "severity": severity,
            "rotation": "required" if severity == "critical" else "recommended",
            "note": "Key/credential file present in the project; keep it out of Git and shipped files.",
        })

    for name, locations in sorted(public_names.items()):
        findings.append({
            "provider": provider_from_name(name), "kind": "public_env_name", "key_name": name,
            "surface": "frontend_code", "file": locations[0].rsplit(":", 1)[0],
            "line": int(locations[0].rsplit(":", 1)[1]), "commit": None, "value": REDACTED, "value_length": None,
            "fingerprint": collector.fingerprint("env:" + name), "tracked_in_git": None, "gitignored": None,
            "severity": "high", "rotation": "recommended", "locations": locations[:20],
            "note": "Public-prefixed env vars are inlined into the client bundle at build time; rename and read it on the server.",
        })

    findings.sort(key=severity_key)
    for index, item in enumerate(findings, 1):
        item["id"] = f"SEC-{index:03d}"

    rotation = {}
    for item in findings:
        if item["rotation"] not in ("required", "recommended"):
            continue
        entry = rotation.setdefault(item["fingerprint"], {
            "fingerprint": item["fingerprint"], "provider": item["provider"], "key_names": [],
            "exposed_in": [], "finding_ids": [], "rotation": item["rotation"],
        })
        if item["key_name"] and item["key_name"] not in entry["key_names"]:
            entry["key_names"].append(item["key_name"])
        label = SURFACE_LABELS.get(item["surface"], item["surface"])
        if label not in entry["exposed_in"]:
            entry["exposed_in"].append(label)
        entry["finding_ids"].append(item["id"])
        if item["rotation"] == "required":
            entry["rotation"] = "required"

    report = {
        "redaction": "Secret values are never included. Every match is shown as <REDACTED> with its length only.",
        "git_repository": git,
        "git_history": history_info,
        "files_scanned": files_scanned,
        "files_skipped_binary_or_large": skipped,
        "findings": findings,
        "rotation_list": sorted(rotation.values(), key=lambda e: (e["rotation"] != "required", e["provider"])),
        "providers_detected": sorted({item["provider"] for item in findings}),
        "summary": dict(Counter(item["severity"] for item in findings)),
    }
    return report, collector.guard_values
