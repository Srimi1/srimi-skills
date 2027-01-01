---
name: cinematic-web
description: Upgrade an existing homepage or landing page solo with continuous, presentation-style 5-act camera-move scroll transitions (camera push, SVG Bézier arc lift, pinned scroll-scrubbed card assembly, book page-turn fan-out, and path-guided magnetic CTA) while preserving all routes, forms, auth, analytics, legal links, live-copy facts, accessibility, and mobile speed.
---
# Cinematic Web

Upgrade an existing homepage, landing page, or product narrative into one continuous camera-move scroll journey—like a polished product film that stays fast, accessible, readable, and fully usable on mobile.

This skill runs **solo** with **zero external apps, paid APIs, hooks, telemetry, or required video generators**.

- **Paste-only chat mode** (ChatGPT, Claude.ai, Gemini web): Follow this `SKILL.md` directly and output code-native HTML/CSS/JS (or framework-matched components) ready to drop into the repo.
- **Agent / sandbox mode** (Antigravity, Codex, Claude Code): Also read the linked `references/` patterns and run `scripts/web_audit.py` (Python 3.10+ stdlib only) to snapshot the baseline and verify preservation, accessibility, resilience, and motion discipline.

## Non-negotiable rules

1. **Inspect before editing.** Inspect the existing codebase and live site (when reachable) first. Record every route, form, auth entry, analytics hook, privacy/terms link, and factual claim.
2. **Source of truth = existing copy.** Never invent users, revenue, placements, partnerships, testimonials, metrics, logos, or results.
3. **Preview branch only.** Create or work on a preview branch (e.g., `preview/cinematic-journey`). **Never deploy to production** without explicit user approval.
4. **Preserve working flows.** Keep every existing route, form, input name, authentication flow, analytics script, privacy/terms link, and interactive product flow intact.
5. **Solo intake.** Ask upfront **only** if both the target page/codebase and the story brief are missing. Otherwise execute end-to-end without mid-run pauses and keep any AI video prompt strictly as an optional appendix.
6. **Code-native first.** Implement the full journey in the project's existing stack using CSS transforms, SVG path drawing, and lightweight scroll progress (`requestAnimationFrame` or an animation library already installed in the repo). Never block initial headline paint on JS or heavy media.

## 5-Phase Solo Workflow

### Phase 1 — Baseline & Preservation Manifest
- Check out a preview branch before modifying files.
- In sandbox mode, snapshot the current HTML/entrypoint:
  ```sh
  python3 scripts/web_audit.py snapshot path/to/index.html -o work/baseline.json
  ```
- Capture before-screenshots on desktop (`1440px`) and mobile (`390px`) whenever a browser preview tool is available.
- Confirm every link, form, legal route (`/privacy`, `/terms`), auth CTA, and numeric fact that must survive unchanged.

### Phase 2 — Map the 5-Act Continuous Story
Tie every section together with **one visual language** and one continuous SVG path line so visitors feel a single uninterrupted journey (for example: *artifact → diagnostic map → report → path library → next action*).

