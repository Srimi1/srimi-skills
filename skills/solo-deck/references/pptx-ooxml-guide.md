# Editable OOXML PPTX, Morph XML & Spec Schema

`scripts/deck_tool.py` builds 16:9 widescreen `.pptx` archives, live `deck.html`, vector `.pdf` previews, and SVG thumbnail contact sheets from one unified `deck-spec.json` using **only the Python 3.10+ standard library**.

## 1. Unified Coordinate Contract

| Output | Canvas Size | Scale vs. `1920x1080` |
| --- | --- | --- |
| HTML Stage (`deck.html`) | `1920 x 1080` px | `1.0x` |
| PowerPoint (`.pptx`) | `12192000 x 6858000` EMU (`13.333" x 7.5"`) | `1 px = 6350 EMU` (exact) |
| PDF Preview (`.pdf`) | `960 x 540` pt (`13.333" x 7.5"`) | `1 px = 0.5 pt`, `y_pdf = 540 - (y + h) * 0.5` |
| Contact Sheet SVG | `viewBox="0 0 1920 1080"` | `1.0x` |

## 2. `deck-spec.json` Schema

```json
{
  "title": "Project Name Pitch",
  "author": "Presenter Name",
  "company": "Company Name",
  "density": "low",
  "theme": {
    "name": "Swiss Morph Studio",
    "head_font": "Helvetica Neue",
    "body_font": "Calibri",
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "ink": "#0F172A",
    "muted": "#475569",
    "accent": "#0D9488",
    "accent_text": "#0F766E",
    "border": "#CBD5E1"
  },
  "slides": [
    {
      "id": "slide-1",
      "title": "Brand Reveal",
      "bg": "#F8FAFC",
      "notes": "Cue: Hold 2 seconds before advancing to the Title slide.",
      "elements": [
        {
          "type": "shape",
          "shape": "roundRect",
          "morph_id": "!!brand-mark",
          "x": 850, "y": 430, "w": 220, "h": 220,
          "fill": "#0F766E", "stroke": "#0F766E", "stroke_width": 0,
          "text": "M", "font_size": 72, "bold": true, "color": "#FFFFFF", "align": "center"
        }
      ]
    },
    {
      "id": "slide-2",
      "title": "Title Slide",
      "bg": "#F8FAFC",
      "transition": { "type": "morph", "option": "byObject", "duration_ms": 1400 },
      "notes": "Source: User brief. Presenter name marked [TO CONFIRM].",
      "elements": [
        {
          "type": "shape",
          "shape": "roundRect",
          "morph_id": "!!brand-mark",
          "x": 80, "y": 72, "w": 72, "h": 72,
          "fill": "#0F766E", "text": "M", "font_size": 28, "bold": true, "color": "#FFFFFF", "align": "center"
        },
        {
          "type": "text",
          "x": 80, "y": 320, "w": 1200, "h": 110,
          "text": "Acme Ops", "font_size": 68, "bold": true, "color": "#0F172A"
        }
      ]
    }
  ]
}
```

### Supported Element Types

