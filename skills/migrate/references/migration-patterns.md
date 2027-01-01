# Safe Upgrade, Refactor & Rollback Patterns

## 1. Wave-Based Execution
- **Wave 1 (`wave_1_leaf`)**: files with `0` inbound references — migrate and verify first with minimal blast radius.
- **Wave 2 (`wave_2_internal`)**: files imported by 1–3 modules — migrate once Wave 1 is green.
- **Wave 3 (`wave_3_core`)**: shared hubs (4+ inbound refs) — wrap behind compatibility shims so callers continue working until cutover.

## 2. Database Expand-and-Contract
1. **Expand**: add new column/table as nullable or with safe default (backward-compatible with old code).
2. **Dual-write & backfill**: ship app code writing both old and new shapes; backfill historic rows.
3. **Cut over reads**: switch readers to the new shape once verified.
4. **Contract (separate later release)**: drop the old column/table only after rollback window closes.

## 3. Rollback Checkpoints
- Start from a clean Git branch (`git status` clean) or stash unrelated edits first.
- Verify build + tests after **every** wave. If a checkpoint fails, stop and roll back that checkpoint instead of stacking speculative fixes.
- Record the exact rollback command (`git revert <sha>` or down-migration) in the final brief.
