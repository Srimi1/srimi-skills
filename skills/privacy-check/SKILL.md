---
name: privacy-check
description: Trace how personal data (PII) enters, is logged, stored, and sent to third-party APIs or LLMs. Checks PII in logs, tracker masking/consent gating, account-deletion cascades, retention policies, and GDPR/app-store Data Safety gaps — without ever printing real user PII. Use when the user asks for a privacy audit, PII check, GDPR readiness review, or App Store / Play Store data safety check.
---
# Privacy Check

Map every personal-data flow in the app, catch accidental leaks before launch, and fix only approved gaps.

## Non-Negotiable Rules

1. **Read-only first, approval before edits.** Present the PII data-flow map and `PRIV-*` findings before editing loggers, LLM payloads, migrations, or deletion routes.
2. **Never print literal PII or `.env` values.** Refer strictly to field names, file/line locations, and `<REDACTED_PII>`.
3. **Engineering review ≠ legal advice.** State clearly that legal policy text and DPAs require counsel or owner verification.

## Workflow

1. **Read-only scan**:
   ```sh
   python3 <skill_dir>/scripts/privacy_scan.py --root <app_dir> --format json
   ```
   Follow [references/privacy-compliance-guide.md](references/privacy-compliance-guide.md) and manually verify third-party SDK configs and deletion paths.
2. **Data-Flow Map & Approval Gate**: Show storage entities, logging leaks, LLM/3P outbound flows, tracker inventory, deletion/retention coverage, and numbered `PRIV-*` items. Wait for user approval.
3. **Approved fixes & proof**: Apply only approved fixes (log redaction, prompt PII stripping, tracker masking/consent hooks, delete cascades, deletion handler) and add targeted verification tests.
4. **Privacy & Store-Review Checklist**: Close with **Fixed**, **Approved Pending**, **Policy / Dashboard / DPA Steps Only You Can Do**, and **Remaining Privacy Risk (in plain words)**.