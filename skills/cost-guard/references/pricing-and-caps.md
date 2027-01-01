# Pricing Formulas, Caps & Spend Controls

Use this reference when reviewing **Cost Guard** findings and recommending hard provider caps.

## 1. Unit-Cost Formulas (Show Your Math)

- **LLM calls**: `monthly_usd = users × calls_per_user_mo × ((input_tokens / 1e6 × input_rate) + (output_tokens / 1e6 × output_rate))`
  - Unbounded `max_tokens` lets prompt-injection or verbose outputs 10x output spend (output tokens are typically 3–5× pricier than input tokens).
  - Prompt caching cuts repeated system-prompt/context input tokens by ~50–90% depending on provider.
- **Database reads**: `monthly_usd = users × queries_per_user_mo × rows_scanned_or_docs × unit_rate`
  - N+1 loops turn 1 page load into `1 + N` round trips; unbounded `SELECT *` / Firestore `getDocs(collection(...))` scale linearly with total table size.
- **Bandwidth & media egress**: `monthly_usd = users × page_loads_mo × uncached_asset_mb × (1 - cdn_hit_rate) / 1024 × egress_rate`

## 2. LLM & AI Spend Caps

| Provider | Request-Level Guardrails | Hard Dashboard Caps |
| --- | --- | --- |
| **OpenAI** | Set `max_completion_tokens` / `max_output_tokens`, `timeout`, `maxRetries <= 2`; route classification/extraction to mini/nano models. | **Settings → Billing → Limits** (hard monthly budget + email alert) + per-project limits. |
| **Anthropic** | Set `max_tokens` (required), add `cache_control: { type: "ephemeral" }` on stable system/tool prefixes, cap retries. | **Settings → Billing → Spend limits** + workspace caps. |
| **Google Gemini** | Set `maxOutputTokens`, use `cachedContent` for large shared prompts, pick Flash models for routine work. | **Cloud Console → Billing → Budgets & alerts** + **APIs & Services → Quotas**. |
| **OpenRouter** | Set `max_tokens`, disable unlimited fallback chains to pricier tiers, add request timeouts. | **Settings → Keys** explicit **Credit limit** per API key + disable auto top-up. |

## 3. Database & Query Caps

- Replace `for (const id of ids) await db.find(id)` with a single `findMany({ where: { id: { in: ids } } })` or SQL `JOIN`.
- Replace `SELECT *` with explicit columns and `LIMIT` / cursor pagination (`created_at, id`).
- On Firestore, always pair `getDocs` with `limit(N)` and paginate via `startAfter`.
- Cache slow read-heavy GET endpoints with `Cache-Control: public, s-maxage=60, stale-while-revalidate=300` (only for non-personal responses!).

## 4. Serverless, Compute & Egress Caps

- **Cloud Run / Firebase App Hosting**: Set `maxInstances` (e.g., `2`–`10` for launch) and request `concurrency` + `timeoutSeconds`.
- **AWS Lambda**: Set `reservedConcurrentExecutions` and short `Timeout` (3–30s); enable CloudWatch/AWS Budgets zero-spend or fixed cap alerts.
- **Vercel**: Set `maxDuration` in `vercel.json` and enable **Spend Management** hard pause limit.
- **Cloudflare Workers**: Configure CPU limits and R2/Workers billing notifications.
- **Supabase**: Keep **Spend Cap ON** on Pro plans to block unexpected overage charges.
- **Static media**: Convert oversized PNG/JPG to AVIF/WebP, compress video, set immutable long-lived `Cache-Control` on fingerprinted assets.
