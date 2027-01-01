# Performance Optimization & Measurement Playbook

## 1. Measure Before & After
Always capture a concrete baseline before optimizing:
- **JS bundles**: `ls -lh dist/assets/*.js` or framework build stats (`next build`).
- **Core Web Vitals**: LCP (< 2.5s), INP (< 200ms), CLS (< 0.1) via Lighthouse / Chrome DevTools.
- **Database**: `EXPLAIN ANALYZE <query>` (compare Seq Scan vs Index Scan and execution ms).
- **API latency**: `p50` / `p95` response time over repeated requests.

## 2. High-Impact Fix Recipes
- **Waterfalls**: replace sequential independent `await`s with `Promise.all([...])` (JS) or `asyncio.gather(...)` (Python).
- **Heavy/duplicate deps & wildcard imports**: swap `moment` → `dayjs`/`date-fns`, use named imports, lazy-load heavy routes/charts (`React.lazy` / dynamic `import()`).
- **N+1 & missing indexes**: batch queries with `IN` / `JOIN` / `findMany`, and add `CREATE INDEX` on foreign-key (`*_id`) and `WHERE`/`ORDER BY` columns.
- **Blocking sync I/O**: replace `readFileSync`/`execSync` in request handlers with async equivalents; replace `time.sleep` inside `async def` with `await asyncio.sleep`.
- **Memory leaks**: pair every `addEventListener`/`setInterval` with cleanup on unmount/dispose, and bound module-level caches with an LRU max size + TTL.
- **Images**: serve WebP/AVIF with explicit `width`/`height` (prevents CLS) and `loading="lazy"` below the fold.
