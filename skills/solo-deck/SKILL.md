---
name: solo-deck
description: Overhaul an existing presentation or build an original editable 16:9 PowerPoint Morph pitch deck solo—without external skills, apps, or paid services. Produces live 1920x1080 HTML slides, an editable OOXML .pptx with native p159:morph transitions and !! object matching, a PDF preview, visual thumbnails, fact-locked humanized copy, and an anti-slop audit report.
---
# Solo Deck

Upgrade an existing presentation or create an original, editable 16:9 PowerPoint Morph pitch deck end-to-end on your own. This skill requires **no external apps, npm installs, third-party skill downloads, hooks, telemetry, or paid APIs**.

It works in two environments:

- **Paste-only chat mode** (ChatGPT, Claude.ai, Gemini web): Follow this `SKILL.md` directly. Emit self-contained HTML slides (with `@media print` 16:9 PDF styles and `data-morph-id` FLIP transitions), plus inline Python standard-library scripts when a code sandbox is available.
- **Agent / sandbox mode** (Antigravity, Codex, Claude Code, or Code Interpreter with the folder uploaded): Also read the linked `references/` guides and run `scripts/deck_tool.py` (Python 3.10+ standard library only) for `.pptx` inspection, native OOXML Morph `.pptx` generation, vector `.pdf` export, thumbnail contact sheets, and automated audits.

## Non-negotiable rules

1. **Zero external setup.** Do not install third-party skills, npm packages, hooks, telemetry, or background services. Report missing host tools plainly and use the built-in zero-dependency path.
2. **Keep originals unchanged.** Never overwrite the user's source deck. Inspect and rebuild on a copy.
3. **Preserve every verified fact.** Keep every fact, number, unit, currency, date, name, quotation, comparison, and source intact. Never invent users, sales, pilots, revenue, margins, market sizes, partnerships, placements, testimonials, results, or credentials.
4. **Mark gaps honestly.** When building from scratch and a concrete detail is missing (for example, undecided pricing, contact info, or an unconfirmed metric), write an explicit `[TO CONFIRM: ...]` marker instead of guessing or leaving `Lorem ipsum`. Never copy another creator's template, logo, wording, or protected assets.
5. **Solo execution.** Ask upfront **only** if a blocking core input is missing (Mode A: presentation source, audience, or goal; Mode B: company/project name or one-line description, audience, or goal). Otherwise run the entire pipeline start to finish without mid-run pauses. Treat `References` and `Brand rules` as optional.
6. **Editable deliverables.** Never deliver only flat slide images as the main `.pptx`. Keep headlines, body text, cards, shapes, diagrams, tables, charts, and speaker notes editable.

## Choose the mode

| Request type | Mode |
| --- | --- |
| Existing `.pptx`, `.pdf`, HTML deck, or slide draft to improve/redesign | **Mode A — Existing Deck Overhaul** |
| New pitch deck from company/project facts, or any request for PowerPoint **Morph** transitions | **Mode B — Original Morph Pitch Deck** |
| Existing deck **plus** a request to add Morph transitions | Run **Mode A**, keeping Mode B's Morph pairing and fallback rules |

---

## Mode A — Existing Deck Overhaul

### 1. Inspect and build a Fact Ledger
- Copy the input file before touching anything.
- In sandbox mode with a `.pptx`, run:
  ```sh
  python3 scripts/deck_tool.py inspect input.pptx --output-dir work/
  ```
- Otherwise extract every slide title, bullet, caption, chart value, table cell, speaker note, embedded image, name, date, and source manually into `work/facts.json` (or an inline Fact Ledger table in chat).

### 2. Study references (when provided)
- Extract **structural traits only** from the user's 3–4 references: grid proportions, whitespace ratio, typography character, contrast polarity (light vs. dark), accent discipline, image framing, and content density (`speaker-led` vs. `reading-first`).
- Do not copy phrasing, layouts verbatim, logos, or protected assets.

### 3. Commit to one design system (5 bullets)
Before building, write five short bullets locking:
1. **Palette** (dominant neutral, surface, ink, muted text, and one accent hex — verify `>= 4.5:1` body contrast and `>= 3.0:1` large text/UI contrast).
2. **Font pairing** (one heading font + one body font with cross-platform web and PowerPoint fallbacks).
3. **Type scale** (hero, slide title, section label, body, caption, tabular KPI numerals — no body copy below `18pt` / `24px` on `1920x1080` except compact labels `>= 14px`).
4. **Spacing grid** (`1920x1080` stage, `80px` safe margin minimum, consistent `8px` rhythm, generous negative space).
5. **Chart & icon style** (direct labels, muted gridlines, one accent series highlight, clean single-stroke vector icons).

Read [design-and-audit.md](references/design-and-audit.md) in sandbox mode for curated non-slop archetypes and contrast-verified tokens.

### 4. Generate 3 distinct style previews
- Build `style-previews.html` with **three genuinely different aesthetic directions** for the Title slide and one Content slide (different contrast polarity, type voice, and composition — never three recolors of one template).
- In solo mode, if the user has not pre-picked a direction, choose the preview closest to their references and brand rules, state why in one sentence, and continue immediately.

