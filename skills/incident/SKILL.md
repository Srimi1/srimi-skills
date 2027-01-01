---
name: incident
description: Run disciplined root-cause debugging and write a blameless postmortem instead of guessing. Redacts secrets from logs/stack traces, correlates frames with recent Git commits, requires a minimal failing reproduction before fixing, applies the smallest user-approved fix with before/after proof, and outputs a short postmortem. Use when debugging a crash, production bug, regression, stack trace, or outage, or when asked for a root-cause analysis or postmortem.
---
# Incident

Debug failures with evidence instead of trial-and-error edits.

## Non-Negotiable Rules

1. **No production edits before reproduction.** Reproduce the bug minimally and identify the exact root cause first.
2. **Secret-safe logs only.** Always pass logs/traces through [scripts/incident_triage.py](scripts/incident_triage.py) so bearer tokens, API keys, and passwords are redacted to `<REDACTED>`.
3. **Approval before fixing production code.** Present the root-cause hypothesis, suspect commits, and proposed minimal fix; wait for approval before modifying production code.

## Workflow

1. **Triage (read-only)**:
   ```sh
   python3 <skill_dir>/scripts/incident_triage.py --root <app_dir> --log <crash.log> --format json
   ```
   (Or pass `--error "<trace>"` and `--query "<endpoint-or-symbol>"`.)
2. **Reproduce & isolate**: Follow [references/debugging-and-postmortem.md](references/debugging-and-postmortem.md) to confirm the smallest failing repro and exact root cause.
3. **Approve & fix**: After user approval, apply the minimal fix. Show the repro failing before and passing after, plus regression suite output.
4. **Postmortem**: Output the concise blameless postmortem (Impact, Root Cause, Trigger, Timeline, Fix & Proof, Preventive Actions). Save `incident-postmortem-<timestamp>.md` only if requested.