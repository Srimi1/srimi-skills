"""Zero-dependency HTML live deck, %PDF-1.4 vector preview, and thumbnail contact sheet exporters."""

from __future__ import annotations

import html
import json
import math
from pathlib import Path
import re

from pptx_ooxml import CANVAS_H_PX, CANVAS_W_PX, DEFAULT_THEME, TO_CONFIRM_RE, expand_morph_chart_shapes

PDF_W_PT = 960.0
PDF_H_PT = 540.0
PX_TO_PT = 0.5


def _hex_rgb(color: str | None, fallback: tuple[float, float, float] = (0.06, 0.09, 0.16)) -> tuple[float, float, float]:
    if not color or color in ("none", "transparent"):
        return fallback
    val = str(color).strip().lstrip("#")
    if len(val) == 3:
        val = "".join(ch * 2 for ch in val)
    if re.fullmatch(r"[0-9A-Fa-f]{6}", val):
        return (int(val[0:2], 16) / 255.0, int(val[2:4], 16) / 255.0, int(val[4:6], 16) / 255.0)
    return fallback


def _pdf_escape(text: str) -> str:
    safe = (
        text.replace("\u2014", "--")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "*")
        .replace("\u2192", "->")
    )
    safe = safe.encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_width_pt: float, font_pt: float) -> list[str]:
    avg_char = max(2.2, font_pt * 0.52)
    max_chars = max(8, int(max_width_pt / avg_char))
    out: list[str] = []
    for raw_line in text.splitlines() or [""]:
        words = raw_line.split()
        if not words:
            out.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            if len(cur) + 1 + len(w) <= max_chars:
                cur += " " + w
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out


def _pdf_ellipse_ops(cx: float, cy: float, rx: float, ry: float) -> str:
    k = 0.5522847498
    kx, ky = rx * k, ry * k
    return (
        f"{cx + rx:.2f} {cy:.2f} m "
        f"{cx + rx:.2f} {cy + ky:.2f} {cx + kx:.2f} {cy + ry:.2f} {cx:.2f} {cy + ry:.2f} c "
        f"{cx - kx:.2f} {cy + ry:.2f} {cx - rx:.2f} {cy + ky:.2f} {cx - rx:.2f} {cy:.2f} c "
        f"{cx - rx:.2f} {cy - ky:.2f} {cx - kx:.2f} {cy - ry:.2f} {cx:.2f} {cy - ry:.2f} c "
        f"{cx + kx:.2f} {cy - ry:.2f} {cx + rx:.2f} {cy - ky:.2f} {cx + rx:.2f} {cy:.2f} c"
    )


def _pdf_round_rect_ops(x: float, y: float, w: float, h: float, r: float) -> str:
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    if r <= 0.5:
        return f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re"
    k = r * 0.5522847498
    return (
        f"{x + r:.2f} {y:.2f} m "
        f"{x + w - r:.2f} {y:.2f} l "
        f"{x + w - r + k:.2f} {y:.2f} {x + w:.2f} {y + r - k:.2f} {x + w:.2f} {y + r:.2f} c "
        f"{x + w:.2f} {y + h - r:.2f} l "
        f"{x + w:.2f} {y + h - r + k:.2f} {x + w - r + k:.2f} {y + h:.2f} {x + w - r:.2f} {y + h:.2f} c "
        f"{x + r:.2f} {y + h:.2f} l "
        f"{x + r - k:.2f} {y + h:.2f} {x:.2f} {y + h - r + k:.2f} {x:.2f} {y + h - r:.2f} c "
        f"{x:.2f} {y + r:.2f} l "
        f"{x:.2f} {y + r - k:.2f} {x + r - k:.2f} {y:.2f} {x + r:.2f} {y:.2f} c"
    )


