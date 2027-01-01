# Provider Key Rotation, Spending Limits & Budget Alerts

Use this reference in **Step 1 (Secrets)** and the **Dashboard Steps Only You Can Do** section of the final launch checklist. Tailor instructions to the exact providers found in the project.

> **General rotation rule**: Create the new key first, update the server environment variable in production and verify the app still works, then revoke/delete the exposed key immediately. If a secret was committed to a public Git repository, assume automated scrapers collected it within minutes.

## AI & LLM APIs

| Provider | Where to Rotate Key | Where to Set Spending Limits & Budget Alerts |
| --- | --- | --- |
| **OpenAI** (`sk-...`, `OPENAI_API_KEY`) | Platform Dashboard → **API Keys** (or Project → **API Keys**) → create new key → delete old key. | **Settings → Billing → Limits** (set **Hard monthly budget** + **Notification threshold** email; also set per-project limits under **Projects → Limits**). |
| **Anthropic** (`sk-ant-...`, `ANTHROPIC_API_KEY`) | Anthropic Console → **API Keys** → create new key → disable/delete exposed key. | **Settings → Billing → Spend limits** (set monthly spend cap and email usage alerts; optionally set workspace-level limits under **Workspaces**). |
| **Google Gemini / AI Studio** (`AIza...`, `GEMINI_API_KEY`) | Google AI Studio → **API keys** (or Cloud Console → **APIs & Services → Credentials**) → create key, restrict APIs/referrers/IPs, delete old key. | Google Cloud Console → **Billing → Budgets & alerts** (create budget with 50%/90%/100% alerts) + **APIs & Services → Quotas & System Limits** (set per-minute/per-day caps on `generativelanguage.googleapis.com`). |
| **OpenRouter** (`sk-or-v1-...`, `OPENROUTER_API_KEY`) | OpenRouter → **Settings → Keys** → create new key with credit cap → revoke old key. | When creating/editing each key in **Settings → Keys**, set an explicit **Credit limit** (hard cap per key) and disable auto top-up in **Settings → Credits**. |
| **Replicate / Groq / ElevenLabs** | Provider Dashboard → **API Tokens / Keys** → create replacement key → revoke exposed key. | **Billing / Usage Settings** → set monthly spend cap (Replicate: **Billing → Spend limit**; ElevenLabs: disable usage-based overages or set character cap; Groq: **Settings → Limits**). |

## Cloud, Hosting, Maps & Databases

| Provider | Where to Rotate Key | Where to Set Spending Limits & Budget Alerts |
| --- | --- | --- |
| **Google Cloud / Firebase / Maps** (`AIza...`, service account JSON) | Cloud Console → **IAM & Admin → Service Accounts → Keys** (or **APIs & Services → Credentials** for API keys). Restrict browser keys by HTTP referrer + specific APIs only. | **Billing → Budgets & alerts** (alerts at 50%/90%/100% + optional Pub/Sub budget cap) AND **APIs & Services → Quotas** (cap daily requests on Maps/Gemini/Cloud Run). On Cloud Run, set `--max-instances` to cap runaway scaling. |
| **AWS** (`AKIA...`, `AWS_SECRET_ACCESS_KEY`) | **IAM → Users → Security credentials** → deactivate & delete leaked access key; prefer IAM Roles / OIDC over static keys. | **Billing and Cost Management → Budgets → Create a budget** (zero-spend or fixed monthly cost budget + SNS/email alerts) AND enable **AWS Cost Anomaly Detection**. |
| **Supabase** (`SUPABASE_SERVICE_ROLE_KEY`, `sb_secret_...`, DB password) | Supabase Dashboard → **Project Settings → API** (rotate JWT secret / API keys) and **Project Settings → Database** (reset database password). Note: `anon` key is public by design, `service_role` is strictly server-only. | **Organization Settings → Billing → Spend Cap** (keep **Spend Cap ON** on Pro plans so overages stop instead of billing infinitely) + set email billing alerts. |
| **Cloudflare** (`CLOUDFLARE_API_TOKEN`) | Cloudflare Dashboard → **My Profile → API Tokens** → roll or revoke exposed token; scope replacements to minimum zone/account permissions. | **Manage Account → Billing → Notifications** → create **Billing Usage** notification for Workers/R2/D1/Images and set Workers CPU/subrequest limits in `wrangler.toml`. |
| **Vercel / Netlify / Railway / Fly.io** | Project/Account **Settings → Tokens** & **Environment Variables** → revoke leaked token and rotate exposed env secrets. | Vercel: **Team Settings → Billing → Spend Management** (set hard spend limit + auto-pause). Railway: **Account → Billing → Usage Limits** (hard limit + alert). Netlify/Fly: **Billing → Spend notifications / usage caps**. |
| **Neon / PlanetScale / MongoDB Atlas / Upstash** | Database Dashboard → **Roles / Passwords / API Keys** → create new DB user/password, swap `DATABASE_URL`, drop old credential. | Neon: **Project Settings → Compute / Storage limits** (cap max autoscaling CU & active time). Atlas: **Project → Alerts** + disable cluster auto-scale cap. Upstash: **Database → Settings → Budget / Max daily requests**. |

## Payments, Auth, Messaging & VCS

| Provider | Where to Rotate Key | Where to Set Spending Limits & Budget Alerts |
| --- | --- | --- |
| **Stripe** (`sk_live_...`, `rk_live_...`, `whsec_...`) | Stripe Dashboard → **Developers → API keys** → click **Roll key** (supports graceful expiry window) and roll webhook signing secrets under **Developers → Webhooks**. | Stripe does not bill per API call, so protect funds via **Restricted Keys** (`rk_live_`) with minimal scopes, **Radar fraud rules**, and **Settings → Team & security → Payout / Refund alerts**. |
| **Twilio** (`AC...` + Auth Token / `SK...`) | Twilio Console → **Account → API keys & tokens** → create Secondary Auth Token, promote to Primary, delete leaked token (or revoke API key). | **Billing → Triggers** (set low-balance / spend-threshold triggers), disable **Auto Recharge** if unwanted, and enable **Messaging / Voice Geo-Permissions** to block expensive countries. |
| **Resend / SendGrid / Postmark** | Provider Dashboard → **API Keys** → create scoped sending-only key → delete leaked key. | Set daily/monthly sending quotas or disable overage billing in **Settings → Billing / Plan Limits**, and configure bounce/volume spike alerts. |
| **GitHub / GitLab** (`ghp_...`, `github_pat_...`, `glpat-...`) | GitHub → **Settings → Developer settings → Personal access tokens** → revoke exposed token; switch to fine-grained repo-scoped tokens or GitHub Apps. | **Account / Organization Settings → Billing & plans → Budgets and alerts** (set spending limit of `\$0` or fixed cap for Actions minutes & Packages). |
| **App Signing Secrets** (`JWT_SECRET`, `NEXTAUTH_SECRET`, `SESSION_SECRET`) | Generate a fresh 32+ byte random secret (`openssl rand -base64 32`), update the server environment variable, and redeploy (existing sessions will sign out safely). | No external billing; set rate limits on auth/token endpoints in the app or CDN/WAF to prevent abuse. |

## If a Secret Was Committed to Git History

1. **Rotate first** — rewriting Git history does *not* un-leak a secret that was already pushed or cloned.
2. If the repository is private and you also want history scrubbed, instruct the user to run `git filter-repo` (or BFG Repo-Cleaner) locally after backup and force-push all branches/tags, then contact the host if forks/PR caches exist.
