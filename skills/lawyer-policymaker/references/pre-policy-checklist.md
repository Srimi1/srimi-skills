# Pre-Policy Checklist: 7 Universal Pillars Before Writing Any Policy

Never draft legal prose to hide product uncertainty. Complete these seven checks **before** putting any policy (Terms, Privacy, Billing/Subscriptions/Refunds, Acceptable Use, AI/Data, B2B MSA/SLA/DPA, Marketplace Rules, or Community Guidelines) in front of users.

---

## 1. Operational & Technical Truth Audit (Reality First)

Legal promises that contradict actual product or service behavior create immediate liability and destroy customer trust.

- [ ] **Local/device vs. server-side map**: What stays on the user's device vs. what crosses the network to your backend, cloud host, or external APIs?
- [ ] **Storage & cookies**: Exact inventory of browser/app storage, session tokens, analytics, and cookies—including expiry windows and how users clear them.
- [ ] **Data stores & log retention**: What databases/tables store user data, how long records live, and whether application or security logs capture payloads, identifiers, or anonymized counts only.
- [ ] **Deletion & offboarding cascades**: Verify what *clear*, *delete*, *cancel*, *withdraw consent*, or *close account* actually erase—and what survives (e.g., statutory tax/invoice records, backups, or anti-abuse hashes).
- [ ] **Unverified promises**: Tag every assumption not confirmed in code, ops docs, or vendor dashboards with `[VERIFY BEFORE PUBLISH]`.

## 2. Vendor, Sub-Processor & AI Supply Chain

Treat every cloud host, database, payment provider, analytics tool, CDN, fulfillment partner, or AI/LLM API as a link in your accountability chain.

- [ ] **Sub-processor / vendor inventory**: List each external service and the exact data or content it receives.
- [ ] **Processor contracts & DPAs**: Confirm written terms covering instructions-only processing, security safeguards, breach notification timing, and deletion upon termination.
- [ ] **AI vendor terms (when applicable)**: Confirm whether commercial API terms prohibit training/fine-tuning on customer inputs and state exact retention limits. If you redact/anonymize inputs before calling an AI model, disclose that automated scrubbing can miss unusual formats—never claim 100% perfection.
- [ ] **Cross-border transfers**: Identify processing regions and satisfy applicable transfer mechanisms (e.g., adequacy decisions, SCCs, or local restricted-country rules).
- [ ] **Third-party embeds & external links**: Disclose external embeds, fonts, media/CDNs, or partner links and clarify that you do not control third-party sites.

## 3. Jurisdiction & Sectoral Discovery (Match Where You Actually Operate)

Do not copy-paste compliance rules from an irrelevant region. First record **(a)** where the operating entity is based, **(b)** where users/buyers are located, and **(c)** whether the domain is regulated.

- [ ] **EU / UK (GDPR, UK GDPR, ePrivacy, Consumer Rights)**: Lawful basis, transparent notice, 30-day data-subject rights, cookie consent for non-essential trackers, withdrawal rights/cooling-off where required, DPAs, SCCs.
- [ ] **United States (FTC Act, CCPA/CPRA & state privacy/auto-renewal laws)**: Clear disclosures before purchase/renewal, "do not sell or share" options where triggered, one-click/simple cancellation matching sign-up friction, truthful claims.
- [ ] **India (DPDP Act 2023 & Rules, Consumer Protection / E-Commerce Rules, IT Act / CERT-In)**: Itemized notice & granular consent, erasure/correction/redressal rights, Grievance Officer contact & SLA, anti-dark-patterns compliance, security logs/breach reporting timelines.
- [ ] **Other regions (Canada PIPEDA/Law 25, Brazil LGPD, Australia/Singapore/APAC, etc.)**: Verify local notice, consent, cross-border, and consumer-remedy statutes for target markets.
- [ ] **Age & sectoral triggers**: Confirm minimum age/parental-consent rules if minors may use the product, and sectoral laws where applicable (health, finance/payments, education, employment screening, marketplaces, or user-generated content).

