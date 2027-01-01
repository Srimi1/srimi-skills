---
name: lawyer-policymaker
description: Universal policy-making skill for any product, startup, SaaS, marketplace, app, or organization. Draft, audit, or upgrade any policy (terms, privacy, billing/subscriptions/refunds, acceptable use, AI/data governance, B2B SLA/DPA, marketplace, security, or community guidelines) through a multi-judge boardroom with a mandatory Customer Veto Seat and NotebookLM source-grounded pre-policy checks. Rules any policy NOT APPLICABLE if the board or Customer Seat is uncomfortable sharing a clause face-to-face with the people affected. Supports Boardroom subagent mode and Multi-model OpenRouter/offline runner mode.
---
# Lawyer Policymaker

Draft clear, trustworthy policies for **any product, business, startup, platform, or organization** in **any jurisdiction**. Every policy passes through a multi-angle Judge Boardroom and a mandatory **Customer / Affected Stakeholder Veto Seat** grounded in verified product facts and applicable law.

Supported policy types include Terms of Service, Privacy & Cookie Notices, Subscriptions / Trials / Billing / Refunds, Acceptable Use & Community Guidelines, AI & Data Governance, B2B MSAs / SLAs / DPAs, Marketplace Buyer–Seller Rules, and Security / Disclosure Policies.

> **Core Rule — The Front-of-Customer Applicability Test:** If the board is not comfortable reading a clause aloud face-to-face to a real customer or affected user—or the Customer Seat vetoes it for hidden traps, unfair forfeiture, or intimidating legalese—the policy is ruled **`NOT APPLICABLE`** until rewritten.

## Choose the mode

- **Boardroom mode** (default on hosts with independent subagents; no OpenRouter API key needed): Runs Stage 0 source grounding, four independent specialist Judge subagents, blind 5-parameter rubric peer review, an isolated **Customer / Affected Stakeholder Seat** veto audit, and a General Counsel Chair synthesis (with amendment re-check if vetoed).
- **Multi-model mode**: Uses [the bundled runner](scripts/policymaker.py) and follows [the multi-model configuration and command reference](references/multi-model.md). Use `--fixture assets/demo-fixture.json` for offline demos/tests. For live OpenRouter runs, get explicit user approval before adding `--allow-paid`.

Use Boardroom mode for requests like “draft our privacy policy,” “audit our cancellation and refund terms with a customer seat,” “write a B2B SLA/DPA,” or “create a full launch policy suite for my product.” Handle simple one-line legal terminology lookups normally. Always note that generated policies are structured drafts for operational and qualified legal review—not formal attorney-client legal advice.

## Stage 0: Pre-policy grounding & NotebookLM workflow

Before drafting a single clause, complete a source-grounded pre-policy check using [the universal 7-pillar pre-policy checklist](references/pre-policy-checklist.md) and [the NotebookLM workflow](references/notebooklm-workflow.md):

1. Inventory verified product behavior: client-side vs. server-side processing, cookies/local storage, retention windows, logs, deletion cascades, and third-party vendors, APIs, or AI models (when applicable).
2. Identify **where the operator and affected users actually are**, then map only the applicable legal regimes (for example: EU/UK GDPR & Consumer Rights, US FTC & state privacy/auto-renewal laws, India DPDP & consumer rules, Canada PIPEDA/Law 25, Brazil LGPD, APAC frameworks, plus sectoral rules such as health, finance, or minors when relevant).
3. Include commercial, monetization, refund, cancellation, dispute, or community-safety rules **matching the actual product model** (free, subscription, usage/credits, one-time purchase, marketplace, or B2B contract).
4. **NotebookLM grounding**:
   - Check if a local NotebookLM CLI/MCP (`nlm` or `notebooklm`) is installed and authenticated. If available, query the user's policy notebook read-only and verify citations using the 5 checks (Passage, Support, Status, Completeness, Primary Authority vs. Commentary).
   - If unavailable or unauthenticated, create a citation-locked `notebooklm-sources/` Markdown pack (`01-product-and-data-architecture.md`, `02-regulatory-and-pre-policy-obligations.md`, `03-existing-policies-and-deltas.md`) ready for direct upload into Google NotebookLM.
5. **Zero-Hallucination Rule**: Never invent technical promises (“zero retention”, “encrypted at rest”, “instant deletion”, “no third-party sharing”) without direct code or vendor verification. Tag every unconfirmed operational dependency with `[VERIFY BEFORE PUBLISH]`.

## Boardroom mode

### 1. Frame the policy & Customer Brief

Prepare two briefs and keep track of all source citations:

- **Judge Brief** (full detail): Organization/product context, actual architecture/data flows, vendors/AI models (if any), pricing/cancellation/remedy mechanics (if any), operator and user jurisdictions, target policy documents, and explicit `[VERIFY BEFORE PUBLISH]` gaps.
- **Customer Brief** (shorter, jargon-free): Written purely from the perspective of whoever will live under the policy (e.g., consumer, SaaS buyer, SMB admin, marketplace seller, creator, end-user, patient, or partner)—what the product does, what data, content, rights, or money are at stake, and what fair treatment they expect. Omit internal legal rationalizations and corporate excuses.

### 2. Collect four independent Judge proposals

Launch fresh subagents with isolated context (parallel within host limits). Give each only its lens and the Judge Brief, with no peer opinions. Ask for a concrete, self-contained policy blueprint, key clauses, risk catches, and plain-language framing in roughly 250–450 words (longer only when drafting a multi-document suite).

