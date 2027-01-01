---
name: cost-guard
description: Audit an application for cloud, database, bandwidth, and AI/LLM bill-shock traps before launch. Finds unbounded LLM calls and retries, missing max_tokens or prompt caching, N+1 DB/HTTP loops, unbounded queries, oversized static assets, and missing serverless scaling caps — and projects monthly spend at 100, 1,000, and 10,000 users behind an approval gate. Use when the user asks to check API/cloud/AI costs, prevent bill shock, run a cost audit, or optimize spend.
---
# Cost Guard

Find bill-shock traps before real traffic hits them, estimate monthly spend at scale, and apply only user-approved caps without breaking features.

## Non-Negotiable Rules

1. **Read-only first, fix only what the user approves.** Run discovery across the codebase, present `COST-*` findings and spend estimates, and wait for explicit approval before editing code or infra configs.
2. **Never invent hidden prices or read secret files.** State every assumption explicitly in spend projections (`sessions/user`, `tokens/call`, `egress MB`). Never print `.env` values.
3. **Do not break features.** Ensure capped `max_tokens`, timeouts, pagination, and scaling caps leave core user flows intact and verify with builds/tests after every approved change.

## Phase 1: Read-Only Discovery

Run the bundled zero-dependency scanner from this skill directory:

```sh
python3 <skill_dir>/scripts/cost_scan.py --root <app_dir> --users 100,1000,10000 --format json
```

Read [references/pricing-and-caps.md](references/pricing-and-caps.md) and manually verify high-impact paths the static scanner cannot prove alone:
- Server endpoints that invoke paid LLM, search, email/SMS, image, or video APIs without per-user quotas or rate limits.
- Background jobs/cron schedules that scan full tables repeatedly or retry failing paid requests indefinitely.
- Public media/download routes missing CDN cache headers (`Cache-Control`).
- Cloud billing/scaling configuration (`apphosting.yaml`, `serverless.yml`, `vercel.json`, `wrangler.toml`, Terraform, Cloud Run flags).

## Phase 2: Findings, Spend Projections & Approval Gate

Present:
1. **Ranked `COST-*` table** (`ID | Severity | Category | file:line | Risk | Proposed Fix`).
2. **Monthly Spend Projection Table** for `100`, `1,000`, and `10,000` MAU (`Before` vs `After Caps`, broken down by LLM / DB reads / Egress) with explicit assumptions.
3. **Approval Prompt**: ask which `COST-*` items to apply (code fixes, asset compression guidance, infra cap edits).

## Phase 3: Approved Fixes & Verification

1. Apply only approved items (add `max_tokens`, timeouts, retry caps, prompt caching, N+1 batching, query `LIMIT`s, scaling caps).
2. Re-run the app's tests/build to verify no feature regresses.
3. Re-run `cost_scan.py` to verify fixed hotspots cleared and update the before/after projections.

## Phase 4: Cost Readiness Checklist

Always finish with these four sections (optionally saving `cost-report-<timestamp>.md` if requested):

1. **Fixed** — Completed `COST-*` items, exact locations, and updated spend estimate delta.
2. **Approved Pending** — Approved items needing manual/external execution (e.g., asset re-encoding or staging deploy).
3. **Billing Dashboard Caps Only You Can Set** — Exact console paths for hard monthly budgets, alerts, and auto-pause/spend-cap toggles for each detected provider.
4. **Remaining Spend Exposure (in plain words)** — Honest summary of unapproved items and how a traffic spike or abuser could still run up a bill.