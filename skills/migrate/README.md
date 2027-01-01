# Migrate

Safe upgrade and refactor runner: inventories runtimes, dependencies, and deprecated APIs; groups affected files into reversible blast-radius waves; and tracks burn-down after every verified checkpoint.

## Install the Skill

Copy `skills/migrate/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into:

- **Antigravity**: `.agents/skills/migrate/` (workspace) or `~/.gemini/config/skills/migrate/` (global)
- **Codex**: `~/.agents/skills/migrate/`
- **Claude Code**: `~/.claude/skills/migrate/`

## Run Directly

```sh
python3 scripts/migrate_inventory.py --root /path/to/app --format markdown
python3 scripts/migrate_inventory.py --root /path/to/app --package react-router-dom --pattern "legacyApi\\(" --format json
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