| Act | Transition & Visual Choreography | Motion Rules |
| --- | --- | --- |
| **1. Hero opening** | Start close on a clean real-world artifact (e.g., resume page, spec sheet, brief) with a few real keywords highlighted. Headline flies in word-by-word with a soft stagger. As the visitor scrolls, the camera **pushes into** the artifact (`scale` + `translate3d`) instead of cutting. | `ease-out` word entrance (`900–1200ms`); `ease-in-out` camera push driven by scroll. Keep `h1` real HTML and immediately visible without JS. |
| **2. Artifact → Diagnostic Map** | Highlighted keywords lift off and travel along smooth SVG Bézier arcs to become nodes in a map. Known/existing items stay solid; missing/gap items appear as outlined nodes with a gentle pulse. A single SVG path (`pathLength="1"`) draws itself through the nodes. Supporting text enters only after the visual settles. | Scroll-linked arc interpolation or `900–1400ms` settle; `stroke-dashoffset` path drawing. |
| **3. Map → Sample Output (Pinned Scrub)** | Pin this section inside a reserved-height sticky track (`min-height: 220vh` desktop; shorter or linear on mobile). Scrub forward and backward smoothly with scroll position: the map folds into the central card, chips fly into place in sequence, and the card rises with depth, soft shadow, and subtle 3D tilt that straightens as it lands. | `1:1` scroll-scrubbed via `transform`/`opacity`; zero layout jump (reserved track height). |
| **4. Output → Option / Path Library** | The card turns like a book page (`perspective` + `rotateY`) and opens into fanned path/book cards with stagger, depth parallax, and subtle edge highlight on `:hover` and `:focus-visible`. One continuing SVG path line connects the output into the featured card. | `ease-out` fan-out (`900–1500ms` or scrubbed); keyboard-focusable cards, no hover-only meaning. |
| **5. Library → Final Action** | The path line guides the eye straight to the final call to action. The button gets a restrained magnetic hover (`<= 8px`, pointer devices only) and crisp `:focus-visible` ring. Supporting text arrives from below with opacity, light blur reduction, and short stagger. | No bouncing, spinning, or distracting infinite loops. |

Read [choreography-patterns.md](references/choreography-patterns.md) for copy-pasteable CSS, SVG, and lightweight `requestAnimationFrame` implementations.

### Phase 3 — Accessibility, Resilience & Mobile Rules
- **No-JS & failure resilience:** Gate hidden initial reveal states strictly behind `.js-motion-ready` (added by JS on boot) or `@media (scripting: enabled)`. Every headline, section, link, and CTA must remain fully visible and usable if JS or video fails.
- **Reduced motion:** Provide a calm static version under `@media (prefers-reduced-motion: reduce)` showing final settled cards, complete SVG path (`stroke-dashoffset: 0`), and no parallax/scrub transforms.
- **Real HTML text:** Never bake headlines, labels, or CTAs into images or video. Maintain WCAG AA contrast (`>= 4.5:1` body, `>= 3.0:1` large text), logical heading order (`h1` → `h2` → `h3`), visible keyboard focus rings, and touch targets `>= 44px`.
- **Anti-slop rules:** Avoid generic purple gradients, floating blobs, nested cards (`card` inside `card` inside `card`), tiny grey text (`< 12px`), and repeated fade-up on every element.
- **Mobile simplification (`< 768px`):** Use shorter camera moves, compact or non-sticky linear sections, fewer decorative nodes/particles, comfortable readable text, zero horizontal overflow, and zero hover-only meaning.

### Phase 4 — Code-Native Build & Optional AI Video Appendix
- Build and finish the full **100% code-native** preview first.
- Only include the AI video appendix when a hero video plate would clearly add value (or when requested):
  - Read [video-plate-appendix.md](references/video-plate-appendix.md) for start-frame/end-frame compositions, the ready-to-run **6.5-second one-take camera prompt** (clear headline area, smooth daylight, no people, no PII, no logos, no watermark, no morphing/distorted text), and the progressive `<video muted playsinline preload="none" poster="...">` integration snippet (WebM + MP4 + static fallback; scrub only if smooth on mid-range mobile, otherwise play once in view and pause off-screen).

### Phase 5 — 5-Viewport Audit & Delivery
- Verify layout, overflow, legibility, focus order, and animation smoothness at all five widths:
  - **`360px`, `390px`, `768px`, `1024px`, `1440px`**
  - plus **`prefers-reduced-motion: reduce`**.
- In sandbox mode, run the deterministic parity & accessibility audit:
  ```sh
  python3 scripts/web_audit.py verify path/to/upgraded.html --css path/to/styles.css --baseline work/baseline.json
  ```
- Deliver all six items:
  1. Implemented preview (on a preview branch, never deployed to production without approval)
  2. Before and after screenshots for desktop and mobile (when browser capture is available)
  3. Short list of files changed and effects added
  4. Performance and accessibility check results (including `web_audit.py` summary and 5-viewport checks)
  5. Optional asset prompt(s) awaiting user generation or approval (if applicable)
  6. Confirmation that production was **not** deployed.