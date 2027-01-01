# Privacy, PII Minimization & Store-Review Guide

> **Note**: This engineering audit identifies technical data-flow gaps — it is **not formal legal advice**. Have qualified counsel review your Privacy Policy, Terms, and Data Processing Agreements (DPAs).

## 1. PII Tiers
- **Standard PII**: name, email, phone, mailing address, IP address, device ID, date of birth.
- **Sensitive PII**: SSN/national ID/passport, payment card/bank/IBAN, precise geolocation, health/medical, biometrics. Avoid storing directly when a processor (e.g., Stripe) can tokenize it.

## 2. Common Engineering Fixes
- **Log redaction**: Replace `console.log(req.body)` with an explicit allowlist of non-PII fields (`requestId`, `route`, `status`, `durationMs`). Use Pino `redact` or a structured scrubber for `email`, `phone`, `ssn`, `authorization`.
- **LLM / 3P minimization**: Strip direct identifiers (email, phone, full name, SSN) or replace with opaque internal UUIDs before sending prompts to LLMs. Verify zero-retention / no-training API settings and DPAs.
- **Trackers & Session Replay**: Default to `maskAllInputs: true` (PostHog/FullStory/Hotjar), `sendDefaultPii: false` (Sentry), and gate non-essential analytics behind explicit consent for EU/EEA/UK users.
- **Account Deletion (GDPR / Apple App Store / Google Play)**: Add `ON DELETE CASCADE` (or `SET NULL` for anonymized accounting records) on user foreign keys, and provide a verified in-app `DELETE /account` flow that also deletes third-party/storage blobs.
- **Retention**: Define explicit TTLs for sessions, OTPs, raw logs, and inactive accounts.
