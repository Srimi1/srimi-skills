# Perf

Speed, JS bundle bloat, request waterfall, database query/index, blocking I/O, and memory-leak audit with impact ranking and before/after measurements.

## Install the Skill

Copy `skills/perf/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into:

- **Antigravity**: `.agents/skills/perf/` (workspace) or `~/.gemini/config/skills/perf/` (global)
- **Codex**: `~/.agents/skills/perf/`
- **Claude Code**: `~/.claude/skills/perf/`

## Run Directly

```sh
python3 scripts/perf_scan.py --root /path/to/app --format markdown
python3 scripts/perf_scan.py --root /path/to/app --format json
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
