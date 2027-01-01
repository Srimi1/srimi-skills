# Cost Guard

Find AI, cloud, database, and bandwidth bill-shock traps before launch — with directional monthly spend projections at 100, 1,000, and 10,000 users.

## What It Checks

- Unbounded LLM calls (`max_tokens` / `max_output_tokens`), missing timeouts, retry/loop fan-out, and heavy models without prompt caching
- N+1 database/HTTP calls inside loops
- Unbounded `SELECT *` / Firestore `getDocs(collection(...))` queries
- Oversized static assets (`> 500 KB`) driving egress bills
- Missing serverless scaling caps (`maxInstances`, concurrency, `maxDuration`)

## Install the Skill

Copy `skills/cost-guard/` (`SKILL.md`, `scripts/`, `references/`, `README.md`) into your host's skills directory:

- **Antigravity**: `.agents/skills/cost-guard/` (workspace) or `~/.gemini/config/skills/cost-guard/` (global)
- **Codex**: `~/.agents/skills/cost-guard/`
- **Claude Code**: `~/.claude/skills/cost-guard/`

## Run the Scanner Directly

Requires Python 3.10+ (standard library only):

```sh
python3 scripts/cost_scan.py --root /path/to/your-app --users 100,1000,10000 --format markdown
python3 scripts/cost_scan.py --root /path/to/your-app --format json
```

## Run Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -W error -m unittest discover -s tests -t . -v
```
