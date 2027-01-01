# Humanizer Rubric & Fact-Lock Rules for Slides

Apply this rubric to **every headline, bullet, chart label, callout, caption, and speaker note** before finalizing HTML, PPTX, or PDF outputs.

## 1. What Must Never Change (Fact-Lock)

1. **Direct quotations** stay verbatim (exact words, punctuation, and quote marks).
2. **Numbers, units, currency, timeframes, and rankings** stay exact. Do not round `"41.6%"` to `"nearly half"` or change `"up to 3x"` to `"3x"`.
3. **Causation vs. correlation, plan vs. result.** Keep `"targets"`, `"plans to"`, `"in testing"`, and `"pilot"` intact. Never upgrade a plan into a shipped result.
4. **Proper names, dates, and sources.** Keep citations in speaker notes or compact footers (`14–16px`).
5. **Missing concrete facts** use explicit **`[TO CONFIRM: ...]`** tags (e.g., `[TO CONFIRM: Exact pricing tier]`, `[TO CONFIRM: Founder email]`) instead of invented figures or vague fluff (`"competitive pricing"`, `"trusted worldwide"`).

## 2. High-Frequency AI Tells to Remove

| AI Tell | Draft (Remove) | Human Rewrite (Keep) |
| --- | --- | --- |
| **Hype & promo verbs** | "Unlock the power of seamless workflow orchestration." | "Run your weekly reports in one shared sheet." |
| **Stock AI nouns** | "A testament to innovation in today's fast-paced landscape." | "Built for small operations teams updating inventory daily." |
| **Not-X-but-Y reframing** | "It's not just a dashboard — it's a smarter way to grow." | "The dashboard flags overdue invoices before Friday payout." |
| **Staged openers** | "Let's dive into why this matters." / "Great question!" | Start with the finding: "Manual handoffs add 2 steps per order." |
| **Forced triads** | "Fast, scalable, and transformative." | "Imports CSVs in under 10 seconds." (or list real items only) |
| **Bold-label monotony** | "**Speed:** Fast processing. **Clarity:** Clear views." | Lead with concise verbs or plain short clauses. |
| **Em-dash clutter** | "One tool — built for speed — across every team — everywhere." | "One tool for ops and finance teams." |
| **Empty superlatives** | "Game-changing", "revolutionary", "best-in-class", "world-class" | Replace with verified evidence, or delete. |

## 3. Slide-Specific Tightening Checks

- **Headlines**: Say the takeaway in `<= 10` words (`"What changes for the team"`, not `"Overview of Operational Transformation"`).
- **Bullets**: One clause per line, `<= 14` words, parallel grammar, no ending period on short fragments.
- **Speaker notes**: Write as natural spoken English plus labeled metadata (`Source:`, `Assumption:`, `Cue:`, `[TO CONFIRM: ...]`). Never script fake enthusiasm (`"We're thrilled to share..."`).
- **Final read-aloud check**: Would a founder, engineer, or analyst actually say this sentence out loud in a quiet room? Compare every rewritten number, quote, and conclusion against the original Fact Ledger.
