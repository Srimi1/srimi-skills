---
name: repo-onboard
description: Map an unfamiliar repository's architecture read-only. Inventories languages, frameworks, run/test commands, entrypoints, API routes, auth and database boundaries, env var names (never reading .env values), and internal module dependencies — producing a concise architecture brief with Mermaid diagrams. Use when the user asks to onboard to a repo, explain a codebase, map architecture or request flow, or find where to start reading.
---
# Repo Onboard

Quickly turn an unfamiliar codebase into a crisp, evidence-backed architecture map without modifying files or reading `.env` secrets.

## Non-Negotiable Rules

1. **Strictly read-only.** Do not edit project files or install packages. Save `repo-architecture-brief.md` (or an optional HTML explorer) only if the user asks.
2. **Never read `.env` values.** Inventory environment variable *names* from code and `.env.example`/`.env.sample`/`.env.template` only.
3. **Verify before stating.** Follow the actual entrypoint and route handlers from `repo_map.py` instead of guessing from folder names.

## Steps

1. Run the zero-dependency architecture mapper:
   ```sh
   python3 <skill_dir>/scripts/repo_map.py --root <app_dir> --format json
   ```
2. Open the key entrypoints, router/auth middleware, and database schema files identified by the output to confirm the real runtime request/data flow.
3. Follow [references/architecture-brief-template.md](references/architecture-brief-template.md) to deliver a 7-section onboarding brief with a valid Mermaid diagram and exact `file:line` links for every claim.