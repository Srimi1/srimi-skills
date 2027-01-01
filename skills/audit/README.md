# Audit

A reusable 4-step pre-launch security and launch-readiness skill for AI coding agents.

## What It Checks

1. **Step 1 — Secrets**: Scans frontend code, full Git history, logs, `.env*` files, and shipped build artifacts **without ever printing secret values**; moves approved secrets to server environment variables; lists every key to rotate; and shows where to set spending limits and budget alerts for each provider.
2. **Step 2 — Hacker Review**: Reviews the codebase like an attacker across open database tables, Row Level Security (RLS), broken access control, URL ID tampering (IDOR), exposed admin pages, missing rate limits, OTP & password-reset abuse, price & role tampering, file uploads, SQL injection, XSS, JWT handling, and error leaks — giving severity, exact location, non-breaking fix, and test proof after fixing.
3. **Step 3 — Packages & Hidden Instructions**: Audits third-party packages, templates, plugins, and copied repos for hidden AI agent prompt-injection / invisible Unicode, suspicious install scripts, unknown outbound network/data-sending code, abandoned or typosquatted packages, and unpinned versions.
4. **Step 4 — Polling & Version Chaos**: Finds non-stop polling loops, estimates requests per user per hour before and after switching to WebSockets/SSE/push/visibility-aware backoff polling, identifies duplicate `v2`/`v3`/`v4` files and dead copies, proves which version is live, and deletes dead copies only after approval.

Every run pauses for explicit user approval before modifying or deleting anything and finishes with a 4-part **Launch Checklist** (`Fixed`, `Approved Pending`, `Dashboard Steps Only You Can Do`, and `Remaining Risk` in plain words).

## Install the Skill

Copy the `skills/audit/` folder (`SKILL.md`, `scripts/`, `references/`, `README.md`) into your host's skills directory:

- **Antigravity**: `.agents/skills/audit/` (workspace) or `~/.gemini/config/skills/audit/` (global)
- **Codex**: `~/.agents/skills/audit/`
- **Claude Code**: `~/.claude/skills/audit/`

See [SKILL.md](SKILL.md) for the full agent workflow.

## Run the Redacting Scanner Directly

Requires Python 3.10+ (standard library only, no dependencies to install):

```sh
# Full read-only scan (JSON output, secrets redacted to <REDACTED>)
python3 scripts/audit_scan.py --root /path/to/your-app --step all --format json

# Human-readable Markdown summary
python3 scripts/audit_scan.py --root /path/to/your-app --step all --format markdown

# Individual steps: secrets | packages | runtime
python3 scripts/audit_scan.py --root /path/to/your-app --step secrets
```

### Zero-Leak Guarantee

`scripts/audit_scan.py` never outputs any matched secret value (not even partial prefixes or suffixes). Every match emits only metadata (provider, key name, exposure surface, file/line/commit, value length, and `<REDACTED>`) and passes final output through a second-layer scrubber before writing to stdout.

## Run Tests

```sh
python3 -m unittest discover -s tests -t . -v
```