## 4. Commercial Model, Billing, Cancellations & Remedies

Match clauses to **how value and money actually move**—and remember that payment disputes hurt reputation faster than lawsuits.

- [ ] **Pricing & billing model**: State clearly whether the product is free, one-time purchase, subscription/auto-renewing, usage/credit-based, marketplace commission, or custom B2B invoice.
- [ ] **Failure & non-delivery protection**: Define what happens when a service, delivery, or paid operation fails, times out, or is rejected (zero unfair charge / clear credit or refund restoration).
- [ ] **Payment gateway edge cases (when charging money)**: Document duplicate charges, failed/unsigned/uncaptured holds, webhook delays, taxes/invoices, and the reference ID needed for fast resolution.
- [ ] **Cancellation, expiry & discontinuation**: State renewal dates, simple cancellation steps, credit/balance expiry (if any), advance notice for material pricing changes, and fair handling of prepaid balances if the service winds down.
- [ ] **Refund / SLA remedy timeline**: Spell out eligible refunds or service credits, exclusions permitted by law, and realistic response/payout SLAs.

## 5. Content/IP Ownership, Acceptable Use & Proportionate Liability

Protect the organization fairly without predatory, fear-inducing boilerplate.

- [ ] **User ownership & narrow license**: Reassure users they own their uploads, data, and work outputs; limit the operator's license strictly to running the requested service (unless broader use is explicitly agreed).
- [ ] **Scope & non-advice boundaries**: State plainly what the product *does* and *does not* guarantee (e.g., assistive/informational outputs vs. guaranteed outcomes, regulated professional advice, or autonomous actions on the user's behalf).
- [ ] **Fair acceptable use / community rules**: Prohibit illegal activity, harassment, scraping, overloading, abuse, reverse-engineering (beyond lawful rights), and uploading third-party personal data without permission. Safeguard genuine users (e.g., appeal paths before confiscating prepaid balances or banning shared networks).
- [ ] **Proportionate liability**: Exclude indirect/consequential losses only *"to the maximum extent permitted by applicable law"*—never attempt to waive mandatory statutory rights, fraud, or willful misconduct.

## 6. Trust-Led & Growth-Enabling Policy Design

Clear policies reduce support tickets, speed up B2B/partner reviews, and improve conversion.

- [ ] **60-Second Plain-Language Promise**: Put a short, scannable summary above the formal clauses.
- [ ] **“What We Do / What We Never Do” table**: Highlight genuine strengths (e.g., minimal collection, no hidden fees, human control, easy export) accurately.
- [ ] **Readable structure**: Short sentences, active voice, clear headings, real *Last updated* / *Effective* dates, and direct human contact info instead of buried forms.
- [ ] **Zero dark patterns**: No pre-ticked marketing/consent boxes, no hidden auto-renewals, no deceptive urgency, and cancellation/deletion as easy as sign-up.

## 7. Front-of-Customer Sunshine Rule & `[VERIFY BEFORE PUBLISH]` Ledger

Run every policy through the **Boardroom Customer / Affected Stakeholder Seat** and attach a verification ledger for every open dependency:

| Tag | Action Required Before Publish | Owner | Status |
| --- | --- | --- | --- |
| `[VERIFY: VENDOR]` | Confirm vendor/AI DPA, no-training tier, and hosting region in dashboard/contracts | Founder / Ops | Pending |
| `[VERIFY: PRODUCT]` | Verify UI matches written consent, cancellation, export, deletion, and age-gate flows | Eng / Product | Pending |
| `[VERIFY: LEGAL]` | Confirm entity details, applicable jurisdictions, taxes, and liability caps with qualified local counsel | Founder / Counsel | Pending |
| `[VERIFY: OPS]` | Confirm support/redress inbox monitoring, incident SOP, and refund/SLA execution | Ops | Pending |
