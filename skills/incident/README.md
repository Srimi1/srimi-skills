# Incident

Disciplined root-cause debugging and blameless postmortem skill: secret-safe log triage, suspect-commit correlation, minimal failing reproduction before fixing, and verified before/after proof.

## Install the Skill

Copy `skills/incident/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into:

- **Antigravity**: `.agents/skills/incident/` (workspace) or `~/.gemini/config/skills/incident/` (global)
- **Codex**: `~/.agents/skills/incident/`
- **Claude Code**: `~/.claude/skills/incident/`

## Run Directly

```sh
python3 scripts/incident_triage.py --root /path/to/repo --log /path/to/crash.log --format markdown
python3 scripts/incident_triage.py --root /path/to/repo --error "TypeError: ..." --query checkout --format json
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