| `type` | Key fields | Notes |
| --- | --- | --- |
| `text` | `x, y, w, h`, `text` or `paragraphs` (list of strings), `font_size` (px on 1920x1080 -> `px * 0.5` pt in PPTX? Wait: **PPTX uses `font_size_pt` directly as `font_size / 2` in 1920x1080 scale!** So `48px` on a `1920x1080` slide = `24pt` on a `13.333" x 7.5"` slide), `bold`, `italic`, `color`, `align` (`left`/`center`/`right`), `valign` (`top`/`middle`/`bottom`), `bullet`, `line_height`, `morph_id` | Editable `<p:sp>` text box |
| `shape` | `shape`: `rect`, `roundRect`, `ellipse`, `fill`, `stroke`, `stroke_width`, optional `text`, `font_size`, `bold`, `color`, `align`, `radius`, `morph_id`, `role` (`"container"`/`"background"`/`"icon"`/`"avatar"`) | Editable `<p:sp>` vector geometry; mark container cards `"role": "container"` so inner text isn't flagged as a collision |
| `line` | `x, y, w, h`, `stroke`, `stroke_width`, `arrow_end` (bool), `dash` (bool), `morph_id` | Editable `<p:cxnSp>` connector |
| `table` | `x, y, w, h`, `headers` (list), `rows` (list of lists), `header_fill`, `header_color`, `row_fill`, `alt_fill`, `font_size`, `color`, `border_color`, `morph_id` | Native editable `<p:graphicFrame>` `<a:tbl>` |
| `chart` | `x, y, w, h`, `chart_type` (`bar`/`line`/`pie`), `title`, `categories` (list), `series` (`[{ "name": "...", "values": [...] }]`), `colors`, `render_as` (`"native"` default or `"morph_shapes"`) | `"native"` writes real editable `ppt/charts/chartN.xml`; `"morph_shapes"` draws editable vector bars that can carry `morph_id` for Morph growth |
| `image` | `x, y, w, h`, `src` (path to `.png`/`.jpg`), `alt`, `morph_id` | Embedded inside `ppt/media/` |

## 3. Native PowerPoint Morph OOXML Rules

- **Destination slide placement:** Store Morph on the slide **being entered** (never Slide 1), right after `</p:clrMapOvr>`:
  ```xml
  <mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">
    <mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" Requires="p159">
      <p:transition xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" spd="med" p14:dur="1500" advClick="1">
        <p159:morph option="byObject"/>
      </p:transition>
    </mc:Choice>
    <mc:Fallback>
      <p:transition spd="med" advClick="1">
        <p:fade/>
      </p:transition>
    </mc:Fallback>
  </mc:AlternateContent>
  ```
- **Effect options:** `byObject` (shapes, pictures, tables, cards), `byWord` (rearranging headlines), `byChar` (single-character motion).
- **Duration:** Keep `p14:dur` between `1200` and `1800` ms.
- **`!!` invariants:** Every `<p:cNvPr id="..." name="!!..."/>` must have a unique integer `id` and a **unique `!!` name per slide**. Objects only pair across consecutive slides when both share the exact `!!` name and compatible XML element type (`sp` <-> `sp`, `pic` <-> `pic`, `tbl` <-> `tbl`).
- **No unfilled placeholders:** Keep `ppt/slideLayouts/slideLayout1.xml` empty so PowerPoint Morph does not abort matching.
- **No `ns0:` prefixes:** Always write explicit prefixed tags (`p:`, `a:`, `r:`, `c:`, `mc:`, `p14:`, `p159:`) and verify every XML part with `ElementTree.fromstring()`.
- **Presentation child order:** `p:sldMasterIdLst`, `p:notesMasterIdLst` (when notes exist), `p:sldIdLst`, `p:sldSz`, `p:notesSz`, `p:defaultTextStyle`.

## 4. Paste-Only ChatGPT Code Interpreter Morph Injector

If only `SKILL.md` was pasted into ChatGPT (without uploading `scripts/`), generate your editable `.pptx` with stdlib or `python-pptx`, name shared shapes starting with `!!`, then run this 18-line stdlib injector on the output `.pptx`:

```python
import re, zipfile

MORPH_XML = (
    '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
    '<mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" Requires="p159">'
    '<p:transition xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" '
    'spd="med" p14:dur="1500" advClick="1"><p159:morph option="byObject"/></p:transition>'
    '</mc:Choice><mc:Fallback><p:transition spd="med" advClick="1"><p:fade/></p:transition>'
    '</mc:Fallback></mc:AlternateContent>'
)

def add_morph(src_pptx, dst_pptx, slide_numbers):
    with zipfile.ZipFile(src_pptx, "r") as zin, zipfile.ZipFile(dst_pptx, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            m = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", item.filename)
            if m and int(m.group(1)) in slide_numbers and b"p159:morph" not in data:
                data = data.replace(b"</p:clrMapOvr>", b"</p:clrMapOvr>" + MORPH_XML.encode("utf-8"), 1)
            zout.writestr(item, data)
```
