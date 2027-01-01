# Disciplined Debugging & Blameless Postmortem Guide

## 5-Phase Incident Protocol
1. **Triage (Read-Only)**: Run `incident_triage.py` on the sanitized error/log and correlate local frames against recent commits. Do not touch code yet.
2. **Minimal Failing Reproduction**: Write the smallest deterministic test or command that reproduces the exact failure *before* editing production code.
3. **Root-Cause Isolation**: Use 5-Whys, binary narrowing, or `git bisect` (never shotgun edits). State the exact mechanism causing the bug.
4. **Smallest Approved Fix**: Get user approval before editing production code. Apply the narrowest safe fix that addresses the root cause without unrelated refactoring.
5. **Proof & Postmortem**: Show the repro test failing *before* and passing *after*, verify the broader test suite stays green, and write a brief blameless postmortem.

## Blameless Postmortem Template
```markdown
# Incident Postmortem: <Short Title>
- **Impact**: Who/what was affected and for how long
- **Root Cause**: Technical mechanism (focus on systems, not blame)
- **Trigger**: What changed or happened immediately before failure
- **Timeline**: Key timestamps (UTC)
- **Fix & Proof**: Minimal patch applied + test/command proving resolution
- **Preventive Actions**: Concrete tests, alerts, or guardrails to stop recurrence
```
