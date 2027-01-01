# Architecture Brief Template

Structure the final onboarding brief in these 7 scannable sections:

1. **System Overview** — What the app does, primary languages/frameworks, monorepo workspaces, and infra targets.
2. **How to Run & Test** — Exact install, dev, build, lint, and test commands from manifests/Makefile/CI.
3. **Architecture & Request Flow** — Entrypoints + verified `mermaid` flowchart showing how a request travels from client/router through middleware to services and storage.
4. **Key Routes & Jobs** — API endpoints, UI routes, cron/worker entrypoints.
5. **Auth & Data Boundaries** — Where auth is checked, database schema/migration files, and security-rules locations.
6. **Environment Variables (Names Only)** — Required keys from `.env.example` and code references, with zero secret values.
7. **Gotchas & Where to Start Reading** — The 5 most important files to open first and any surprising conventions.

## Mermaid Safety Rules
- Quote node labels containing parentheses, slashes, brackets, or punctuation: `node["Label (/api/users)"]`.
- Avoid HTML tags inside Mermaid labels.
- Stick to `flowchart LR` / `flowchart TD`, `sequenceDiagram`, or `erDiagram`.