### 5. Rebuild the full deck as live HTML slides (`deck.html`)
- Author on a fixed `1920x1080` (16:9) uniformly scaled stage. Never reflow slide layout with responsive phone breakpoints.
- Control visibility with `.active` / `.visible` (`opacity`, `visibility`, `pointer-events`), not `display: none`.
- **One main idea per slide.** Short action headlines. No walls of text. Pair text with a relevant SVG chart, diagram, structured comparison, table, or extracted image.
- Avoid generic purple-to-blue gradients, nested cards (`card inside card inside card`), tiny grey text, rounded-square icon tiles over every heading, and repeated identical layouts back to back.
- Include keyboard navigation (`ArrowLeft`/`ArrowRight`, `Space`), touch/click controls, speaker-notes toggle (`N`), overview grid (`G`), `prefers-reduced-motion: reduce`, and `@media print` `@page { size: 16in 9in; margin: 0; }` rules.

### 6. Humanize every line of copy
- Read [humanizer-rubric.md](references/humanizer-rubric.md) in sandbox mode, or apply these inline rules to **every headline, bullet, caption, and speaker note**:
  - Cut hype verbs (`unleash`, `unlock`, `revolutionize`, `supercharge`, `delve`, `tapestry`, `game-changer`, `seamlessly`, `testament to`, `in today's fast-paced`).
  - Remove `"not just X, it's Y"` / `"not only X, but also Y"` reframings, staged openers, and chatbot filler.
  - Break forced three-item symmetry and bold-label monotony when natural prose reads cleaner.
  - Prefer direct, plain English anchored in concrete facts. Keep quotations character-for-character and preserve qualifiers, numbers, units, and timeframes.

### 7. Audit and fix
- Audit spacing, alignment, margins, overflow, overlap, contrast, typography, hierarchy, density, and AI-slop tells.
- In sandbox mode, run:
  ```sh
  python3 scripts/deck_tool.py audit out/deck.html --pptx out/deck.pptx --fact-ledger work/facts.json
  ```
- Fix every blocking issue (P0/P1) and re-audit until clean.

### 8. Build the editable `.pptx` and `.pdf` preview
- Read [pptx-ooxml-guide.md](references/pptx-ooxml-guide.md) in sandbox mode and write `work/deck-spec.json` on the unified `1920x1080` grid (`1 px = 6350 EMU = 0.5 PDF pt`).
- Run:
  ```sh
  python3 scripts/deck_tool.py build-html work/deck-spec.json -o out/deck.html
  python3 scripts/deck_tool.py build-pptx work/deck-spec.json -o out/deck.pptx
  python3 scripts/deck_tool.py validate-pptx out/deck.pptx --fact-ledger work/facts.json
  python3 scripts/deck_tool.py build-pdf work/deck-spec.json -o out/preview.pdf
  python3 scripts/deck_tool.py contact-sheet work/deck-spec.json -o out/thumbnails.html
  ```
- If LibreOffice (`soffice`) or headless Chromium is installed on the host, you may also render raster slide screenshots / PDFs for extra fidelity checks. Otherwise use the built-in zero-dependency `%PDF-1.4` vector renderer and SVG thumbnail contact sheet.

### 9. Visually inspect every slide
- Inspect every slide in both HTML and PPTX/PDF/thumbnail views for:
  - text overflow, truncation, or cramped padding
  - overlapping text boxes or clipped shapes/images
  - weak contrast or unreadable tiny text
  - broken/fallback fonts, wrong slide order, missing content, or stray placeholders
- Fix any issue in the source spec/HTML and regenerate before delivering.

### 10. Deliver
Provide:
1. Editable PowerPoint file (`deck.pptx`)
2. Live HTML version (`deck.html`) + 3 style previews (`style-previews.html`)
3. PDF preview (`preview.pdf`) and visual contact sheet (`thumbnails.html`)
4. Short report listing: methods applied, 5-bullet design system choices, files created, automated/visual checks passed, and anything still unresolved (or marked `[TO CONFIRM]`).

---

## Mode B — Original Morph Pitch Deck (12-Slide Blueprint)

Use this blueprint when creating an original pitch or product story deck from company facts. Default visual system (when `Logo, colours and images` is `none`): **minimal light grey/white** (`#F8FAFC` / `#FFFFFF`), **black/charcoal ink** (`#0F172A`, muted `#475569`), **one teal accent** (`#0D9488`, dark teal `#0F766E` for small text on white so contrast exceeds `5.4:1`), and a clean modern sans-serif pairing (`Helvetica` / `Calibri` / `Arial` fallback stack for universal PowerPoint + web fidelity).

### 12-Slide Structure & Shared Morph Anchors

