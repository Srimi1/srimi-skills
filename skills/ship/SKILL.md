---
name: ship
description: Run a diff-scoped pre-merge PR and release gate check before merging or releasing. Catches breaking API or export changes, schema edits missing migrations, destructive SQL, new env vars missing from .env.example, leftover debug/console.log/TODO/focused tests, untested source changes, and drafts a PR summary and changelog without touching .env values. Use when the user asks if a branch or PR is ready to merge/ship, wants a pre-merge check, or wants a release gate and changelog draft.
---
# Ship

Gate a branch, PR, or release on diff-scoped facts so regressions, broken contracts, and messy leftovers do not land on `main`.

## Non-Negotiable Rules

1. **Read-only gate first.** Never push, merge, tag, or edit files until the user explicitly approves specific fixes.
2. **Never read `.env` values.** Check `.env.example` / `.env.sample` / `.env.template` key names only.
3. **Stay diff-scoped.** Do not derail a PR with unrelated pre-existing cleanup unless the user asks for it.

## Phase 1: Inspect the Diff

Run the bundled script against the repo:

```sh
python3 <skill_dir>/scripts/ship_check.py --root <app_dir> --format json
```

Pass `--base <ref>` to compare against a specific branch or `--staged` for staged changes only. Also read [references/release-checklist.md](references/release-checklist.md), review the actual diff hunks manually for subtle logic or contract bugs, and run the repository's existing lint/typecheck/test/build commands (read-only verification).

## Phase 2: Ship Verdict & Approval Gate

Present:
- **Verdict**: `READY` or `BLOCKED`
- **Merge Blockers (`SHIP-BLOCK-*`)**: destructive SQL, missing migrations, missing `.env.example` keys, removed exports/routes, focused tests (`.only`), `debugger` statements, or real `.env` files in the diff.
- **Warnings (`SHIP-WARN-*`)**: `console.log`/`debug`, skipped tests, bare `TODO`s, untested source files, large diffs/binaries.
- **Draft PR Summary & Changelog Draft** (`Added`, `Changed`, `Removed`).
- **Approval Prompt**: ask which blockers/warnings to clean up locally (e.g., remove debug logs, add `.env.example` placeholders, write targeted tests, or update `CHANGELOG.md`).

## Phase 3: Approved Cleanup & Re-Check

Apply only approved edits, re-run `ship_check.py` plus the project's test/build suite, and confirm the verdict transitions cleanly to `READY` (without pushing, merging, or tagging unless requested).

## Phase 4: Final Launch Summary

Report: **Fixed**, **Remaining Blockers / Warnings**, **Deployment Notes** (new env var names & migration order), and **Draft PR / Changelog**.