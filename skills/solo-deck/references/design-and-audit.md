# Design Systems, Live HTML Stage & Audit Rubric

Use this reference when executing Steps 3–7 of **Mode A** or styling **Mode B** in [`solo-deck`](../SKILL.md).

## 1. Curated Non-Slop Design Archetypes

Never default to white backgrounds with purple-to-blue gradients, rounded-square icon tiles above every heading, or low-contrast `#94A3B8` body text. Pick one cohesive system matching the audience, brand rules, and references.

| Archetype | Background / Surface | Primary Ink / Muted | Single Accent (verified text contrast) | Font Pairing (Web / PowerPoint Safe) | Best For |
| --- | --- | --- | --- | --- | --- |
| **Swiss Morph Studio (Mode B Default)** | `#F8FAFC` / `#FFFFFF` | `#0F172A` (`17.4:1`) / `#475569` (`7.5:1`) | `#0D9488` lines/bars; `#0F766E` small text & white-text fills (`5.4:1`) | `Helvetica Neue` / `Arial` + `Calibri` | Pitch decks, SaaS demos, investor updates, Morph transitions |
| **Warm Editorial Paper** | `#FAF7F2` / `#FFFFFF` | `#1C1917` (`16.8:1`) / `#57534E` (`7.1:1`) | `#B45309` (`4.7:1` on `#FAF7F2`) | `Georgia` (display) + `Arial` (body) | Strategy memos, research briefings, storytelling keynotes |
| **Executive Obsidian** | `#0F172A` / `#1E293B` | `#F8FAFC` (`17.4:1`) / `#CBD5E1` (`11.5:1`) | `#38BDF8` (`8.9:1` on `#0F172A`) | `Arial` Bold (tight tracking) + `Calibri` | Technical demos, developer talks, keynote dark rooms |
| **Civic Slate & Signal** | `#F1F5F9` / `#FFFFFF` | `#111827` (`17.8:1`) / `#374151` (`10.2:1`) | `#1D4ED8` (`6.7:1` on white) | `Trebuchet MS` / `Arial` | Operations reviews, education, finance, policy |

*Check contrast explicitly before committing:*
- Normal text (`< 24px` or `< 18pt` bold on `1920x1080`): **`>= 4.5:1`**
- Large headings (`>= 32px` / `24pt`), KPI numerals, and meaningful graphic boundaries: **`>= 3.0:1`**

### Making 3 Style Previews Genuinely Distinct
When generating `style-previews.html`, vary **all three** of:
1. **Polarity & surface** (e.g., light Swiss grey/white vs. warm editorial paper vs. high-contrast obsidian dark).
2. **Typography voice** (geometric grotesk vs. editorial serif display vs. condensed industrial caps).
3. **Composition** (asymmetric split grid vs. centered typographic poster vs. full-bleed structural band + data rail).

## 2. Type & Spacing Scale (`1920x1080` Canvas)

`1 px` on the HTML stage equals `6350 EMU` in `.pptx` (`12192000 x 6858000` EMU) and `0.5 pt` in PDF (`960 x 540` pt).

| Role | Stage px (`1920x1080`) | PPTX pt | Notes |
| --- | --- | --- | --- |
| Hero display / Logo reveal title | `72–96px` | `36–48pt` | Max 1 line, `1.05` line-height, `-0.02em` tracking |
| Slide headline | `48–56px` | `24–28pt` | Action headline, `<= 10` words, max 2 lines |
| KPI / Section numeral | `64–112px` | `32–56pt` | Use `font-variant-numeric: tabular-nums` |
| Body / Primary card text | `24–30px` | `12–15pt` | Max 14 words/bullet, `1.35` line-height |
| Callout / Caption / Source | `16–20px` | `8–10pt` | Never below `14px` (`7pt` PDF/PPTX) on readable content |
| Safe margin (all 4 sides) | `80px` | `0.55 in` | Keep content within `x: 80..1840`, `y: 80..1000` |
| Grid gutter | `32–48px` | `0.22–0.33 in` | Consistent across consecutive slides |