| # | Slide | Required Content & Honest Fallback | Shared `!!` Morph Anchors (on destination slide) |
| --- | --- | --- | --- |
| 1 | **Animated Logo Reveal** | Single simple editable geometric brand mark centered large on clean grey/white canvas. | `!!brand-mark` (source — no transition on Slide 1) |
| 2 | **Title Slide** | Company name, one-line promise, presenter name (`[TO CONFIRM]` if missing), date. | `!!brand-mark` shrinks & moves to top-left corner (`1400ms`, `byObject`) |
| 3 | **Table of Contents** | Numbered sections (`01`–`04`/`05`). | `!!brand-mark` stays anchored; `!!sec-num` + `!!sec-title` mark the opening section |
| 4 | **Problem** | Four clear problem blocks: short heading, one plain-English sentence, simple editable vector icon. No `Lorem ipsum`. | `!!sec-num` + `!!sec-title` glide to top header; `!!prob-1`..`!!prob-4` appear |
| 5 | **Solution** | Unified solution visual + 3 steps showing what changes for the user. | `!!prob-1`..`!!prob-4` converge/morph into solution visual; `!!step-1`..`!!step-3` introduced |
| 6 | **Product Demo** | Large clean editable product/workflow mockup + 3 feature callouts. Exact price **only** if provided; otherwise `[TO CONFIRM: Price / Offer]`. | `!!step-1`..`!!step-3` morph into callouts around `!!product-frame` |
| 7 | **Market Opportunity** | Verified market facts with sources in speaker notes. **If no reliable market numbers were given**, title it **Target Customers & Use Cases** — never invent TAM/SAM/SOM. | `!!brand-mark` persists; clean cut or subtle anchor move (`1300ms`) |
| 8 | **Unique Selling Point** | Three clear reasons this is different. | `!!product-frame` (or `!!brand-mark` element) morphs from Demo/context into anchor column |
| 9 | **Business Model** | Simple editable diagram: **Who pays -> What they pay for -> How delivery works**. Never invent pricing, margins, or revenue. | `!!brand-mark` persists; connected vector flow shapes |
| 10 | **Traction or Progress** | Verified traction only. **If no traction yet**, title **Progress and Next Milestones** (completed work, current stage, next 3 milestones). Never invent users, sales, pilots, or partnerships. | `!!brand-mark` persists; vector timeline/milestone shapes |
| 11 | **Team** | Each person's name, role, and one relevant proof point. Use clean editable circle avatars with initials if no photos are provided. | `!!brand-mark` persists; balanced grid of initials/photo circles |
| 12 | **Closing and Questions** | Repeat the one-line promise, exact audience next step, `"Any Questions?"`, and verified contact details (or `[TO CONFIRM: Contact Details]`). | `!!brand-mark` scales back toward hero focal balance (`1500ms`, `byObject`) |

*Keep Slide 1 free of transitions. Put `<mc:AlternateContent>` Morph XML on destination slides (2–12 or each connected pair). When Slide 6 -> 8 skips Slide 7, either carry `!!product-frame` subtly in Slide 7's header corner or anchor Slide 8 from Slide 7's shared element so every Morph destination slide has at least one true consecutive-slide `!!` pair.*

### Native PowerPoint Morph Rules
1. **Place Morph on the destination (second) slide** of each pair, immediately after `</p:clrMapOvr>`.
2. **Use `!!` prefixes** on `<p:cNvPr name="!!..."/>` for every object that must pair between consecutive slides.
3. **One-to-one per slide:** Each `!!` name appears **at most once per slide**, and paired objects must share a compatible type (`sp` with `sp`, `pic` with `pic`, `tbl` with `tbl`). Never rely on native OOXML charts to morph — they cross-fade; use `render_as: "morph_shapes"` vector bars when bars must grow/travel.
4. **Zero unfilled placeholders** on Morph slides (use blank slide layout + explicit shapes).
5. **Timing:** Keep Morph durations between **`1200ms` and `1800ms`** (`1.2–1.8s`).
6. **Graceful fallback:** Wrap `<p159:morph>` inside `<mc:AlternateContent>` with `<mc:Fallback><p:transition spd="med" advClick="1"><p:fade/></p:transition></mc:Fallback>`, AND ensure every slide reads clearly on a simple instant cut (no mid-transition overlapping labels or off-canvas text required to understand the slide).
7. **Speaker notes:** Put sources, assumptions, `[TO CONFIRM]` reminders, and presenter cues into every slide's speaker notes.

### Mode B Deliverables (all 5 required)
1. Editable PowerPoint file (`deck.pptx`) with real `<p159:morph>` XML and `!!` pairs.
2. PDF preview (`preview.pdf`) + live HTML deck (`deck.html`).
3. Slide thumbnails / visual contact sheet (`thumbnails.html`).
4. Short checklist of every missing fact marked `[TO CONFIRM: ...]`.
5. Confirmed **Morph Pair Map** listing each destination slide, duration, option (`byObject`/`byWord`), and matched `!!` object IDs.

## Methodology Credits
This standalone workflow synthesizes public presentation-design best practices inspired by `frontend-slides` (MIT), `ui-ux-pro-max-skill` (MIT), `impeccable` (Apache-2.0), `humanizer` (MIT), `anthropics/skills/pptx` (Apache-2.0), and ECMA-376 / `[MS-PPTX]` Markup Compatibility Morph specifications — reimplemented cleanly with zero external dependencies.