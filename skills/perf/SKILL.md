---
name: perf
description: Audit an application for speed bottlenecks, heavy JS bundles and duplicate dependencies, wildcard barrel imports, sequential request waterfalls, N+1 ORM queries, missing database indexes, unoptimized images, blocking sync I/O, and memory leak patterns. Presents impact-ranked findings and before/after measurements behind an explicit approval gate. Use when the user asks to optimize speed, shrink bundles, fix slow queries, diagnose memory leaks, or run a performance audit.
---
# Perf

Find real bottlenecks, measure before and after, and ship only user-approved optimizations without breaking features.

## Non-Negotiable Rules

1. **Read-only first, approval before editing.** Run the scan and baseline measurements first; edit code, dependencies, or DB indexes only after explicit user approval.
2. **Evidence over micro-optimizations.** Rank findings by user-visible impact (LCP, API p95, DB load, RAM) and verify improvements with before/after numbers.
3. **Do not break behavior.** Run existing build and tests after every approved change.

## Workflow

1. **Read-only discovery**:
   ```sh
   python3 <skill_dir>/scripts/perf_scan.py --root <app_dir> --format json
   ```
   Consult [references/perf-playbook.md](references/perf-playbook.md) and collect baseline timings/bundle sizes where runnable.
2. **Impact-ranked `PERF-*` summary & Approval Gate**: Present `ID | Severity | Category | file:line | Proposed Fix | Expected Impact` and ask which IDs to apply.
3. **Approved fixes & measurements**: Apply only approved items, verify build/tests pass, and capture post-fix measurements alongside the baseline.
4. **Performance Launch Checklist**: Close with **Fixed (Before → After)**, **Approved Pending**, **Infra/CDN Steps Only You Can Do**, and **Remaining Performance Risk (in plain words)**.