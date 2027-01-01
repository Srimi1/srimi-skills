# Privacy Check

PII & data-flow audit: traces where personal data is stored, logged, sent to third-party APIs/LLMs, or tracked — plus deletion cascades and retention gaps for GDPR and app-store Data Safety review.

## Install the Skill

Copy `skills/privacy-check/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into:

- **Antigravity**: `.agents/skills/privacy-check/` (workspace) or `~/.gemini/config/skills/privacy-check/` (global)
- **Codex**: `~/.agents/skills/privacy-check/`
- **Claude Code**: `~/.claude/skills/privacy-check/`

## Run Directly

```sh
python3 scripts/privacy_scan.py --root /path/to/app --format markdown
python3 scripts/privacy_scan.py --root /path/to/app --format json
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
