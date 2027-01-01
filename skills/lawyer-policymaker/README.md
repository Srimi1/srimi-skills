# Lawyer Policymaker

A **universal policy-making skill** for any product, startup, SaaS, app, marketplace, open-source project, or organization—anywhere in the world. Draft, pressure-test, and harden any customer-facing or operational policy (Terms of Service, Privacy Policy, Subscriptions/Trials/Refunds, Acceptable Use, AI & Data Governance, B2B MSA/SLA/DPA, Marketplace Rules, Security, or Community Guidelines) using a **multi-judge Boardroom**, **NotebookLM-grounded pre-policy checks**, and a mandatory **Customer Veto Seat**.

> If the board isn't comfortable sharing a policy face-to-face with the people it governs—or the Customer Seat vetoes it—the policy is ruled **`NOT APPLICABLE`** until fixed.

## Modes

- **Boardroom mode (Subagents)**: Four independent specialist judges (**Regulatory & Privacy**, **Commercial & Risk**, **Growth & Trust**, **Technical Truth**) draft proposals, cross-examine anonymized peers on a 5-parameter rubric (`legal`, `accuracy`, `growth`, `clarity`, `comfort`), and submit to an isolated **Customer / Affected Stakeholder Seat** with hard veto power. A General Counsel Chair enforces the Applicability Gate, runs an amendment re-check if vetoed, and exports HTML/Markdown reports.
- **Multi-model mode (Python runner)**: Zero-dependency Python 3.10+ stdlib runner supporting OpenRouter models (`--allow-paid` gated) or offline `--fixture` demos, with SQLite history, HTML/Markdown exports, and a loopback web viewer.

## Install the skill

Copy `SKILL.md`, `scripts/`, `assets/`, and `references/` together into `lawyer-policymaker/` under your host's skills directory (for example, `~/.agents/skills/` or `~/.claude/skills/`). See [SKILL.md](SKILL.md) for the complete workflow and [references/pre-policy-checklist.md](references/pre-policy-checklist.md) for the universal 7-pillar pre-policy guide.

## Try Multi-model mode offline

Requires Python 3.10 or newer with no third-party dependencies. The shipped fixture uses canned responses and makes zero network requests:

```sh
python3 scripts/policymaker.py run --fixture assets/demo-fixture.json --question "Draft and audit a transparent trial, cancellation, and data-handling policy for our product"
python3 scripts/policymaker.py serve --fixture assets/demo-fixture.json --port 0
```

## Run tests

From this skill directory:

```sh
python3 -B -m unittest discover -s tests -v
```

## References

- [Pre-policy checklist](references/pre-policy-checklist.md) — Universal 7-pillar checklist before drafting any policy.
- [NotebookLM workflow](references/notebooklm-workflow.md) — Citation-locked source packs, 5 verification checks, and optional local CLI/MCP usage.
- [Multi-model reference](references/multi-model.md) — Configuration schema, OpenRouter safety gate, CLI subcommands, and verification.

## License

MIT (matching this repository). Outputs are structured policy drafts for operational and qualified legal review, not formal attorney-client legal advice.