def _render_pdf_text_block(ops: list[str], el: dict, theme: dict, box_x: float, box_y: float, box_w: float, box_h: float, is_shape: bool = False) -> None:
    paras = el.get("paragraphs")
    if paras is None:
        raw = el.get("text", "")
        paras = str(raw).splitlines() if raw != "" else []
    if not paras:
        return
    font_pt = max(6.0, float(el.get("font_size", 26)) * PX_TO_PT)
    font_key = "/F2" if el.get("bold") else "/F1"
    r, g, b = _hex_rgb(el.get("color") or theme.get("ink"), (0.06, 0.09, 0.16))
    pad_x = 7.0 if is_shape else 0.0
    usable_w = max(12.0, box_w - pad_x * 2)
    lines: list[str] = []
    for p in paras:
        prefix = "* " if el.get("bullet") else ""
        lines.extend(_wrap_text(prefix + str(p), usable_w, font_pt))
    lh = font_pt * float(el.get("line_height", 1.25))
    total_h = len(lines) * lh
    valign = (el.get("valign") or ("middle" if is_shape else "top")).lower()
    if valign in ("middle", "center"):
        cur_y = box_y + box_h - max(0.0, (box_h - total_h) / 2.0) - font_pt * 0.85
    elif valign == "bottom":
        cur_y = box_y + total_h - font_pt * 0.85
    else:
        cur_y = box_y + box_h - font_pt * 0.95
    align = (el.get("align") or ("center" if is_shape else "left")).lower()
    ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
    for line in lines:
        est_w = len(line) * font_pt * 0.50
        if align == "center":
            tx = box_x + max(pad_x, (box_w - est_w) / 2.0)
        elif align == "right":
            tx = box_x + max(pad_x, box_w - pad_x - est_w)
        else:
            tx = box_x + pad_x
        ops.append(f"BT {font_key} {font_pt:.2f} Tf 1 0 0 1 {tx:.2f} {cur_y:.2f} Tm ({_pdf_escape(line)}) Tj ET")
        cur_y -= lh


