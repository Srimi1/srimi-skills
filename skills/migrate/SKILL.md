---
name: migrate
description: Plan and execute risky framework, SDK, runtime, or schema upgrades in reversible checkpoints. Inventories versions and deprecated APIs, groups affected files into leaf/internal/core waves by coupling, verifies build and test parity after every approved wave, and outputs a rollback brief. Use when upgrading major dependencies, migrating APIs or schemas, or running a large multi-file refactor.
---
# Migrate

Run upgrades and refactors in small, verified, reversible waves instead of a single big-bang edit.

## Non-Negotiable Rules

1. **Inventory & baseline first.** Run `migrate_inventory.py` and confirm the existing baseline build/tests *before* changing anything.
2. **Approval per wave/plan.** Present the ordered checkpoint plan (`wave_1_leaf` → `wave_2_internal` → `wave_3_core`) and wait for explicit approval before editing.
3. **Stop on failure.** Re-run build/tests and burn-down counts after each checkpoint. Never stack fixes onto a red build across multiple waves.

## Workflow

1. **Baseline & blast-radius inventory**:
   ```sh
   python3 <skill_dir>/scripts/migrate_inventory.py --root <app_dir> --package <pkg> --format json
   ```
   (Add repeatable `--package` or `--pattern "<regex>"` flags as needed.)
2. **Checkpoint Plan & Approval Gate**: Review [references/migration-patterns.md](references/migration-patterns.md), note if the working tree is dirty, and present the wave plan (`MIG-*` hits, breaking changes, rollback plan). Wait for approval.
3. **Execute Wave-by-Wave**: Migrate one approved wave at a time, running verification + `migrate_inventory.py` after each wave to prove the burn-down count drops to zero while tests stay green.
4. **Migration Summary & Rollback Brief**: Close with **Completed Waves**, **Remaining Burn-Down / Breaking Changes**, **External/DB Steps Only You Can Do**, and **Exact Rollback Steps**.