| Seat | Angle |
| --- | --- |
| Regulatory & Privacy Judge | Applicable statutory duties for the actual operator/user jurisdictions and sector, transparent notice, lawful basis/consent, age/eligibility rules where relevant, vendor/processor terms, security/breach duties, and accessible rights/redress channels. |
| Commercial & Risk Judge | Enforceability, pricing/billing/cancellation/refund or SLA remedies (matching the business model), IP and content ownership, acceptable use, scope/non-advice boundaries, and proportionate liability caps without predatory overreach. |
| Growth & Trust Judge | Trust, adoption, and conversion across end-users, buyers, and partners; layered “Plain-English Promise” summaries; zero dark patterns; turning honest practices into a clear competitive advantage. |
| Technical Truth Judge | Strict factual alignment with actual code, device vs. server boundaries, storage/cookies, logs, retention, third-party embeds/APIs/AI models, redaction limits (if any), and deletion behavior. |

If fewer than two usable Judge proposals return, save the partial transcript and stop before peer review.

### 3. Blind rubric cross-examination & Customer Seat Veto Audit

Shuffle the usable Judge proposals, strip role headers and obvious author signatures, and assign labels `Proposal A`, `Proposal B`, etc., keeping a private label-to-seat map.

Run two parallel review tracks using fresh isolated subagents:

- **Track A — Four Judge Rubric Reviewers**: Give each reviewer the Judge Brief and anonymized proposals (withholding the map and their earlier draft). Score every proposal `0`–`10` across five parameters (`legal`, `accuracy`, `growth`, `clarity`, `comfort`), explain blind spots (including any clause the board would be uncomfortable sharing openly), and end with `BOARDROOM RANKING:` (consecutive `1. Proposal X` lines).
- **Track B — One Mandatory Customer / Affected Stakeholder Seat**: Instantiate an isolated persona matching the actual target user/buyer/stakeholder. Give them **only** the Customer Brief and the anonymized proposals. Ask them to apply the **Front-of-Customer Comfort Rule**: *“If the team sat across from you and read this aloud before you signed up, used the product, or paid, would you feel respected, safe, and clear? Flag any hidden trap, unfair forfeiture, vague data sharing, or intimidating legalese as a dealbreaker.”* Require this exact block:

```text
CUSTOMER AUDIT:
COMFORT SCORE: <0-10>
PREFERRED PROPOSAL: <Proposal X or None>
DEALBREAKERS:
- <specific clause or issue, or None>
CUSTOMER VERDICT: <APPLICABLE | AMEND_REQUIRED | NOT_APPLICABLE>
```

### 4. Enforce the Applicability Gate, synthesize, and export

Give a **General Counsel Chair** subagent (or the host, disclosed transparently) the Judge Brief, named proposals, full Judge reviews, label map, rubric standings, and the Customer Seat Audit.

Apply the hard **Applicability Gate** (`comfort_threshold = 7` by default):

- **`APPLICABLE`**: `CUSTOMER VERDICT: APPLICABLE`, `COMFORT SCORE >= 7`, `DEALBREAKERS` empty (`None`), and no unresolved board comfort objection.
- **`AMEND_REQUIRED`**: `CUSTOMER VERDICT: AMEND_REQUIRED` or non-empty `DEALBREAKERS` while comfort score meets threshold.
- **`NOT_APPLICABLE`**: `CUSTOMER VERDICT: NOT_APPLICABLE`, `COMFORT SCORE < 7`, or missing/invalid Customer Audit.

**Mandatory Amendment Loop**: If the policy is `AMEND_REQUIRED` or `NOT_APPLICABLE`, the Chair must rewrite or strip every flagged clause/dealbreaker and run a fresh **Customer Seat Re-Check** subagent on the amended policy draft. Repeat until the Customer Seat returns `APPLICABLE` (`COMFORT SCORE >= 7`, `DEALBREAKERS: - None`)—or else stamp the deliverable **`BLOCKED — NOT APPLICABLE`** listing the exact product/business changes required before launch.

Save outputs in the requested output directory:

- `policy-boardroom-report-<timestamp>.html` — Self-contained, HTML-escaped interactive report with Applicability Banner, Customer Comfort Scorecard & Dealbreakers, Judge 5-parameter rubric standings, collapsible proposals/reviews, `[VERIFY BEFORE PUBLISH]` checklist, and final policy text.
- `policy-boardroom-transcript-<timestamp>.md` — Full fenced Markdown transcript (briefs, named proposals, label map, rubric reviews, Customer Audit, re-check if triggered, and final synthesis).
- Standalone customer-ready policy `.md` files when producing a policy suite.

## Multi-model mode

Use [the bundled runner](scripts/policymaker.py) and follow [references/multi-model.md](references/multi-model.md).

- Run from the user's workspace so session history stays in `.lawyer-policymaker/sessions.sqlite3`.
- Require explicit user authorization before adding `--allow-paid` for live OpenRouter calls. Keep `OPENROUTER_API_KEY` only in the environment.
- Inspect JSON progress events and stored turn state (`proposals`, `reviews`, `customer`, `chair`, `applicability`). Use `export` for standalone HTML/Markdown reports and `serve` for the loopback viewer.

## Credit

Extends the multi-agent council architecture of [`llm-council`](../llm-council/) (inspired by Andrej Karpathy's LLM Council and Advisor mode) with specialized legal/growth/technical Judge parameters, NotebookLM source-grounded verification, and a mandatory Customer Veto Gate.