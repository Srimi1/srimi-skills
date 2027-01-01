# Repo Onboard

Drop into any unfamiliar repository and get a verified architecture map: stack, run/test commands, entrypoints, routes, auth/data boundaries, env var names (never reading `.env` values), and a Mermaid module dependency graph.

## Install the Skill

Copy `skills/repo-onboard/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into:

- **Antigravity**: `.agents/skills/repo-onboard/` (workspace) or `~/.gemini/config/skills/repo-onboard/` (global)
- **Codex**: `~/.agents/skills/repo-onboard/`
- **Claude Code**: `~/.claude/skills/repo-onboard/`

## Run Directly

```sh
python3 scripts/repo_map.py --root /path/to/repo --format markdown
python3 scripts/repo_map.py --root /path/to/repo --max-depth 4 --format json
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
