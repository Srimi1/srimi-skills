# Step 2: Hacker Review Playbook

Approach the codebase as an external attacker who has a normal user account, DevTools, and `curl`. Check every item below that applies to the app's stack. For every confirmed issue, record: **ID (`HACK-###`)**, **Severity**, **Exact `file:line`**, **Attack Path**, **Non-Breaking Fix**, and **Test Proof** (run after user approval).

## 1. Open Database Tables & Row Level Security (RLS)

- **Look for**:
  - Supabase / Postgres migrations (`supabase/migrations/*.sql`, `schema.sql`) creating tables without `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;` or with permissive policies like `USING (true)` / `WITH CHECK (true)` on user data.
  - Firebase `firestore.rules` / `storage.rules` containing `allow read, write: if true;` or `if request.auth != null;` without checking `resource.data.userId == request.auth.uid`.
  - Direct client DB queries using admin/service-role credentials.
- **Non-breaking fix**: Enable RLS and scope `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies to `auth.uid() = user_id` (or org membership lookup); keep intentionally public catalog tables explicitly read-only (`SELECT` only).
- **Test proof**: Query the table as an unauthenticated client and as User B; assert User A's private rows return `0` rows / `403`, while User A's own reads and writes succeed.

## 2. Broken Access Control & 3. ID Changes in URLs (IDOR / BOLA)

- **Look for**:
  - Handlers fetching by `req.params.id`, `searchParams.get("id")`, or `body.userId` without verifying `record.userId === session.user.id` (or tenant/org membership).
  - Server Actions, tRPC procedures, GraphQL mutations, or REST `PUT`/`PATCH`/`DELETE` routes that skip auth middleware.
  - Sequential numeric IDs or predictable slugs queried without ownership filters.
- **Non-breaking fix**: Derive actor identity strictly from the verified server session (`session.user.id`), never from request parameters, and filter every read/write query by `(id AND owner_id = session.user.id)`.
- **Test proof**: Authenticate as User B and request `GET`/`PATCH`/`DELETE /api/<resource>/<user_a_id>`; assert `403` or `404` and confirm User A's record is unchanged while User A's own request returns `200`.

## 4. Exposed Admin & Debug Pages

- **Look for**:
  - Routes like `/admin`, `/dashboard/admin`, `/internal`, `/debug`, `/api/admin/*`, `/metrics`, `/graphql` playground, or Swagger/OpenAPI docs left open in production.
  - Client-only guards (`if (!user.isAdmin) router.push('/')`) where the underlying API route still responds to direct `curl` requests.
- **Non-breaking fix**: Enforce server-side role checks in middleware AND inside every admin API/action handler; disable debug/playground routes when `NODE_ENV === 'production'`.
- **Test proof**: Request `/admin` and `/api/admin/*` unauthenticated and as a regular user; assert `401`/`403` while an admin session succeeds.

## 5. Missing Rate Limits

- **Look for**:
  - Unthrottled login, signup, magic-link, OTP send/verify, password reset, email/SMS triggers, webhook/form submissions, search/export endpoints, and paid LLM/AI proxy endpoints.
- **Non-breaking fix**: Add sliding-window or token-bucket rate limiting keyed by IP + account identifier (e.g., Upstash Redis, `express-rate-limit`, FastAPI `slowapi`, Cloudflare rate-limiting rules) returning `429 Too Many Requests` with `Retry-After`.
- **Test proof**: Send `N + 1` rapid requests to the protected endpoint in a test; assert the first `N` behave normally and request `N + 1` returns `429`.

## 6. OTP & Password Reset Abuse

- **Look for**:
  - 4–6 digit OTPs with no max-attempt limit (brute-forceable in seconds), no short TTL (should be ≤ 10 min), or not invalidated after first use.
  - Predictable `Math.random()` tokens instead of `crypto.randomBytes` / `secrets.token_urlsafe`.
  - Reset/OTP codes logged to stdout, returned in API JSON, or embedded in referrer-leaking URLs.
  - Host-header poisoning when constructing reset links (`req.headers.host` instead of a configured `APP_URL` env var).
  - Timing or message differences revealing whether an email exists.
- **Non-breaking fix**: Use CSPRNG tokens, store only hashed tokens/OTPs with short expiry + max 5 attempts + single-use deletion, build reset URLs from trusted `APP_URL`, and return uniform responses.
- **Test proof**: Assert (a) repeated wrong OTPs lock out after the cap, (b) reusing a consumed or expired token fails, and (c) unknown emails return the same generic status/body.

## 7. Price, Quota & Role Tampering

- **Look for**:
  - Checkout or order endpoints trusting client-sent `price`, `unitAmount`, `total`, `discount`, `credits`, or `currency`.
  - Profile/update endpoints passing raw `req.body` into `.update(req.body)` or `prisma.user.update({ data: req.body })`, allowing `{ role: "admin", plan: "pro", credits: 999999 }` (mass assignment).
  - Stripe/payment webhooks that skip signature verification (`stripe.webhooks.constructEvent`) or grant entitlements on client redirect `?success=true` instead of verified webhook events.
- **Non-breaking fix**: Look up authoritative prices/plans on the server from DB or Stripe Price IDs; explicitly allowlist writable profile fields with a schema validator (`zod`, `pydantic`); verify webhook signatures using raw request bodies.
- **Test proof**: Submit a tampered `{ price: 1, role: "admin", plan: "enterprise" }` payload; assert server ignores/rejects tampered fields and charges the authoritative server price.

## 8. File Uploads

- **Look for**:
  - Trusting `file.mimetype` or filename extension alone without checking magic bytes.
  - Allowing `.svg`, `.html`, `.htm`, or `.xml` uploads served inline from the app's own origin (stored XSS).
  - Joining user-supplied filenames directly onto disk paths (`path.join(UPLOAD_DIR, file.name)` → `../../` path traversal).
  - Missing file-size limits (memory/disk DoS), private user uploads stored in public-read buckets, or "upload from URL" features vulnerable to SSRF (`http://169.254.169.254/...`).
- **Non-breaking fix**: Enforce byte-size limits, verify magic bytes against an explicit allowlist, generate random UUID filenames (never trust user paths), serve downloads with `Content-Disposition: attachment` + `X-Content-Type-Options: nosniff` (or separate storage domain), and block private IP ranges for URL fetches.
- **Test proof**: Test uploading an oversized file, an `.svg`/`.html` disguised as `.png`, and a `../../evil.txt` filename; assert all are rejected (`400`/`413`/`415`) while a valid image/PDF succeeds.

## 9. SQL, NoSQL & Command Injection

- **Look for**:
  - String concatenation or template literals in SQL (`SELECT ... WHERE email = '${email}'`, `f"SELECT ... {user_id}"`, Prisma `$queryRawUnsafe`, SQLAlchemy `text(f"...")`).
  - Unvalidated objects passed into MongoDB queries (`{ password: { "$ne": "" } }`).
  - User input interpolated into `child_process.exec`, `subprocess(..., shell=True)`, or `os.system`.
- **Non-breaking fix**: Use parameterized queries / prepared statements / ORM query builders exclusively; validate NoSQL inputs as strict primitives (strings/numbers); use `execFile`/`subprocess.run([...], shell=False)` with argument arrays.
- **Test proof**: Send `' OR '1'='1` (or `{"$ne": null}`) to the endpoint/query helper; assert it is treated as literal data and returns no unauthorized rows.

## 10. Cross-Site Scripting (XSS)

- **Look for**:
  - `dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `v-html`, `{@html}`, `bypassSecurityTrustHtml`, Jinja `| safe`, or Django `mark_safe` fed with user or external data.
  - Dynamic `<a href={userUrl}>` or `window.location = userUrl` allowing `javascript:` or `data:` schemes.
- **Non-breaking fix**: Render as plain text whenever possible; when rich HTML/Markdown is required, sanitize with a battle-tested sanitizer (`DOMPurify`, `sanitize-html`, `bleach`) and validate URLs to `https:`/`http:`/`mailto:` only.
- **Test proof**: Render/submit `<img src=x onerror=alert(1)>` and `javascript:alert(1)`; assert script/event handlers are stripped or escaped in the output.

## 11. JWT & Session Cookie Handling

- **Look for**:
  - `jwt.decode()` used for authentication instead of `jwt.verify()`.
  - Missing explicit `algorithms: ['HS256']` / `['RS256']` allowlist (algorithm confusion / `alg: none`).
  - Tokens with no `exp`, weak hardcoded fallback secrets (`process.env.JWT_SECRET || 'dev-secret'`), or missing `iss`/`aud` checks.
  - Auth cookies missing `HttpOnly`, `Secure`, or `SameSite=Lax|Strict`.
- **Non-breaking fix**: Always verify signature + explicit algorithm + `exp` against a required server env secret (fail closed at startup if missing); store session cookies as `HttpOnly; Secure; SameSite=Lax`.
- **Test proof**: Send an unsigned (`alg: none`), tampered-payload, or expired JWT; assert `401` while a valid freshly signed token returns `200`.

## 12. Error Messages Leaking Server Details

- **Look for**:
  - Catch blocks returning `err.stack`, `err.message` from DB drivers (table/column/constraint names), raw upstream API errors, or internal filesystem paths to clients.
  - `DEBUG=True`, `app.debug = True`, Flask/Django/Express default dev error pages, or detailed GraphQL stack traces active in production.
- **Non-breaking fix**: Log full error details (minus secrets/PII) server-side with a request correlation ID, and return a generic `{ error: "Something went wrong", requestId }` JSON payload to clients.
- **Test proof**: Trigger an internal exception in a test; assert the HTTP response contains a generic message with zero stack frames, file paths, or SQL statements.
