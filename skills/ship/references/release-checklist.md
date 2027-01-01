# Release & Pre-Merge Checklist

## Breaking-Change Checks
- **REST / HTTP API**: removed routes, renamed fields, changed status codes, or newly required request params require versioning or backward-compatible defaults.
- **Database migrations**: always use expand-and-contract (`ADD NULL` → backfill → `NOT NULL`); avoid `DROP TABLE`, `DROP COLUMN`, or `TRUNCATE` in the same deploy that stops reading them.
- **Library / SDK exports**: preserve existing exported function names/signatures or add a deprecation alias before removing.
- **Config / Environment variables**: every new env var referenced in code must appear in `.env.example` (placeholder only) and be set in production *before* deploying code that requires it.

## SemVer Guide
- **PATCH**: bug fixes with no breaking API or schema changes.
- **MINOR**: backward-compatible new features or additive endpoints/columns.
- **MAJOR**: breaking API/schema/runtime requirements.

## PR Description Template
```markdown
## Summary
- What changed and why

## Verification
- Tests / build / lint commands run and results

## Deployment & Rollback Notes
- New env vars (names only), migrations, feature flags, rollback steps
```