def build_pdf_preview(spec: dict, output_path: Path) -> dict:
    """Write a standalone 960x540 pt (16:9) vector %PDF-1.4 preview using Python stdlib."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    theme = {**DEFAULT_THEME, **(spec.get("theme") or {})}
    slides = spec.get("slides") or []

    streams: list[bytes] = []
    for slide in slides:
        ops: list[str] = []
        br, bg, bb = _hex_rgb(slide.get("bg") or theme.get("bg"), (0.97, 0.98, 0.99))
        ops.append(f"{br:.3f} {bg:.3f} {bb:.3f} rg 0 0 {PDF_W_PT:.2f} {PDF_H_PT:.2f} re f")

        expanded: list[dict] = []
        for raw_el in slide.get("elements") or []:
            if raw_el.get("type") == "chart" and raw_el.get("render_as") == "morph_shapes":
                expanded.extend(expand_morph_chart_shapes(raw_el, theme))
            else:
                expanded.append(raw_el)

        for el in expanded:
            etype = el.get("type", "shape")
            px, py = float(el.get("x", 0)), float(el.get("y", 0))
            pw, ph = float(el.get("w", 100)), float(el.get("h", 60))
            bx = px * PX_TO_PT
            by = PDF_H_PT - (py + ph) * PX_TO_PT
            bw, bh = pw * PX_TO_PT, ph * PX_TO_PT

            if etype in ("shape", "card"):
                fill = el.get("fill")
                stroke = el.get("stroke")
                sw = max(0.0, float(el.get("stroke_width", 0 if not stroke else 1.5)) * PX_TO_PT)
                geom = el.get("shape", "roundRect" if etype == "card" or el.get("radius") else "rect")
                if geom == "ellipse":
                    path = _pdf_ellipse_ops(bx + bw / 2.0, by + bh / 2.0, bw / 2.0, bh / 2.0)
                else:
                    rad = float(el.get("radius", 12 if etype == "card" else 0)) * PX_TO_PT
                    path = _pdf_round_rect_ops(bx, by, bw, bh, rad)
                has_fill = fill not in (None, "none", "transparent")
                has_stroke = bool(stroke) and stroke != "none" and sw > 0
                if has_fill:
                    r, g, b = _hex_rgb(fill, (1.0, 1.0, 1.0))
                    ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
                if has_stroke:
                    r, g, b = _hex_rgb(stroke, (0.8, 0.84, 0.88))
                    ops.append(f"{r:.3f} {g:.3f} {b:.3f} RG {sw:.2f} w")
                if has_fill and has_stroke:
                    ops.append(f"{path} B")
                elif has_fill:
                    ops.append(f"{path} f")
                elif has_stroke:
                    ops.append(f"{path} S")
                _render_pdf_text_block(ops, el, theme, bx, by, bw, bh, is_shape=True)
            elif etype == "text":
                _render_pdf_text_block(ops, el, theme, bx, by, bw, bh, is_shape=False)
            elif etype == "line":
                r, g, b = _hex_rgb(el.get("stroke") or theme.get("accent"), (0.05, 0.58, 0.53))
                sw = max(0.75, float(el.get("stroke_width", 2.0)) * PX_TO_PT)
                x1, y1 = px * PX_TO_PT, PDF_H_PT - py * PX_TO_PT
                x2, y2 = (px + pw) * PX_TO_PT, PDF_H_PT - (py + ph) * PX_TO_PT
                ops.append(f"{r:.3f} {g:.3f} {b:.3f} RG {sw:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")
            elif etype == "table":
                headers = el.get("headers", [])
                rows = el.get("rows", [])
                cols = max([len(headers)] + [len(r) for r in rows] + [1])
                total_r = max(1, (1 if headers else 0) + len(rows))
                cw, rh = bw / cols, bh / total_r
                all_rows = ([headers] if headers else []) + rows
                for ridx, row in enumerate(all_rows):
                    ry = by + bh - (ridx + 1) * rh
                    is_hdr = bool(headers) and ridx == 0
                    bg_c = el.get("header_fill", theme.get("ink")) if is_hdr else (el.get("alt_fill", "#F1F5F9") if ridx % 2 == 0 else el.get("row_fill", "#FFFFFF"))
                    fg_c = el.get("header_color", "#FFFFFF") if is_hdr else el.get("color", theme.get("ink"))
                    rr, rg, rb = _hex_rgb(bg_c)
                    sr, sg, sb = _hex_rgb(el.get("border_color", theme.get("border")))
                    for cidx in range(cols):
                        cx = bx + cidx * cw
                        ops.append(f"{rr:.3f} {rg:.3f} {rb:.3f} rg {sr:.3f} {sg:.3f} {sb:.3f} RG 0.5 w {cx:.2f} {ry:.2f} {cw:.2f} {rh:.2f} re B")
                        val = str(row[cidx]) if cidx < len(row) else ""
                        _render_pdf_text_block(ops, {"text": val, "font_size": el.get("font_size", 19), "bold": is_hdr, "color": fg_c, "align": "left", "valign": "middle"}, theme, cx, ry, cw, rh, is_shape=True)
            elif etype == "chart":
                # Render clean vector bars for PDF preview
                for sub_el in expand_morph_chart_shapes(el, theme):
                    spx, spy = float(sub_el.get("x", 0)), float(sub_el.get("y", 0))
                    spw, sph = float(sub_el.get("w", 40)), float(sub_el.get("h", 40))
                    sbx, sby = spx * PX_TO_PT, PDF_H_PT - (spy + sph) * PX_TO_PT
                    sbw, sbh = spw * PX_TO_PT, sph * PX_TO_PT
                    if sub_el["type"] == "shape":
                        rr, rg, rb = _hex_rgb(sub_el.get("fill", theme.get("accent")))
                        ops.append(f"{rr:.3f} {rg:.3f} {rb:.3f} rg {sbx:.2f} {sby:.2f} {sbw:.2f} {sbh:.2f} re f")
                    elif sub_el["type"] == "line":
                        rr, rg, rb = _hex_rgb(sub_el.get("stroke", theme.get("border")))
                        ops.append(f"{rr:.3f} {rg:.3f} {rb:.3f} RG 1 w {sbx:.2f} {sby:.2f} m {sbx + sbw:.2f} {sby:.2f} l S")
                    else:
                        _render_pdf_text_block(ops, sub_el, theme, sbx, sby, sbw, sbh, is_shape=False)
            elif etype == "image":
                sr, sg, sb = _hex_rgb(theme.get("border"))
                ops.append(f"0.95 0.96 0.97 rg {sr:.3f} {sg:.3f} {sb:.3f} RG 1 w {bx:.2f} {by:.2f} {bw:.2f} {bh:.2f} re B")
                _render_pdf_text_block(ops, {"text": el.get("alt") or "Image", "font_size": 18, "color": theme.get("muted"), "align": "center", "valign": "middle"}, theme, bx, by, bw, bh, is_shape=True)

        streams.append("\n".join(ops).encode("latin-1"))

    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
    page_obj_ids = [5 + i * 2 for i in range(len(streams))]
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [ {kids} ] /Count {len(streams)} >>".encode("latin-1"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    for i, stream in enumerate(streams):
        content_id = 6 + i * 2
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PDF_W_PT:.0f} {PDF_H_PT:.0f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>".encode("latin-1")
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj_id, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{obj_id} 0 obj\n".encode("latin-1"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    output_path.write_bytes(bytes(pdf))
    return {"pdf": str(output_path.resolve()), "pages": len(streams), "bytes": len(pdf)}


def _svg_element(el: dict, theme: dict, show_boxes: bool = False) -> str:
    etype = el.get("type", "shape")
    x, y, w, h = float(el.get("x", 0)), float(el.get("y", 0)), float(el.get("w", 100)), float(el.get("h", 60))
    box_overlay = (
        f'<rect x="{x}" y="{y}" width="{max(1, w)}" height="{max(1, h)}" fill="none" stroke="#EF4444" stroke-dasharray="6 4" stroke-width="2" class="qa-box"/>'
        if show_boxes else ""
    )
    if etype in ("shape", "card"):
        geom = el.get("shape", "roundRect" if etype == "card" or el.get("radius") else "rect")
        fill = "none" if el.get("fill") in (None, "none", "transparent") else str(el.get("fill", "#FFFFFF"))
        stroke = "none" if el.get("stroke") in (None, "none", "transparent") else str(el.get("stroke", "none"))
        sw = float(el.get("stroke_width", 0 if stroke == "none" else 1.5))
        if geom == "ellipse":
            prim = f'<ellipse cx="{x + w / 2:.1f}" cy="{y + h / 2:.1f}" rx="{w / 2:.1f}" ry="{h / 2:.1f}" fill="{html.escape(fill)}" stroke="{html.escape(stroke)}" stroke-width="{sw}"/>'
        else:
            rx = float(el.get("radius", 12 if etype == "card" else 0))
            prim = f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{html.escape(fill)}" stroke="{html.escape(stroke)}" stroke-width="{sw}"/>'
        txt = str(el.get("text") or "")
        tx_xml = ""
        if txt:
            fs = float(el.get("font_size", 24))
            fw = "700" if el.get("bold") else "400"
            clr = html.escape(str(el.get("color") or theme.get("ink", "#0F172A")))
            tx_xml = (
                f'<text x="{x + w / 2:.1f}" y="{y + h / 2 + fs * 0.34:.1f}" text-anchor="middle" '
                f'font-size="{fs:.1f}" font-weight="{fw}" fill="{clr}">{html.escape(txt)}</text>'
            )
        return prim + tx_xml + box_overlay
    if etype == "text":
        paras = el.get("paragraphs")
        if paras is None:
            raw = el.get("text", "")
            paras = str(raw).splitlines() if raw != "" else []
        fs = float(el.get("font_size", 26))
        lh = fs * float(el.get("line_height", 1.25))
        fw = "700" if el.get("bold") else "400"
        clr = html.escape(str(el.get("color") or theme.get("ink", "#0F172A")))
        align = (el.get("align") or "left").lower()
        anchor = {"center": "middle", "right": "end"}.get(align, "start")
        tx = x + w / 2 if align == "center" else (x + w if align == "right" else x)
        tspans = []
        cy = y + fs
        for p in paras:
            prefix = "• " if el.get("bullet") else ""
            for line in _wrap_text(prefix + str(p), max(30.0, w * 0.56), fs * 0.52):
                tspans.append(f'<text x="{tx:.1f}" y="{cy:.1f}" text-anchor="{anchor}" font-size="{fs:.1f}" font-weight="{fw}" fill="{clr}">{html.escape(line)}</text>')
                cy += lh
        return "".join(tspans) + box_overlay
    if etype == "line":
        stroke = html.escape(str(el.get("stroke") or theme.get("accent", "#0D9488")))
        sw = float(el.get("stroke_width", 2.5))
        return f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + w:.1f}" y2="{y + h:.1f}" stroke="{stroke}" stroke-width="{sw}"/>'
    if etype == "table":
        headers = el.get("headers", [])
        rows = el.get("rows", [])
        cols = max([len(headers)] + [len(r) for r in rows] + [1])
        total_r = max(1, (1 if headers else 0) + len(rows))
        cw, rh = w / cols, h / total_r
        parts = []
        for ridx, row in enumerate(([headers] if headers else []) + rows):
            is_hdr = bool(headers) and ridx == 0
            bg = el.get("header_fill", theme.get("ink")) if is_hdr else (el.get("alt_fill", "#F1F5F9") if ridx % 2 == 0 else el.get("row_fill", "#FFFFFF"))
            fg = el.get("header_color", "#FFFFFF") if is_hdr else el.get("color", theme.get("ink"))
            for cidx in range(cols):
                val = str(row[cidx]) if cidx < len(row) else ""
                parts.append(f'<rect x="{x + cidx * cw:.1f}" y="{y + ridx * rh:.1f}" width="{cw:.1f}" height="{rh:.1f}" fill="{html.escape(str(bg))}" stroke="{html.escape(str(theme.get("border", "#CBD5E1")))}"/>')
                parts.append(f'<text x="{x + cidx * cw + 14:.1f}" y="{y + ridx * rh + rh / 2 + 7:.1f}" font-size="18" font-weight="{"700" if is_hdr else "400"}" fill="{html.escape(str(fg))}">{html.escape(val)}</text>')
        return "".join(parts) + box_overlay
    if etype == "chart":
        return "".join(_svg_element(s, theme, False) for s in expand_morph_chart_shapes(el, theme)) + box_overlay
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#E2E8F0" stroke="#94A3B8"/>' + box_overlay


def build_contact_sheet(spec: dict, output_path: Path) -> dict:
    """Write an offline HTML/SVG thumbnail contact sheet with Morph and [TO CONFIRM] indicators."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    theme = {**DEFAULT_THEME, **(spec.get("theme") or {})}
    slides = spec.get("slides") or []
    cards = []
    total_to_confirm = 0
    for idx, slide in enumerate(slides, start=1):
        bg = html.escape(str(slide.get("bg") or theme.get("bg", "#F8FAFC")))
        expanded = []
        morph_ids = []
        confirm_hits = []
        for raw_el in slide.get("elements") or []:
            if raw_el.get("morph_id"):
                morph_ids.append(str(raw_el["morph_id"]))
            for key in ("text",):
                if raw_el.get(key):
                    confirm_hits.extend(m.group(0) for m in TO_CONFIRM_RE.finditer(str(raw_el[key])))
            for p in raw_el.get("paragraphs") or []:
                confirm_hits.extend(m.group(0) for m in TO_CONFIRM_RE.finditer(str(p)))
            if raw_el.get("type") == "chart" and raw_el.get("render_as") == "morph_shapes":
                expanded.extend(expand_morph_chart_shapes(raw_el, theme))
            else:
                expanded.append(raw_el)
        if slide.get("notes"):
            confirm_hits.extend(m.group(0) for m in TO_CONFIRM_RE.finditer(str(slide["notes"])))
        total_to_confirm += len(confirm_hits)

        svg_body = "".join(_svg_element(el, theme, show_boxes=True) for el in expanded)
        trans = slide.get("transition") or {}
        morph_badge = (
            f'<span class="badge morph">Morph {int(trans.get("duration_ms", 1500))}ms</span>'
            if trans.get("type") == "morph" and idx > 1 else ""
        )
        confirm_badge = (
            f'<span class="badge warn">{len(confirm_hits)} TO CONFIRM</span>'
            if confirm_hits else ""
        )
        m_list = html.escape(", ".join(sorted(set(morph_ids))) or "None")
        cards.append(
            f'<article class="thumb">'
            f'<svg viewBox="0 0 {CANVAS_W_PX} {CANVAS_H_PX}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Slide {idx}: {html.escape(str(slide.get("title", "")))}">'
            f'<rect width="{CANVAS_W_PX}" height="{CANVAS_H_PX}" fill="{bg}"/>'
            f'{svg_body}'
            f'<rect x="80" y="80" width="{CANVAS_W_PX - 160}" height="{CANVAS_H_PX - 160}" fill="none" stroke="#0D9488" stroke-width="4" stroke-dasharray="16 12" class="safe-guide"/>'
            f'</svg>'
            f'<div class="meta"><strong>{idx:02d} · {html.escape(str(slide.get("title", "Slide")))}</strong> {morph_badge} {confirm_badge}'
            f'<div class="ids">Shared IDs: {m_list}</div></div></article>'
        )

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(str(spec.get("title", "Deck")))} — Slide Thumbnails</title>
<style>
  body {{ margin:0; padding:24px; background:#0F172A; color:#F8FAFC; font-family:"Helvetica Neue",Arial,sans-serif; }}
  header {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:16px; margin-bottom:20px; }}
  h1 {{ margin:0; font-size:20px; }}
  .controls button {{ background:#1E293B; color:#F8FAFC; border:1px solid #334155; border-radius:6px; padding:8px 14px; cursor:pointer; font-size:14px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(360px,1fr)); gap:18px; }}
  .thumb {{ background:#1E293B; border:1px solid #334155; border-radius:8px; overflow:hidden; }}
  .thumb svg {{ display:block; width:100%; height:auto; }}
  .meta {{ padding:10px 12px; font-size:13px; line-height:1.4; }}
  .ids {{ color:#CBD5E1; font-size:12px; margin-top:4px; word-break:break-word; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; margin-left:6px; }}
  .badge.morph {{ background:#0F766E; color:#FFFFFF; }}
  .badge.warn {{ background:#B45309; color:#FFFFFF; }}
  body:not(.show-boxes) .qa-box {{ display:none; }}
  body:not(.show-guides) .safe-guide {{ display:none; }}
</style>
</head>
<body class="show-guides">
<header>
  <h1>{html.escape(str(spec.get("title", "Deck")))} — {len(slides)} Slides ({total_to_confirm} [TO CONFIRM] markers)</h1>
  <div class="controls">
    <button type="button" onclick="document.body.classList.toggle('show-guides')">Toggle 80px Safe Guides</button>
    <button type="button" onclick="document.body.classList.toggle('show-boxes')">Toggle Element Boxes</button>
  </div>
</header>
<main class="grid">{''.join(cards)}</main>
</body>
</html>"""
    output_path.write_text(page, encoding="utf-8")
    return {"contact_sheet": str(output_path.resolve()), "slides": len(slides), "to_confirm_count": total_to_confirm}


def _html_element(el: dict, theme: dict) -> str:
    etype = el.get("type", "shape")
    x, y, w, h = float(el.get("x", 0)), float(el.get("y", 0)), float(el.get("w", 100)), float(el.get("h", 60))
    morph_attr = f' data-morph-id="{html.escape(str(el["morph_id"]))}"' if el.get("morph_id") else ""
    base = f"position:absolute;left:{x:.1f}px;top:{y:.1f}px;width:{w:.1f}px;height:{h:.1f}px;"

    if etype == "text":
        paras = el.get("paragraphs")
        if paras is None:
            raw = el.get("text", "")
            paras = str(raw).splitlines() if raw != "" else []
        fs = float(el.get("font_size", 26))
        fw = "700" if el.get("bold") else "400"
        fst = "italic" if el.get("italic") else "normal"
        lh = float(el.get("line_height", 1.25))
        align = (el.get("align") or "left").lower()
        clr = html.escape(str(el.get("color") or theme.get("ink", "#0F172A")))
        ff = html.escape(str(el.get("font_face") or (theme.get("head_font") if el.get("bold") else theme.get("body_font"))))
        if el.get("bullet"):
            inner = "<ul style='margin:0;padding-left:28px;'>" + "".join(f"<li>{html.escape(str(p))}</li>" for p in paras) + "</ul>"
        else:
            inner = "".join(f"<p style='margin:0 0 8px 0;'>{html.escape(str(p))}</p>" for p in paras)
        return (
            f'<div class="el-text"{morph_attr} style="{base}font-family:\'{ff}\',Arial,sans-serif;'
            f'font-size:{fs:.1f}px;font-weight:{fw};font-style:{fst};line-height:{lh};'
            f'text-align:{align};color:{clr};font-variant-numeric:tabular-nums;">{inner}</div>'
        )
    if etype in ("shape", "card"):
        geom = el.get("shape", "roundRect" if etype == "card" or el.get("radius") else "rect")
        fill = "transparent" if el.get("fill") in (None, "none", "transparent") else html.escape(str(el.get("fill", "#FFFFFF")))
        stroke = el.get("stroke")
        sw = float(el.get("stroke_width", 0 if not stroke else 1.5))
        border_css = f"border:{sw:.1f}px {'dashed' if el.get('dash') else 'solid'} {html.escape(str(stroke))};" if stroke and stroke != "none" and sw > 0 else ""
        rad = "50%" if geom == "ellipse" else f"{float(el.get('radius', 12 if etype == 'card' else 0)):.1f}px"
        txt = html.escape(str(el.get("text") or ""))
        fs = float(el.get("font_size", 24))
        fw = "700" if el.get("bold") else "400"
        clr = html.escape(str(el.get("color") or theme.get("ink", "#0F172A")))
        role_cls = "card" if etype == "card" else "shape"
        return (
            f'<div class="el-{role_cls}"{morph_attr} style="{base}background:{fill};{border_css}border-radius:{rad};'
            f'display:flex;align-items:center;justify-content:center;text-align:center;padding:8px;'
            f'font-size:{fs:.1f}px;font-weight:{fw};color:{clr};">{txt}</div>'
        )
    if etype == "line":
        stroke = html.escape(str(el.get("stroke") or theme.get("accent", "#0D9488")))
        sw = float(el.get("stroke_width", 2.5))
        length = math.hypot(w, h)
        angle = math.degrees(math.atan2(h, w))
        return (
            f'<div class="el-line"{morph_attr} style="position:absolute;left:{x:.1f}px;top:{y:.1f}px;'
            f'width:{max(2.0, length):.1f}px;height:{sw:.1f}px;background:{stroke};'
            f'transform-origin:0 50%;transform:rotate({angle:.2f}deg);"></div>'
        )
    if etype == "table":
        headers = el.get("headers", [])
        rows = el.get("rows", [])
        hf = html.escape(str(el.get("header_fill", theme.get("ink"))))
        hc = html.escape(str(el.get("header_color", "#FFFFFF")))
        bd = html.escape(str(el.get("border_color", theme.get("border"))))
        thead = "<thead><tr>" + "".join(
            f"<th style='background:{hf};color:{hc};padding:12px 16px;text-align:left;border:1px solid {bd};'>{html.escape(str(c))}</th>"
            for c in headers
        ) + "</tr></thead>" if headers else ""
        tbody = "<tbody>" + "".join(
            "<tr>" + "".join(
                f"<td style='background:{html.escape(str(el.get('alt_fill', '#F1F5F9') if ri % 2 else el.get('row_fill', '#FFFFFF')))};color:{html.escape(str(el.get('color', theme.get('ink'))))};padding:12px 16px;border:1px solid {bd};'>{html.escape(str(c))}</td>"
                for c in row
            ) + "</tr>"
            for ri, row in enumerate(rows)
        ) + "</tbody>"
        return f'<table{morph_attr} style="{base}border-collapse:collapse;font-size:{float(el.get("font_size", 20)):.1f}px;">{thead}{tbody}</table>'
    if etype == "chart":
        return f'<svg{morph_attr} viewBox="{x:.1f} {y:.1f} {w:.1f} {h:.1f}" style="{base}">' + "".join(
            _svg_element(s, theme, False) for s in expand_morph_chart_shapes(el, theme)
        ) + "</svg>"
    alt = html.escape(str(el.get("alt") or "Image"))
    return f'<div{morph_attr} style="{base}background:#E2E8F0;display:grid;place-items:center;color:#475569;font-size:20px;">{alt}</div>'


def build_html_deck(spec: dict, output_path: Path) -> dict:
    """Write a self-contained 1920x1080 live HTML slide deck with FLIP Morph and print CSS."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    theme = {**DEFAULT_THEME, **(spec.get("theme") or {})}
    slides = spec.get("slides") or []
    slide_sections = []
    notes_list = []

    for idx, slide in enumerate(slides, start=1):
        bg = html.escape(str(slide.get("bg") or theme.get("bg", "#F8FAFC")))
        trans = slide.get("transition") or {}
        dur = int(trans.get("duration_ms", 1400)) if trans.get("type") == "morph" else 0
        elements_html = []
        for raw_el in slide.get("elements") or []:
            if raw_el.get("type") == "chart" and raw_el.get("render_as") == "morph_shapes":
                elements_html.extend(_html_element(s, theme) for s in expand_morph_chart_shapes(raw_el, theme))
            else:
                elements_html.append(_html_element(raw_el, theme))
        active = " active" if idx == 1 else ""
        slide_sections.append(
            f'<section class="slide{active}" data-index="{idx}" data-morph-dur="{dur}" '
            f'aria-label="Slide {idx}: {html.escape(str(slide.get("title", "")))}" '
            f'style="background:{bg};">{"".join(elements_html)}</section>'
        )
        notes_list.append(str(slide.get("notes") or ""))

    notes_json = json.dumps(notes_list).replace("<", "\\u003c")
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(str(spec.get("title", "Presentation")))}</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  :root {{
    --bg: {html.escape(str(theme.get("bg", "#F8FAFC")))};
    --ink: {html.escape(str(theme.get("ink", "#0F172A")))};
    --accent: {html.escape(str(theme.get("accent", "#0D9488")))};
    --body-font: "{html.escape(str(theme.get("body_font", "Calibri")))}", Arial, sans-serif;
  }}
  html, body {{ margin:0; padding:0; width:100%; height:100%; background:#0B1120; overflow:hidden; font-family:var(--body-font); }}
  .viewport {{ position:relative; width:100vw; height:100vh; display:grid; place-items:center; }}
  .stage {{ position:relative; width:{CANVAS_W_PX}px; height:{CANVAS_H_PX}px; transform-origin:center center; background:var(--bg); color:var(--ink); overflow:hidden; box-shadow:0 24px 80px rgba(0,0,0,0.45); }}
  .slide {{ position:absolute; inset:0; opacity:0; visibility:hidden; pointer-events:none; transition:opacity 400ms ease-out, visibility 400ms ease-out; }}
  .slide.active {{ opacity:1; visibility:visible; pointer-events:auto; }}
  .morph-clone {{ position:fixed; pointer-events:none; z-index:90; transform-origin:top left; }}
  .controls {{ position:fixed; bottom:18px; left:50%; transform:translateX(-50%); display:flex; align-items:center; gap:10px; background:rgba(15,23,42,0.9); color:#F8FAFC; padding:8px 14px; border-radius:999px; font-size:14px; z-index:100; }}
  .controls button {{ background:transparent; color:#F8FAFC; border:1px solid #475569; border-radius:999px; padding:6px 12px; cursor:pointer; font-size:13px; }}
  .notes-drawer {{ position:fixed; right:16px; bottom:70px; width:360px; max-height:42vh; overflow:auto; background:#0F172A; color:#F8FAFC; border:1px solid #334155; border-radius:10px; padding:14px; font-size:14px; line-height:1.45; display:none; z-index:100; }}
  .notes-drawer.open {{ display:block; }}
  @media (prefers-reduced-motion: reduce) {{
    .slide, .morph-clone {{ transition:none !important; animation:none !important; }}
  }}
  @page {{ size: 16in 9in; margin: 0; }}
  @media print {{
    html, body {{ width:{CANVAS_W_PX}px; height:auto; overflow:visible; background:#FFFFFF; }}
    .viewport {{ display:block; width:auto; height:auto; }}
    .stage {{ transform:none !important; width:{CANVAS_W_PX}px; height:auto; overflow:visible; box-shadow:none; }}
    .slide {{ position:relative; opacity:1 !important; visibility:visible !important; pointer-events:auto; width:{CANVAS_W_PX}px; height:{CANVAS_H_PX}px; break-after:page; page-break-after:always; }}
    .controls, .notes-drawer {{ display:none !important; }}
  }}
</style>
</head>
<body>
<div class="viewport"><div class="stage" id="stage">{''.join(slide_sections)}</div></div>
<aside class="notes-drawer" id="notes" aria-live="polite"></aside>
<nav class="controls" aria-label="Slide controls">
  <button type="button" id="prev">Prev</button>
  <span id="counter">1 / {len(slides)}</span>
  <button type="button" id="next">Next</button>
  <button type="button" id="toggle-notes">Notes (N)</button>
</nav>
<script>
(() => {{
  const stage = document.getElementById('stage');
  const slides = Array.from(document.querySelectorAll('.slide'));
  const counter = document.getElementById('counter');
  const notesEl = document.getElementById('notes');
  const notesData = {notes_json};
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let current = 0;

  function fit() {{
    const s = Math.min(window.innerWidth / {CANVAS_W_PX}, window.innerHeight / {CANVAS_H_PX});
    stage.style.transform = `scale(${{s}})`;
  }}

  function animateMorph(fromSlide, toSlide) {{
    if (reduced) return;
    const dur = Number(toSlide.dataset.morphDur || 0);
    if (!dur) return;
    const fromMap = new Map();
    fromSlide.querySelectorAll('[data-morph-id]').forEach(el => fromMap.set(el.dataset.morphId, el));
    toSlide.querySelectorAll('[data-morph-id]').forEach(target => {{
      const src = fromMap.get(target.dataset.morphId);
      if (!src) return;
      const a = src.getBoundingClientRect();
      const b = target.getBoundingClientRect();
      if (!a.width || !b.width) return;
      const clone = src.cloneNode(true);
      clone.className = 'morph-clone';
      clone.style.left = `${{a.left}}px`;
      clone.style.top = `${{a.top}}px`;
      clone.style.width = `${{a.width}}px`;
      clone.style.height = `${{a.height}}px`;
      clone.style.transition = `transform ${{dur}}ms cubic-bezier(0.42,0,0.2,1), opacity ${{Math.round(dur * 0.7)}}ms ease-in-out`;
      document.body.appendChild(clone);
      target.style.visibility = 'hidden';
      requestAnimationFrame(() => {{
        const dx = b.left - a.left, dy = b.top - a.top;
        clone.style.transform = `translate(${{dx}}px, ${{dy}}px) scale(${{b.width / a.width}}, ${{b.height / a.height}})`;
      }});
      setTimeout(() => {{ target.style.visibility = ''; clone.remove(); }}, dur + 40);
    }});
  }}

  function go(index) {{
    const next = Math.max(0, Math.min(slides.length - 1, index));
    if (next === current) return;
    const prevSlide = slides[current];
    const nextSlide = slides[next];
    prevSlide.classList.remove('active');
    nextSlide.classList.add('active');
    animateMorph(prevSlide, nextSlide);
    current = next;
    counter.textContent = `${{current + 1}} / ${{slides.length}}`;
    notesEl.textContent = notesData[current] || 'No speaker notes for this slide.';
  }}

  document.getElementById('prev').addEventListener('click', () => go(current - 1));
  document.getElementById('next').addEventListener('click', () => go(current + 1));
  document.getElementById('toggle-notes').addEventListener('click', () => notesEl.classList.toggle('open'));
  window.addEventListener('keydown', e => {{
    if (e.key === 'ArrowRight' || e.key === ' ') go(current + 1);
    else if (e.key === 'ArrowLeft') go(current - 1);
    else if (e.key.toLowerCase() === 'n') notesEl.classList.toggle('open');
  }});
  window.addEventListener('resize', fit);
  notesEl.textContent = notesData[0] || 'No speaker notes for this slide.';
  fit();
}})();
</script>
</body>
</html>"""
    output_path.write_text(doc, encoding="utf-8")
    return {"html": str(output_path.resolve()), "slides": len(slides)}
