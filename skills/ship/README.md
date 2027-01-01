# Ship

Diff-scoped pre-merge PR and release gate: checks only what changed, flags blockers and missing tests, never reads `.env` values, and drafts your PR summary and changelog.

## Install the Skill

Copy `skills/ship/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into:

- **Antigravity**: `.agents/skills/ship/` (workspace) or `~/.gemini/config/skills/ship/` (global)
- **Codex**: `~/.agents/skills/ship/`
- **Claude Code**: `~/.claude/skills/ship/`

## Run Directly

```sh
python3 scripts/ship_check.py --root /path/to/repo --format markdown
python3 scripts/ship_check.py --root /path/to/repo --base origin/main --format json
python3 scripts/ship_check.py --root /path/to/repo --staged --format markdown
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
