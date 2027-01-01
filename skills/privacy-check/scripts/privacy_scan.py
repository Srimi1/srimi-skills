#!/usr/bin/env python3
"""Read-only PII storage, logging, third-party/LLM flow, tracker, and deletion-cascade scanner."""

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
    ".py", ".go", ".rs", ".java", ".kt", ".dart", ".rb", ".php", ".cs", ".sql", ".prisma",
}
TEST_FILE_RE = re.compile(
    r"(?:^|/)(?:__tests__|tests?|spec)/|(?:\.test|\.spec)\.[^.]+$|_test\.[^.]+$|(?:^|/)test_[^/]+\.py$",
    re.I,
)
REDACTED_PII = "<REDACTED_PII>"

RAW_PII_PATTERNS = [
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    re.compile(r"\b\+?\d{1,3}[-.\s]?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
]

STANDARD_PII_FIELDS = {
    "email", "email_address", "phone", "phone_number", "mobile", "address", "street",
    "street_address", "city", "zip_code", "postal_code", "dob", "date_of_birth", "birth_date",
    "full_name", "first_name", "last_name", "ip_address", "device_id",
}
SENSITIVE_PII_FIELDS = {
    "ssn", "social_security", "passport", "passport_number", "national_id", "tax_id",
    "drivers_license", "latitude", "longitude", "geolocation", "gps", "biometric",
    "medical", "health", "diagnosis", "credit_card", "card_number", "cvv", "iban", "bank_account",
}
ALL_PII_RE = re.compile(
    r"\b(" + "|".join(sorted(STANDARD_PII_FIELDS | SENSITIVE_PII_FIELDS, key=len, reverse=True)) + r")\b",
    re.I,
)

LOG_CALL_RE = re.compile(r"\b(?:console\.(?:log|info|warn|error|debug)|logger\.(?:info|warn|error|debug)|logging\.(?:info|warning|error|debug)|print)\s*\(")
RAW_OBJ_LOG_RE = re.compile(r"\b(?:req\.body|request\.body|user\.email|customer\.email|profile\.email|userData|currentUser)\b")

LLM_OR_3P_CALL_RE = re.compile(
    r"(?:chat\.completions\.create|responses\.create|messages\.create|generate_content"
    r"|generateContent|generateText|streamText|openai|anthropic|openrouter\.ai|fetch\s*\(|axios\.(?:post|put|patch)|requests\.post)"
)

TRACKER_PATTERNS = [
    ("PostHog", re.compile(r"\bposthog(?:-js|\.init)?\b", re.I)),
    ("Mixpanel", re.compile(r"\bmixpanel\b", re.I)),
    ("Segment", re.compile(r"@segment/analytics|analytics\.identify\s*\(", re.I)),
    ("Google Analytics", re.compile(r"\bgtag\s*\(|google-analytics\.com|googletagmanager\.com", re.I)),
    ("Meta Pixel", re.compile(r"\bfbq\s*\(|connect\.facebook\.net", re.I)),
    ("Hotjar", re.compile(r"\bhotjar\b", re.I)),
    ("FullStory", re.compile(r"\bfullstory\b", re.I)),
    ("Microsoft Clarity", re.compile(r"clarity\.ms", re.I)),
    ("Amplitude", re.compile(r"\bamplitude\b", re.I)),
    ("Sentry", re.compile(r"@sentry/|sentry\.init", re.I)),
    ("Intercom", re.compile(r"\bintercom\b", re.I)),
    ("Datadog", re.compile(r"@datadog/|DD_RUM", re.I)),
]
MASKING_CONSENT_RE = re.compile(
    r"\b(?:maskAllInputs|sendDefaultPii\s*:\s*false|beforeSend|cookieConsent|hasConsent|"
    r"consentGiven|opt_out_capturing_by_default|anonymize_ip|gdpr)\b",
    re.I,
)
ACCOUNT_DELETE_RE = re.compile(
    r"\b(?:deleteAccount|delete_account|deleteUser|delete_user|purgeUser|forgetMe|eraseUser)\b"
    r"|DELETE\s+['\"]?(?:/api)?/(?:account|me|users?/:id)",
    re.I,
)
RETENTION_RE = re.compile(
    r"\b(?:retention|purge_old|cleanup_expired|expires_at|ttl_days|cron|pg_cron|delete\s+from\s+\w+\s+where\s+created_at)\b",
    re.I,
)
CREATE_TABLE_RE = re.compile(
    r"(?is)CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w+)[\"`\]]?\s*\((.*?)\);"
)
SQL_FK_USER_RE = re.compile(
    r"(?i)REFERENCES\s+(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(users?|accounts?|profiles?)[\"`\]]?\s*\("
)
PRISMA_MODEL_RE = re.compile(r"(?ms)^model\s+(\w+)\s*\{(.*?)^\}")
PRISMA_REL_USER_RE = re.compile(r"@relation\b")
SCHEMA_FILE_RE = re.compile(r"(?:\.sql|\.prisma|models\.py|schema\.(?:ts|js))$", re.I)

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def scrub_pii(text):
    out = text
    for pat in RAW_PII_PATTERNS:
        out = pat.sub(REDACTED_PII, out)
    return out


def _is_secret_env_file(name):
    lower = name.lower()
    if lower in (".env.example", ".env.sample", ".env.template"):
        return False
    return lower == ".env" or lower.startswith(".env.") or lower.endswith(".env")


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


def scan(root):
    root = Path(root).resolve()
    findings = []
    storage_inventory = []
    logging_flows = []
    third_party_flows = []
    trackers_found = {}
    has_consent_or_masking = False
    has_account_deletion = False
    has_retention = False
    files_scanned = 0

    for current, dirs, files in os.walk(root):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = here / name
            if path.is_symlink() or not path.is_file() or _is_secret_env_file(name):
                continue
            ext = path.suffix.lower()
            if ext not in CODE_EXTS and name != "package.json":
                continue
            text = _read_text(path)
            if text is None:
                continue
            rel = path.relative_to(root).as_posix()
            is_test = bool(TEST_FILE_RE.search(rel))
            files_scanned += 1

            if MASKING_CONSENT_RE.search(text):
                has_consent_or_masking = True
            if ACCOUNT_DELETE_RE.search(text) and not is_test:
                has_account_deletion = True
            if RETENTION_RE.search(text) and not is_test:
                has_retention = True

            # 1. Schema / PII storage inventory + delete cascade checks
            if SCHEMA_FILE_RE.search(rel):
                for tm in CREATE_TABLE_RE.finditer(text):
                    table, body = tm.group(1), tm.group(2)
                    std_fields = set()
                    sens_fields = set()
                    for raw_ln in body.splitlines():
                        col_m = re.match(r"^\s*[\"`\[]?([A-Za-z_][A-Za-z0-9_]*)[\"`\]]?\s+", raw_ln)
                        if col_m:
                            col = col_m.group(1).lower()
                            if col in SENSITIVE_PII_FIELDS:
                                sens_fields.add(col)
                            elif col in STANDARD_PII_FIELDS:
                                std_fields.add(col)
                        if SQL_FK_USER_RE.search(raw_ln) and not re.search(r"ON\s+DELETE\s+(?:CASCADE|SET\s+NULL)", raw_ln, re.I):
                            findings.append({
                                "category": "missing_delete_cascade",
                                "severity": "high",
                                "file": rel,
                                "line": text.count("\n", 0, tm.start()) + 1,
                                "detail": f"Table '{table}' references user/account table without ON DELETE CASCADE or SET NULL.",
                            })
                    if std_fields or sens_fields:
                        storage_inventory.append({
                            "file": rel,
                            "entity": table,
                            "standard_pii": sorted(std_fields),
                            "sensitive_pii": sorted(sens_fields),
                        })

                if ext == ".prisma":
                    for pm in PRISMA_MODEL_RE.finditer(text):
                        model_name, body = pm.group(1), pm.group(2)
                        std_fields = set()
                        sens_fields = set()
                        for raw_ln in body.splitlines():
                            fld_m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s+", raw_ln)
                            if fld_m:
                                fld = fld_m.group(1).lower()
                                if fld in SENSITIVE_PII_FIELDS:
                                    sens_fields.add(fld)
                                elif fld in STANDARD_PII_FIELDS:
                                    std_fields.add(fld)
                            if PRISMA_REL_USER_RE.search(raw_ln) and re.search(r"\b(?:User|Account)\b", raw_ln) and "onDelete:" not in raw_ln:
                                findings.append({
                                    "category": "missing_delete_cascade",
                                    "severity": "high",
                                    "file": rel,
                                    "line": text.count("\n", 0, pm.start()) + 1,
                                    "detail": f"Prisma model '{model_name}' relates to User/Account without explicit onDelete behavior.",
                                })
                        if std_fields or sens_fields:
                            storage_inventory.append({
                                "file": rel,
                                "entity": model_name,
                                "standard_pii": sorted(std_fields),
                                "sensitive_pii": sorted(sens_fields),
                            })

            # Trackers across code & package.json
            for tname, tpat in TRACKER_PATTERNS:
                if tpat.search(text):
                    entry = trackers_found.setdefault(tname, {"name": tname, "files": []})
                    if rel not in entry["files"] and len(entry["files"]) < 10:
                        entry["files"].append(rel)

            if is_test or name == "package.json":
                continue

            lines = text.splitlines()
            for idx, line in enumerate(lines):
                lineno = idx + 1
                # 2. PII in logs
                if LOG_CALL_RE.search(line):
                    pii_hits = sorted({m.group(1).lower() for m in ALL_PII_RE.finditer(line)})
                    if pii_hits or RAW_OBJ_LOG_RE.search(line):
                        sev = "critical" if any(h in SENSITIVE_PII_FIELDS for h in pii_hits) else "high"
                        detail_fields = ", ".join(pii_hits) if pii_hits else "raw request/user object"
                        logging_flows.append({"file": rel, "line": lineno, "fields": pii_hits or ["raw_object"]})
                        findings.append({
                            "category": "pii_in_logs",
                            "severity": sev,
                            "file": rel,
                            "line": lineno,
                            "detail": f"Log statement references PII ({detail_fields}); redact before logging.",
                        })

                # 3. PII sent to third-party APIs / LLMs
                if LLM_OR_3P_CALL_RE.search(line):
                    window = "\n".join(lines[idx : min(len(lines), idx + 12)])
                    pii_hits = sorted({m.group(1).lower() for m in ALL_PII_RE.finditer(window)})
                    if pii_hits:
                        is_llm = bool(re.search(r"openai|anthropic|gemini|openrouter|chat\.completions|messages\.create|generateText|generateContent", window, re.I))
                        sev = "critical" if any(h in SENSITIVE_PII_FIELDS for h in pii_hits) else "high"
                        kind = "LLM" if is_llm else "external HTTP/API"
                        third_party_flows.append({"file": rel, "line": lineno, "target": kind, "fields": pii_hits})
                        findings.append({
                            "category": "pii_to_third_party_or_llm",
                            "severity": sev,
                            "file": rel,
                            "line": lineno,
                            "detail": f"Payload near {kind} call references PII field(s): {', '.join(pii_hits)}. Verify minimization, consent, and DPA.",
                        })

    # 4. Tracker masking / consent warning
    if trackers_found and not has_consent_or_masking:
        for tname, info in sorted(trackers_found.items()):
            findings.append({
                "category": "unmasked_tracker",
                "severity": "medium",
                "file": info["files"][0],
                "line": None,
                "detail": f"Tracker '{tname}' detected with no consent gating or PII-masking config (e.g., maskAllInputs, sendDefaultPii: false, beforeSend) found.",
            })

    # 5. Account deletion & retention gaps when PII tables exist
    if storage_inventory and not has_account_deletion:
        findings.append({
            "category": "missing_account_deletion_flow",
            "severity": "high",
            "file": storage_inventory[0]["file"],
            "line": None,
            "detail": "PII storage tables detected, but no account-deletion handler (deleteAccount / DELETE /account or /me) was found.",
        })
    if storage_inventory and not has_retention:
        findings.append({
            "category": "missing_retention_policy",
            "severity": "medium",
            "file": storage_inventory[0]["file"],
            "line": None,
            "detail": "PII storage tables detected with no automated retention/purge job or TTL marker found.",
        })

    findings.sort(key=lambda f: (SEVERITY_RANK.get(f["severity"], 9), f["file"], f.get("line") or 0))
    for idx, item in enumerate(findings, 1):
        item["id"] = f"PRIV-{idx:03d}"

    return {
        "root": str(root),
        "redaction": "Literal emails, phone numbers, SSNs, and card numbers are never emitted (<REDACTED_PII>).",
        "files_scanned": files_scanned,
        "data_flow_map": {
            "storage": storage_inventory,
            "logging": logging_flows[:30],
            "third_party_and_llm": third_party_flows[:30],
            "trackers": sorted(trackers_found.values(), key=lambda t: t["name"]),
            "deletion_coverage": {
                "has_account_deletion_handler": has_account_deletion,
                "has_retention_mechanism": has_retention,
                "has_consent_or_masking_config": has_consent_or_masking,
            },
        },
        "findings": findings,
        "summary": {
            "by_severity": dict(Counter(f["severity"] for f in findings)),
            "by_category": dict(Counter(f["category"] for f in findings)),
        },
    }


def render_markdown(report):
    lines = ["# Privacy & PII Data-Flow Audit (Redacted)", ""]
    lines.append(f"- **Target**: `{report['root']}`")
    lines.append(f"- **Files scanned**: {report['files_scanned']}")
    lines.append(f"- **Findings**: {len(report['findings'])}")
    lines.append("")
    lines.append("## Data-Flow Summary")
    dfm = report["data_flow_map"]
    lines.append(f"- **PII storage entities**: {len(dfm['storage'])}")
    lines.append(f"- **PII log sites**: {len(dfm['logging'])}")
    lines.append(f"- **3P / LLM PII flows**: {len(dfm['third_party_and_llm'])}")
    lines.append(f"- **Trackers**: {', '.join(t['name'] for t in dfm['trackers']) or 'None'}")
    dc = dfm["deletion_coverage"]
    lines.append(
        f"- **Controls**: deletion handler={dc['has_account_deletion_handler']}, "
        f"retention={dc['has_retention_mechanism']}, consent/masking={dc['has_consent_or_masking_config']}"
    )
    lines.append("")
    if report["findings"]:
        lines.append("| ID | Severity | Category | Location | Issue |")
        lines.append("| --- | --- | --- | --- | --- |")
        for f in report["findings"]:
            loc = f["file"] + (f":{f['line']}" if f.get("line") else "")
            lines.append(f"| {f['id']} | {f['severity']} | {f['category']} | `{loc}` | {f['detail']} |")
    else:
        lines.append("No static privacy/PII gaps flagged.")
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
    rendered = render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2)
    print(scrub_pii(rendered))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