## 3. Density Modes

| Mode | Best For | Limits per Slide |
| --- | --- | --- |
| **Low density / speaker-led** | Keynotes, investor pitches, live demos | 1 idea, 1 headline, 1 visual, 1–3 short bullets (`<= 65` words total) |
| **High density / reading-first** | Async handouts, board reviews, reports | Structured table or 2x2 / 3-column grid (`<= 110` words total); split into 2 slides if cramped |

## 4. Reference `1920x1080` HTML Stage CSS (Zero Dependencies)

Include these invariants in every standalone HTML deck:

```css
*, *::before, *::after { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; width: 100%; height: 100%;
  background: #0b1120; overflow: hidden;
  font-family: "Helvetica Neue", Arial, sans-serif;
}
.viewport {
  position: relative; width: 100vw; height: 100vh;
  display: grid; place-items: center;
}
.stage {
  position: relative; width: 1920px; height: 1080px;
  transform-origin: center center;
  background: var(--bg, #f8fafc); color: var(--ink, #0f172a);
  overflow: hidden;
}
.slide {
  position: absolute; inset: 0;
  opacity: 0; visibility: hidden; pointer-events: none;
  transition: opacity 420ms ease-out, visibility 420ms ease-out;
}
.slide.active { opacity: 1; visibility: visible; pointer-events: auto; }
.morph-clone {
  position: fixed; pointer-events: none; z-index: 90;
  transform-origin: top left;
  transition: transform 1300ms cubic-bezier(0.42, 0, 0.2, 1),
              opacity 900ms ease-in-out;
}
@media (prefers-reduced-motion: reduce) {
  .slide, .morph-clone { transition: none !important; animation: none !important; }
}
@page { size: 16in 9in; margin: 0; }
@media print {
  html, body { width: 1920px; height: auto; overflow: visible; background: #fff; }
  .viewport { display: block; width: auto; height: auto; }
  .stage { transform: none !important; width: 1920px; height: auto; overflow: visible; }
  .slide {
    position: relative; opacity: 1 !important; visibility: visible !important;
    pointer-events: auto; width: 1920px; height: 1080px;
    break-after: page; page-break-after: always;
  }
  .controls, .notes-drawer, .overview-overlay { display: none !important; }
}
```

*Never negate CSS functions directly (write `calc(-1 * clamp(...))`, never `-clamp(...)`).*

## 5. P0–P3 Visual Critique & Anti-Slop Rubric

| Severity | Check | Pass Criteria |
| --- | --- | --- |
| **P0 (Blocking)** | Overflow / clipping | All text/shape bounds inside `1920x1080`; no clipped lines or off-slide readable copy. |
| **P0 (Blocking)** | Fact & placeholder integrity | All Fact Ledger numbers/quotes preserved; zero invented metrics; zero `Lorem ipsum`, `TBD`, `[insert`; missing facts explicitly `[TO CONFIRM: ...]`. |
| **P0 (Blocking)** | Morph & cut-fallback safety | Every Morph destination slide has `>= 1` unique 1-to-1 `!!` match on the previous slide (`1200–1800ms`), AND every slide is readable as an instant cut. |
| **P1 (Accessibility)** | Contrast & text floor | Body contrast `>= 4.5:1`, large text `>= 3.0:1`, readable body `>= 18px` (`14px` absolute floor for footers/tags). |
| **P1 (Layout)** | Overlap & collisions | Zero unintended overlaps between text boxes (intentional layering inside a card/background shape is allowed). |
| **P2 (Anti-Slop)** | Generic AI tells | Zero purple-blue default gradients, zero nested-card depth `>= 3`, no repeated identical layout 3+ slides in a row, no floating decorative blobs. |
| **P2 (Typography)** | Alignment & rhythm | Shared `80px` safe margin, aligned baselines, tabular numerals on KPIs, `<= 1` accent color per slide. |
| **P3 (Polish)** | Notes & print readiness | Speaker notes include sources/assumptions/cues; `@media print` emits one 16:9 slide per page with UI chrome hidden. |
