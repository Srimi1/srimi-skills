# Srimi Skills

A collection of reusable AI agent skills.

## Available Skills

| Skill | Description |
| --- | --- |
| [`audit`](skills/audit/) | Run a 4-step pre-launch security and launch-readiness audit: redacted secret scanning, attacker-mindset hacker review, third-party package & supply-chain audit, and polling/dead-file cleanup. |
| [`cinematic-web`](skills/cinematic-web/) | Upgrade an existing homepage or landing page solo with continuous 5-act camera-move scroll transitions while preserving routes, forms, auth, analytics, accessibility, and mobile speed. |
| [`cost-guard`](skills/cost-guard/) | Audit cloud, database, bandwidth, and AI/LLM bill-shock traps before launch with monthly spend projections at 100, 1,000, and 10,000 users behind an approval gate. |
| [`incident`](skills/incident/) | Disciplined root-cause debugging and blameless postmortems — redacts secrets from logs, correlates frames with Git commits, requires a minimal failing reproduction, and proves fixes before/after. |
| [`lawyer-policymaker`](skills/lawyer-policymaker/) | Universal policy-making skill with a multi-judge boardroom, mandatory Customer Veto Seat, NotebookLM source-grounded pre-policy checks, and an interactive multi-model runner/viewer. |
| [`llm-council`](skills/llm-council/) | Run an LLM council for a consequential question, idea, or decision — supports Advisor mode (five independent thinking lenses, blind peer review, decision brief) and Multi-model mode (Karpathy-style OpenRouter answers, peer rankings, synthesis, and saved conversations). |
| [`migrate`](skills/migrate/) | Plan and execute risky framework, SDK, runtime, or schema upgrades in reversible leaf, internal, and core waves with build/test parity checks and a rollback brief. |
| [`perf`](skills/perf/) | Audit applications for speed bottlenecks — JS bundles, duplicate deps, barrel imports, waterfalls, N+1 ORM queries, missing DB indexes, unoptimized images, blocking sync I/O, and memory leaks. |
| [`privacy-check`](skills/privacy-check/) | Trace personal data (PII) across logs, storage, third-party APIs, and LLMs; checks consent gating, account-deletion cascades, retention policies, and GDPR/app-store Data Safety gaps. |
| [`repo-onboard`](skills/repo-onboard/) | Read-only repository architecture mapper inventorying languages, frameworks, run/test commands, entrypoints, API routes, auth/DB boundaries, and env var names with Mermaid diagrams. |
| [`ship`](skills/ship/) | Diff-scoped pre-merge PR and release gate catching breaking exports, missing migrations, destructive SQL, missing `.env.example` keys, debug leftovers, and untested changes with changelog drafts. |
| [`solo-deck`](skills/solo-deck/) | Overhaul an existing presentation or build an original editable 16:9 PowerPoint Morph pitch deck solo — HTML slides, native OOXML `.pptx` with Morph transitions, PDF preview, thumbnails, and anti-slop audit. |

## Installing a Skill

Copy any folder under `skills/<skill-name>/` into your host's skills directory (for example, `~/.agents/skills/` for Codex or `~/.claude/skills/` for Claude Code). See each skill's `README.md` and `SKILL.md` for specific setup and usage instructions.
