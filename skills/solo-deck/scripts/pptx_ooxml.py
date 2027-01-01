"""Pure-stdlib OOXML (.pptx) builder, inspector, and Morph validator.

Uses the unified 1920x1080 coordinate contract (1 px = 6350 EMU exact).
Never emits ElementTree auto-generated ns0: prefixes; every XML part is
constructed with explicit ECMA-376 prefixes and validated via ET.fromstring().
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import posixpath
import re
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr
import zipfile

CANVAS_W_PX = 1920
CANVAS_H_PX = 1080
PX_TO_EMU = 6350
SLIDE_W_EMU = CANVAS_W_PX * PX_TO_EMU  # 12192000 (13.333 in)
SLIDE_H_EMU = CANVAS_H_PX * PX_TO_EMU  # 6858000 (7.5 in)
NOTES_W_EMU = 6858000
NOTES_H_EMU = 9144000

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "p159": "http://schemas.microsoft.com/office/powerpoint/2015/09/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
}

DEFAULT_THEME = {
    "name": "Swiss Morph Studio",
    "head_font": "Helvetica Neue",
    "body_font": "Calibri",
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "ink": "#0F172A",
    "muted": "#475569",
    "accent": "#0D9488",
    "accent_text": "#0F766E",
    "border": "#CBD5E1",
}

TO_CONFIRM_RE = re.compile(r"\[TO CONFIRM(?:\s*:\s*[^\]]*)?\]", re.IGNORECASE)
NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_#])(?:\$|€|£)?\d{1,3}(?:,\d{3})*(?:\.\d+)?(?:\+|%|x|X|k|K|m|M|b|B)?(?![A-Za-z0-9_])"
)
DATE_RE = re.compile(
    r"\b(?:(?:19|20)\d{2}(?:-\d{2}-\d{2})?|Q[1-4]\s+(?:19|20)\d{2}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(?:19|20)\d{2})\b"
)
VALID_MORPH_OPTIONS = {"byObject", "byWord", "byChar"}
MORPH_MIN_MS = 1200
MORPH_MAX_MS = 1800

ALLOWED_PRESENTATION_ORDER = [
    "sldMasterIdLst",
    "notesMasterIdLst",
    "handoutMasterIdLst",
    "sldIdLst",
    "sldSz",
    "notesSz",
    "smartTags",
    "embeddedFontLst",
    "custShowLst",
    "photoAlbum",
    "custDataLst",
    "kinsoku",
    "defaultTextStyle",
    "modifyVerifier",
    "extLst",
]

ALLOWED_SLIDE_ORDER = [
    "cSld",
    "clrMapOvr",
    "transition",
    "AlternateContent",
    "timing",
    "extLst",
]


def _hex(color: str | None, fallback: str = "0F172A") -> str:
    if not color:
        return fallback
    val = str(color).strip().lstrip("#")
    if len(val) == 3:
        val = "".join(ch * 2 for ch in val)
    if re.fullmatch(r"[0-9A-Fa-f]{6}", val):
        return val.upper()
    return fallback


def _emu(px: float) -> int:
    return int(round(float(px) * PX_TO_EMU))


def _font_sz_hundredths(px: float | None, default_px: float = 26) -> int:
    """Map 1920x1080 stage px to PowerPoint point size in 100ths of a pt.

    1920 px = 960 pt (13.333 in * 72 pt/in), so 1 px = 0.5 pt = 50 hundredths.
    """
    val = float(default_px if px is None else px)
    pt = max(6.0, val * 0.5)
    return int(round(pt * 100))


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _xml_check(part_name: str, xml_text: str) -> bytes:
    raw = xml_text.encode("utf-8")
    try:
        ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Generated malformed XML in {part_name}: {exc}") from exc
    return raw


def _theme_xml(theme: dict) -> str:
    name = quoteattr(str(theme.get("name", DEFAULT_THEME["name"])))
    head_font = quoteattr(str(theme.get("head_font", DEFAULT_THEME["head_font"])))
    body_font = quoteattr(str(theme.get("body_font", DEFAULT_THEME["body_font"])))
    ink = _hex(theme.get("ink"), "0F172A")
    bg = _hex(theme.get("bg"), "F8FAFC")
    muted = _hex(theme.get("muted"), "475569")
    surface = _hex(theme.get("surface"), "FFFFFF")
    accent = _hex(theme.get("accent"), "0D9488")
    accent_text = _hex(theme.get("accent_text"), "0F766E")
    border = _hex(theme.get("border"), "CBD5E1")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<a:theme xmlns:a="{NS["a"]}" name={name}>'
        "<a:themeElements>"
        f'<a:clrScheme name={name}>'
        f'<a:dk1><a:srgbClr val="{ink}"/></a:dk1>'
        f'<a:lt1><a:srgbClr val="{surface}"/></a:lt1>'
        f'<a:dk2><a:srgbClr val="{muted}"/></a:dk2>'
        f'<a:lt2><a:srgbClr val="{bg}"/></a:lt2>'
        f'<a:accent1><a:srgbClr val="{accent}"/></a:accent1>'
        f'<a:accent2><a:srgbClr val="{accent_text}"/></a:accent2>'
        f'<a:accent3><a:srgbClr val="{border}"/></a:accent3>'
        '<a:accent4><a:srgbClr val="334155"/></a:accent4>'
        '<a:accent5><a:srgbClr val="64748B"/></a:accent5>'
        '<a:accent6><a:srgbClr val="0F172A"/></a:accent6>'
        f'<a:hlink><a:srgbClr val="{accent_text}"/></a:hlink>'
        f'<a:folHlink><a:srgbClr val="{muted}"/></a:folHlink>'
        "</a:clrScheme>"
        f'<a:fontScheme name={name}>'
        f'<a:majorFont><a:latin typeface={head_font}/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        f'<a:minorFont><a:latin typeface={body_font}/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
        "</a:fontScheme>"
        '<a:fmtScheme name="Minimal">'
        '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
        '<a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
        '<a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
        "</a:fmtScheme>"
        "</a:themeElements>"
        "<a:objectDefaults/>"
        "<a:extraClrSchemeLst/>"
        "</a:theme>"
    )


def _slide_master_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:sldMaster xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" xmlns:p="{NS["p"]}">'
        "<p:cSld>"
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree>'
        "</p:cSld>"
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles>'
        "</p:sldMaster>"
    )


def _slide_layout_xml() -> str:
    # Intentionally blank with zero unfilled placeholders so PowerPoint Morph never stalls.
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:sldLayout xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" xmlns:p="{NS["p"]}" type="blank" preserve="1">'
        '<p:cSld name="Blank">'
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree>'
        "</p:cSld>"
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
        "</p:sldLayout>"
    )


def _notes_master_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:notesMaster xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" xmlns:p="{NS["p"]}">'
        "<p:cSld>"
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree>'
        "</p:cSld>"
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        "<p:notesStyle/>"
        "</p:notesMaster>"
    )


def _notes_slide_xml(notes_text: str) -> str:
    lines = notes_text.splitlines() if notes_text else [""]
    paras = []
    for line in lines:
        if line:
            paras.append(
                '<a:p><a:r><a:rPr lang="en-US" sz="1200"/>'
                f"<a:t>{escape(line)}</a:t></a:r></a:p>"
            )
        else:
            paras.append('<a:p><a:endParaRPr lang="en-US" sz="1200"/></a:p>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:notes xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" xmlns:p="{NS["p"]}">'
        "<p:cSld><p:spTree>"
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        "<p:sp><p:nvSpPr>"
        '<p:cNvPr id="2" name="Slide Image Placeholder 1"/>'
        '<p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr>'
        '<p:nvPr><p:ph type="sldImg"/></p:nvPr>'
        "</p:nvSpPr><p:spPr/></p:sp>"
        "<p:sp><p:nvSpPr>"
        '<p:cNvPr id="3" name="Notes Placeholder 2"/>'
        '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr>'
        "</p:nvSpPr>"
        '<p:spPr><a:xfrm><a:off x="685800" y="4343400"/><a:ext cx="5486400" cy="4114800"/></a:xfrm></p:spPr>'
        f'<p:txBody><a:bodyPr/><a:lstStyle/>{"".join(paras)}</p:txBody>'
        "</p:sp></p:spTree></p:cSld>"
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
        "</p:notes>"
    )


def _align_attr(align: str | None) -> str:
    return {"left": "l", "center": "ctr", "right": "r", "justify": "just"}.get(
        (align or "left").lower(), "l"
    )


def _valign_attr(valign: str | None) -> str:
    return {"top": "t", "middle": "ctr", "center": "ctr", "bottom": "b"}.get(
        (valign or "top").lower(), "t"
    )


def _txbody_xml(el: dict, theme: dict, default_valign: str = "top", default_align: str = "left") -> str:
    paragraphs = el.get("paragraphs")
    if paragraphs is None:
        raw_text = el.get("text", "")
        paragraphs = str(raw_text).splitlines() if raw_text != "" else []
    if not paragraphs:
        return (
            '<p:txBody><a:bodyPr wrap="square" rtlCol="0" anchor="ctr"/>'
            '<a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody>'
        )

    font = el.get("font_face") or (
        theme.get("head_font", "Helvetica Neue") if el.get("bold") else theme.get("body_font", "Calibri")
    )
    sz = _font_sz_hundredths(el.get("font_size"), 26)
    color = _hex(el.get("color"), _hex(theme.get("ink"), "0F172A"))
    bold = ' b="1"' if el.get("bold") else ""
    italic = ' i="1"' if el.get("italic") else ""
    align = _align_attr(el.get("align", default_align))
    valign = _valign_attr(el.get("valign", default_valign))
    bullet = bool(el.get("bullet"))
    pad_l = _emu(el.get("pad_x", 0 if el.get("type") == "text" else 14))
    pad_r = pad_l
    pad_t = _emu(el.get("pad_y", 0 if el.get("type") == "text" else 10))
    pad_b = pad_t
    line_pct = int(round(float(el.get("line_height", 1.25)) * 100000))

    p_xml = []
    for item in paragraphs:
        text = str(item)
        ppr_attrs = f'algn="{align}"'
        if bullet:
            ppr_attrs += ' marL="228600" indent="-171450"'
            bu = '<a:buChar char="&#8226;"/>'
        else:
            bu = "<a:buNone/>"
        p_xml.append(
            f'<a:p><a:pPr {ppr_attrs}><a:lnSpc><a:spcPct val="{line_pct}"/></a:lnSpc>{bu}</a:pPr>'
            f'<a:r><a:rPr lang="en-US" sz="{sz}"{bold}{italic} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f"<a:latin typeface={quoteattr(str(font))}/>"
            f"</a:rPr><a:t>{escape(text)}</a:t></a:r>"
            f'<a:endParaRPr lang="en-US" sz="{sz}"/></a:p>'
        )
    return (
        f'<p:txBody><a:bodyPr wrap="square" lIns="{pad_l}" tIns="{pad_t}" '
        f'rIns="{pad_r}" bIns="{pad_b}" anchor="{valign}"><a:spAutoFit/></a:bodyPr>'
        f'<a:lstStyle/>{"".join(p_xml)}</p:txBody>'
    )


def _shape_element_xml(shape_id: int, el: dict, theme: dict, fallback_name: str) -> str:
    name = el.get("morph_id") or el.get("name") or fallback_name
    role = el.get("role", "")
    descr_attr = f" descr={quoteattr(f'solo-{role}')}" if role else ""
    x, y, w, h = _emu(el.get("x", 0)), _emu(el.get("y", 0)), _emu(el.get("w", 100)), _emu(el.get("h", 60))
    rot = el.get("rotation", 0)
    rot_attr = f' rot="{int(round(float(rot) * 60000))}"' if rot else ""
    etype = el.get("type", "shape")

    if etype == "text":
        prst = "rect"
        fill_xml = "<a:noFill/>"
        ln_xml = "<a:ln><a:noFill/></a:ln>"
        tx = _txbody_xml(el, theme, default_valign=el.get("valign", "top"), default_align=el.get("align", "left"))
    else:
        geom = el.get("shape", "rect")
        if geom not in {"rect", "roundRect", "ellipse", "triangle", "chevron", "rightArrow"}:
            geom = "roundRect" if el.get("radius") else "rect"
        prst = geom
        fill = el.get("fill")
        if fill in (None, "none", "transparent"):
            fill_xml = "<a:noFill/>"
        else:
            alpha = el.get("opacity")
            if alpha is not None and 0.0 <= float(alpha) < 1.0:
                val = int(round(float(alpha) * 100000))
                fill_xml = f'<a:solidFill><a:srgbClr val="{_hex(fill, "FFFFFF")}"><a:alpha val="{val}"/></a:srgbClr></a:solidFill>'
            else:
                fill_xml = f'<a:solidFill><a:srgbClr val="{_hex(fill, "FFFFFF")}"/></a:solidFill>'
        stroke = el.get("stroke")
        sw = float(el.get("stroke_width", 0 if not stroke else 1.5))
        if stroke and stroke != "none" and sw > 0:
            ln_w = max(6350, int(round(sw * PX_TO_EMU)))
            dash = '<a:prstDash val="dash"/>' if el.get("dash") else ""
            ln_xml = (
                f'<a:ln w="{ln_w}"><a:solidFill><a:srgbClr val="{_hex(stroke, "CBD5E1")}"/></a:solidFill>{dash}</a:ln>'
            )
        else:
            ln_xml = "<a:ln><a:noFill/></a:ln>"
        tx = _txbody_xml(el, theme, default_valign=el.get("valign", "middle"), default_align=el.get("align", "center"))

    adj = ""
    if prst == "roundRect":
        adj_val = int(round(min(50000, max(0, float(el.get("radius", 16)) / max(1.0, min(el.get("w", 100), el.get("h", 100))) * 100000))))
        adj = f'<a:avLst><a:gd name="adj" fmla="val {adj_val}"/></a:avLst>'
    else:
        adj = "<a:avLst/>"

    return (
        "<p:sp><p:nvSpPr>"
        f'<p:cNvPr id="{shape_id}" name={quoteattr(str(name))}{descr_attr}/>'
        f'<p:cNvSpPr{" txBox=\"1\"" if etype == "text" else ""}/>'
        "<p:nvPr/></p:nvSpPr>"
        f'<p:spPr><a:xfrm{rot_attr}><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="{prst}">{adj}</a:prstGeom>{fill_xml}{ln_xml}</p:spPr>'
        f"{tx}</p:sp>"
    )


def _line_element_xml(shape_id: int, el: dict, theme: dict, fallback_name: str) -> str:
    name = el.get("morph_id") or el.get("name") or fallback_name
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    w, h = float(el.get("w", 100)), float(el.get("h", 0))
    flip_h = ' flipH="1"' if w < 0 else ""
    flip_v = ' flipV="1"' if h < 0 else ""
    off_x, off_y = _emu(min(x, x + w)), _emu(min(y, y + h))
    ext_x, ext_y = max(0, _emu(abs(w))), max(0, _emu(abs(h)))
    stroke = _hex(el.get("stroke") or theme.get("accent"), "0D9488")
    sw = max(6350, int(round(float(el.get("stroke_width", 2.5)) * PX_TO_EMU)))
    dash = '<a:prstDash val="dash"/>' if el.get("dash") else ""
    tail = '<a:tailEnd type="triangle" w="med" len="med"/>' if el.get("arrow_end") else ""
    return (
        "<p:cxnSp><p:nvCxnSpPr>"
        f'<p:cNvPr id="{shape_id}" name={quoteattr(str(name))}/>'
        "<p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr>"
        f'<p:spPr><a:xfrm{flip_h}{flip_v}><a:off x="{off_x}" y="{off_y}"/><a:ext cx="{ext_x}" cy="{ext_y}"/></a:xfrm>'
        '<a:prstGeom prst="line"><a:avLst/></a:prstGeom>'
        f'<a:ln w="{sw}"><a:solidFill><a:srgbClr val="{stroke}"/></a:solidFill>{dash}{tail}</a:ln>'
        "</p:spPr></p:cxnSp>"
    )


def _table_element_xml(shape_id: int, el: dict, theme: dict, fallback_name: str) -> str:
    name = el.get("morph_id") or el.get("name") or fallback_name
    x, y, w, h = _emu(el.get("x", 80)), _emu(el.get("y", 220)), _emu(el.get("w", 1760)), _emu(el.get("h", 400))
    headers = [str(c) for c in el.get("headers", [])]
    rows = [[str(c) for c in r] for r in el.get("rows", [])]
    col_count = max([len(headers)] + [len(r) for r in rows] + [1])
    total_rows = (1 if headers else 0) + len(rows)
    total_rows = max(1, total_rows)
    col_w = w // col_count
    row_h = h // total_rows

    header_fill = _hex(el.get("header_fill") or theme.get("ink"), "0F172A")
    header_color = _hex(el.get("header_color"), "FFFFFF")
    row_fill = _hex(el.get("row_fill") or theme.get("surface"), "FFFFFF")
    alt_fill = _hex(el.get("alt_fill"), "F1F5F9")
    border = _hex(el.get("border_color") or theme.get("border"), "CBD5E1")
    text_color = _hex(el.get("color") or theme.get("ink"), "0F172A")
    font = str(el.get("font_face") or theme.get("body_font", "Calibri"))
    sz = _font_sz_hundredths(el.get("font_size"), 20)

    def _cell(val: str, fill: str, fg: str, bold: bool) -> str:
        b = ' b="1"' if bold else ""
        ln = f'<a:solidFill><a:srgbClr val="{border}"/></a:solidFill>'
        return (
            f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>'
            f'<a:p><a:pPr algn="l"/><a:r><a:rPr lang="en-US" sz="{sz}"{b} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{fg}"/></a:solidFill>'
            f"<a:latin typeface={quoteattr(font)}/></a:rPr>"
            f"<a:t>{escape(val)}</a:t></a:r></a:p></a:txBody>"
            f'<a:tcPr marL="114300" marR="114300" marT="76200" marB="76200" anchor="ctr">'
            f'<a:lnL w="9525">{ln}</a:lnL><a:lnR w="9525">{ln}</a:lnR>'
            f'<a:lnT w="9525">{ln}</a:lnT><a:lnB w="9525">{ln}</a:lnB>'
            f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></a:tcPr></a:tc>'
        )

    grid = "".join(f'<a:gridCol w="{col_w}"/>' for _ in range(col_count))
    tr_xml = []
    if headers:
        padded = headers + [""] * (col_count - len(headers))
        tr_xml.append(
            f'<a:tr h="{row_h}">{"".join(_cell(c, header_fill, header_color, True) for c in padded)}</a:tr>'
        )
    for ridx, row in enumerate(rows):
        padded = row + [""] * (col_count - len(row))
        fill = alt_fill if ridx % 2 == 1 else row_fill
        tr_xml.append(
            f'<a:tr h="{row_h}">{"".join(_cell(c, fill, text_color, False) for c in padded)}</a:tr>'
        )
    if not tr_xml:
        tr_xml.append(f'<a:tr h="{row_h}">{_cell("", row_fill, text_color, False)}</a:tr>')

    return (
        "<p:graphicFrame><p:nvGraphicFramePr>"
        f'<p:cNvPr id="{shape_id}" name={quoteattr(str(name))}/>'
        '<p:cNvGraphicFramePr><a:graphicLocks noGrp="1"/></p:cNvGraphicFramePr>'
        "<p:nvPr/></p:nvGraphicFramePr>"
        f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
        f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid}</a:tblGrid>{"".join(tr_xml)}</a:tbl>'
        "</a:graphicData></a:graphic></p:graphicFrame>"
    )


def _chart_xml(el: dict, theme: dict) -> str:
    chart_type = (el.get("chart_type") or "bar").lower()
    categories = [str(c) for c in el.get("categories", [])]
    series_list = el.get("series", [])
    colors = [_hex(c, _hex(theme.get("accent"), "0D9488")) for c in (el.get("colors") or [
        theme.get("accent", "#0D9488"), "#334155", "#64748B", "#0F766E"
    ])]
    title = el.get("title")
    title_xml = ""
    if title:
        title_xml = (
            "<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r>"
            '<a:rPr lang="en-US" sz="1300" b="1"/>'
            f"<a:t>{escape(str(title))}</a:t></a:r></a:p></c:rich></c:tx>"
            '<c:overlay val="0"/></c:title>'
        )

    def _str_cache(vals: list[str]) -> str:
        pts = "".join(
            f'<c:pt idx="{i}"><c:v>{escape(v)}</c:v></c:pt>' for i, v in enumerate(vals)
        )
        return f'<c:strRef><c:f>Sheet1!$A$2:$A${max(2, len(vals) + 1)}</c:f><c:strCache><c:ptCount val="{len(vals)}"/>{pts}</c:strCache></c:strRef>'

    def _num_cache(vals: list[float], col_letter: str) -> str:
        pts = "".join(
            f'<c:pt idx="{i}"><c:v>{float(v):g}</c:v></c:pt>' for i, v in enumerate(vals)
        )
        return f'<c:numRef><c:f>Sheet1!${col_letter}$2:${col_letter}${max(2, len(vals) + 1)}</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="{len(vals)}"/>{pts}</c:numCache></c:numRef>'

    ser_blocks = []
    for idx, ser in enumerate(series_list):
        sname = str(ser.get("name", f"Series {idx + 1}"))
        vals = [float(v) for v in ser.get("values", [])]
        col = chr(ord("B") + (idx % 24))
        clr = colors[idx % len(colors)]
        sppr = f'<c:spPr><a:solidFill><a:srgbClr val="{clr}"/></a:solidFill></c:spPr>'
        if chart_type == "line":
            sppr = f'<c:spPr><a:ln w="25400"><a:solidFill><a:srgbClr val="{clr}"/></a:solidFill></a:ln></c:spPr>'
        ser_blocks.append(
            f'<c:ser><c:idx val="{idx}"/><c:order val="{idx}"/>'
            f'<c:tx><c:strRef><c:f>Sheet1!${col}$1</c:f><c:strCache><c:ptCount val="1"/>'
            f'<c:pt idx="0"><c:v>{escape(sname)}</c:v></c:pt></c:strCache></c:strRef></c:tx>'
            f"{sppr}"
            f"<c:cat>{_str_cache(categories)}</c:cat>"
            f"<c:val>{_num_cache(vals, col)}</c:val></c:ser>"
        )

    if chart_type == "pie":
        body = (
            f'<c:pieChart><c:varyColors val="1"/>{"".join(ser_blocks[:1])}'
            '<c:dLbls><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="1"/></c:dLbls>'
            "</c:pieChart>"
        )
        axes = ""
    elif chart_type == "line":
        body = (
            f'<c:lineChart><c:grouping val="standard"/>{"".join(ser_blocks)}'
            '<c:axId val="1001"/><c:axId val="1002"/></c:lineChart>'
        )
        axes = _chart_axes_xml()
    else:
        body = (
            f'<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/>{"".join(ser_blocks)}'
            '<c:gapWidth val="120"/><c:axId val="1001"/><c:axId val="1002"/></c:barChart>'
        )
        axes = _chart_axes_xml()

    legend = '<c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend>' if len(series_list) > 1 or chart_type == "pie" else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<c:chartSpace xmlns:c="{NS["c"]}" xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}">'
        '<c:lang val="en-US"/><c:roundedCorners val="0"/>'
        f"<c:chart>{title_xml}<c:plotArea><c:layout/>{body}{axes}</c:plotArea>{legend}"
        '<c:plotVisOnly val="1"/></c:chart></c:chartSpace>'
    )


def _chart_axes_xml() -> str:
    return (
        '<c:catAx><c:axId val="1001"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        '<c:delete val="0"/><c:axPos val="b"/><c:tickLblPos val="nextTo"/>'
        '<c:spPr><a:ln w="9525"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:ln></c:spPr>'
        '<c:crossAx val="1002"/><c:crosses val="autoZero"/></c:catAx>'
        '<c:valAx><c:axId val="1002"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        '<c:delete val="0"/><c:axPos val="l"/><c:majorGridlines>'
        '<c:spPr><a:ln w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:ln></c:spPr>'
        '</c:majorGridlines><c:tickLblPos val="nextTo"/>'
        '<c:spPr><a:ln><a:noFill/></a:ln></c:spPr>'
        '<c:crossAx val="1001"/><c:crosses val="autoZero"/></c:valAx>'
    )


def _chart_frame_xml(shape_id: int, rel_id: str, el: dict, fallback_name: str) -> str:
    name = el.get("morph_id") or el.get("name") or fallback_name
    x, y, w, h = _emu(el.get("x", 120)), _emu(el.get("y", 240)), _emu(el.get("w", 900)), _emu(el.get("h", 480))
    return (
        "<p:graphicFrame><p:nvGraphicFramePr>"
        f'<p:cNvPr id="{shape_id}" name={quoteattr(str(name))}/>'
        "<p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>"
        f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
        f'<c:chart xmlns:c="{NS["c"]}" xmlns:r="{NS["r"]}" r:id="{rel_id}"/>'
        "</a:graphicData></a:graphic></p:graphicFrame>"
    )


def _pic_element_xml(shape_id: int, rel_id: str, el: dict, fallback_name: str) -> str:
    name = el.get("morph_id") or el.get("name") or fallback_name
    alt = str(el.get("alt") or "")
    x, y, w, h = _emu(el.get("x", 80)), _emu(el.get("y", 80)), _emu(el.get("w", 400)), _emu(el.get("h", 300))
    return (
        "<p:pic><p:nvPicPr>"
        f'<p:cNvPr id="{shape_id}" name={quoteattr(str(name))} descr={quoteattr(alt)}/>'
        '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{rel_id}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
    )


def expand_morph_chart_shapes(el: dict, theme: dict) -> list[dict]:
    """Convert a chart marked render_as='morph_shapes' into editable vector bar shapes."""
    x, y, w, h = float(el.get("x", 100)), float(el.get("y", 240)), float(el.get("w", 800)), float(el.get("h", 420))
    categories = [str(c) for c in el.get("categories", [])]
    series = el.get("series", [])
    if not series or not categories:
        return []
    values = [float(v) for v in series[0].get("values", [])]
    max_val = max(values + [1.0])
    accent = theme.get("accent", "#0D9488")
    colors = el.get("colors") or [accent]
    prefix = el.get("morph_id") or "!!bar"
    out = []
    if el.get("title"):
        out.append({
            "type": "text",
            "x": x, "y": y, "w": w, "h": 42,
            "text": str(el["title"]),
            "font_size": 24, "bold": True, "color": theme.get("ink", "#0F172A"),
        })
    plot_top = y + (56 if el.get("title") else 16)
    plot_h = max(80.0, h - (120 if el.get("title") else 80))
    base_y = plot_top + plot_h
    out.append({
        "type": "line", "x": x, "y": base_y, "w": w, "h": 0,
        "stroke": theme.get("border", "#CBD5E1"), "stroke_width": 2,
    })
    slot = w / max(1, len(categories))
    bar_w = slot * 0.56
    for i, cat in enumerate(categories):
        val = values[i] if i < len(values) else 0.0
        bh = max(4.0, (val / max_val) * (plot_h - 36))
        bx = x + i * slot + (slot - bar_w) / 2.0
        by = base_y - bh
        out.append({
            "type": "shape", "shape": "roundRect", "radius": 8,
            "morph_id": f"{prefix}-{i + 1}",
            "x": bx, "y": by, "w": bar_w, "h": bh,
            "fill": colors[i % len(colors)],
        })
        out.append({
            "type": "text", "x": bx - 10, "y": by - 36, "w": bar_w + 20, "h": 30,
            "text": f"{val:g}", "font_size": 18, "bold": True, "align": "center",
            "color": theme.get("ink", "#0F172A"),
        })
        out.append({
            "type": "text", "x": x + i * slot + 4, "y": base_y + 10, "w": slot - 8, "h": 38,
            "text": cat, "font_size": 16, "align": "center", "color": theme.get("muted", "#475569"),
        })
    return out


def _morph_transition_xml(transition: dict | None, slide_index: int) -> str:
    if not transition or slide_index == 1:
        return ""
    ttype = (transition.get("type") or "").lower()
    if ttype != "morph":
        if ttype == "fade":
            return '<p:transition spd="med" advClick="1"><p:fade/></p:transition>'
        return ""
    option = transition.get("option", "byObject")
    if option not in VALID_MORPH_OPTIONS:
        option = "byObject"
    dur = int(transition.get("duration_ms", 1500))
    return (
        f'<mc:AlternateContent xmlns:mc="{NS["mc"]}">'
        f'<mc:Choice xmlns:p159="{NS["p159"]}" Requires="p159">'
        f'<p:transition xmlns:p14="{NS["p14"]}" spd="med" p14:dur="{dur}" advClick="1">'
        f'<p159:morph option="{option}"/>'
        "</p:transition></mc:Choice>"
        '<mc:Fallback><p:transition spd="med" advClick="1"><p:fade/></p:transition></mc:Fallback>'
        "</mc:AlternateContent>"
    )


def _rels_xml(entries: list[tuple[str, str, str]]) -> str:
    body = "".join(
        f'<Relationship Id="{rid}" Type="{rtype}" Target={quoteattr(target)}/>'
        for rid, rtype, target in entries
    )
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{NS["rel"]}">{body}</Relationships>'


def _content_types_xml(slide_count: int, chart_count: int, notes_indices: list[int], media_exts: set[str], has_notes_master: bool) -> str:
    defaults = [
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
    ]
    ext_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif"}
    for ext in sorted(media_exts):
        defaults.append(f'<Default Extension="{ext}" ContentType="{ext_map.get(ext, "application/octet-stream")}"/>')
    overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    if has_notes_master:
        overrides.append(
            '<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>'
        )
    for i in range(1, slide_count + 1):
        overrides.append(
            f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        )
    for i in range(1, chart_count + 1):
        overrides.append(
            f'<Override PartName="/ppt/charts/chart{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
        )
    for i in notes_indices:
        overrides.append(
            f'<Override PartName="/ppt/notesSlides/notesSlide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{NS["ct"]}">{"".join(defaults)}{"".join(overrides)}</Types>'
    )


def build_pptx(spec: dict, output_path: Path, base_dir: Path | None = None) -> dict:
    """Build an editable, native-Morph OOXML .pptx archive from deck-spec JSON."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    theme = {**DEFAULT_THEME, **(spec.get("theme") or {})}
    slides = spec.get("slides") or []
    if not slides:
        raise ValueError("deck-spec must contain at least one slide.")

    parts: dict[str, bytes] = {}
    chart_idx = 0
    media_idx = 0
    media_exts: set[str] = set()
    notes_indices: list[int] = []
    has_notes_master = any(bool(s.get("notes")) for s in slides)

    parts["ppt/theme/theme1.xml"] = _xml_check("ppt/theme/theme1.xml", _theme_xml(theme))
    parts["ppt/slideMasters/slideMaster1.xml"] = _xml_check("ppt/slideMasters/slideMaster1.xml", _slide_master_xml())
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = _xml_check(
        "ppt/slideMasters/_rels/slideMaster1.xml.rels",
        _rels_xml([
            ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml"),
            ("rId2", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme", "../theme/theme1.xml"),
        ]),
    )
    parts["ppt/slideLayouts/slideLayout1.xml"] = _xml_check("ppt/slideLayouts/slideLayout1.xml", _slide_layout_xml())
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = _xml_check(
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
        _rels_xml([
            ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster", "../slideMasters/slideMaster1.xml"),
        ]),
    )
    if has_notes_master:
        parts["ppt/notesMasters/notesMaster1.xml"] = _xml_check("ppt/notesMasters/notesMaster1.xml", _notes_master_xml())
        parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _xml_check(
            "ppt/notesMasters/_rels/notesMaster1.xml.rels",
            _rels_xml([
                ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme", "../theme/theme1.xml"),
            ]),
        )

    for s_idx, slide in enumerate(slides, start=1):
        bg_hex = _hex(slide.get("bg") or theme.get("bg"), "F8FAFC")
        s_rels = [
            ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml"),
        ]
        next_rel = 2
        next_shape_id = 2
        shapes_xml = []

        expanded: list[dict] = []
        for raw_el in slide.get("elements") or []:
            if raw_el.get("type") == "chart" and raw_el.get("render_as") == "morph_shapes":
                expanded.extend(expand_morph_chart_shapes(raw_el, theme))
            else:
                expanded.append(raw_el)

        for el in expanded:
            etype = el.get("type", "shape")
            fallback_name = f"{etype}-{next_shape_id}"
            if etype in ("text", "shape", "card"):
                el_copy = dict(el)
                if etype == "card":
                    el_copy["type"] = "shape"
                    el_copy.setdefault("shape", "roundRect")
                    el_copy.setdefault("role", "container")
                shapes_xml.append(_shape_element_xml(next_shape_id, el_copy, theme, fallback_name))
            elif etype == "line":
                shapes_xml.append(_line_element_xml(next_shape_id, el, theme, fallback_name))
            elif etype == "table":
                shapes_xml.append(_table_element_xml(next_shape_id, el, theme, fallback_name))
            elif etype == "chart":
                chart_idx += 1
                c_part = f"ppt/charts/chart{chart_idx}.xml"
                parts[c_part] = _xml_check(c_part, _chart_xml(el, theme))
                rid = f"rId{next_rel}"
                next_rel += 1
                s_rels.append((
                    rid,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart",
                    f"../charts/chart{chart_idx}.xml",
                ))
                shapes_xml.append(_chart_frame_xml(next_shape_id, rid, el, fallback_name))
            elif etype == "image":
                src = el.get("src")
                if not src:
                    raise ValueError(f"Slide {s_idx} image element missing 'src'.")
                img_path = Path(src)
                if not img_path.is_absolute() and base_dir is not None:
                    img_path = base_dir / img_path
                raw_bytes = img_path.read_bytes()
                ext = img_path.suffix.lower().lstrip(".") or "png"
                if ext == "jpeg":
                    ext = "jpg"
                media_idx += 1
                media_exts.add(ext)
                m_part = f"ppt/media/image{media_idx}.{ext}"
                parts[m_part] = raw_bytes
                rid = f"rId{next_rel}"
                next_rel += 1
                s_rels.append((
                    rid,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
                    f"../media/image{media_idx}.{ext}",
                ))
                shapes_xml.append(_pic_element_xml(next_shape_id, rid, el, fallback_name))
            else:
                raise ValueError(f"Unsupported element type on slide {s_idx}: {etype}")
            next_shape_id += 1

        if slide.get("notes"):
            notes_indices.append(s_idx)
            n_part = f"ppt/notesSlides/notesSlide{s_idx}.xml"
            parts[n_part] = _xml_check(n_part, _notes_slide_xml(str(slide["notes"])))
            parts[f"ppt/notesSlides/_rels/notesSlide{s_idx}.xml.rels"] = _xml_check(
                f"ppt/notesSlides/_rels/notesSlide{s_idx}.xml.rels",
                _rels_xml([
                    ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster", "../notesMasters/notesMaster1.xml"),
                    ("rId2", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide", f"../slides/slide{s_idx}.xml"),
                ]),
            )
            rid = f"rId{next_rel}"
            next_rel += 1
            s_rels.append((
                rid,
                "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide",
                f"../notesSlides/notesSlide{s_idx}.xml",
            ))

        trans_xml = _morph_transition_xml(slide.get("transition"), s_idx)
        slide_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sld xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" xmlns:p="{NS["p"]}">'
            "<p:cSld>"
            f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg_hex}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
            "<p:spTree>"
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{"".join(shapes_xml)}'
            "</p:spTree></p:cSld>"
            "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
            f"{trans_xml}"
            "</p:sld>"
        )
        parts[f"ppt/slides/slide{s_idx}.xml"] = _xml_check(f"ppt/slides/slide{s_idx}.xml", slide_xml)
        parts[f"ppt/slides/_rels/slide{s_idx}.xml.rels"] = _xml_check(
            f"ppt/slides/_rels/slide{s_idx}.xml.rels", _rels_xml(s_rels)
        )

    pres_rels = [
        ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster", "slideMasters/slideMaster1.xml"),
    ]
    pres_rid = 2
    notes_master_xml_block = ""
    if has_notes_master:
        notes_master_xml_block = f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{pres_rid}"/></p:notesMasterIdLst>'
        pres_rels.append((
            f"rId{pres_rid}",
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster",
            "notesMasters/notesMaster1.xml",
        ))
        pres_rid += 1
    sld_ids_xml = []
    for i in range(1, len(slides) + 1):
        sld_ids_xml.append(f'<p:sldId id="{255 + i}" r:id="rId{pres_rid}"/>')
        pres_rels.append((
            f"rId{pres_rid}",
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide",
            f"slides/slide{i}.xml",
        ))
        pres_rid += 1
    pres_rels.append((
        f"rId{pres_rid}",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme",
        "theme/theme1.xml",
    ))

    pres_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:presentation xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" xmlns:p="{NS["p"]}">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f"{notes_master_xml_block}"
        f'<p:sldIdLst>{"".join(sld_ids_xml)}</p:sldIdLst>'
        f'<p:sldSz cx="{SLIDE_W_EMU}" cy="{SLIDE_H_EMU}" type="screen16x9"/>'
        f'<p:notesSz cx="{NOTES_W_EMU}" cy="{NOTES_H_EMU}"/>'
        "<p:defaultTextStyle/>"
        "</p:presentation>"
    )
    parts["ppt/presentation.xml"] = _xml_check("ppt/presentation.xml", pres_xml)
    parts["ppt/_rels/presentation.xml.rels"] = _xml_check("ppt/_rels/presentation.xml.rels", _rels_xml(pres_rels))

    parts["_rels/.rels"] = _xml_check(
        "_rels/.rels",
        _rels_xml([
            ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument", "ppt/presentation.xml"),
            ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml"),
            ("rId3", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties", "docProps/app.xml"),
        ]),
    )
    title = escape(str(spec.get("title") or "Presentation"))
    author = escape(str(spec.get("author") or "Solo Deck"))
    company = escape(str(spec.get("company") or ""))
    parts["docProps/core.xml"] = _xml_check(
        "docProps/core.xml",
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:title>{title}</dc:title><dc:creator>{author}</dc:creator>"
        "</cp:coreProperties>",
    )
    parts["docProps/app.xml"] = _xml_check(
        "docProps/app.xml",
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        f"<Application>Solo Deck OOXML Builder</Application><Company>{company}</Company>"
        f"<Slides>{len(slides)}</Slides></Properties>",
    )
    parts["[Content_Types].xml"] = _xml_check(
        "[Content_Types].xml",
        _content_types_xml(len(slides), chart_idx, notes_indices, media_exts, has_notes_master),
    )

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(parts):
            zf.writestr(name, parts[name])

    return {
        "pptx": str(output_path.resolve()),
        "slides": len(slides),
        "charts": chart_idx,
        "media": media_idx,
        "notes_slides": len(notes_indices),
    }


def _resolve_target(source_part: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    base = posixpath.dirname(source_part)
    return posixpath.normpath(posixpath.join(base, target))


def _ordered_slide_parts(zf: zipfile.ZipFile) -> list[str]:
    names = set(zf.namelist())
    if "ppt/presentation.xml" not in names or "ppt/_rels/presentation.xml.rels" not in names:
        return sorted(n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
    pres = ET.fromstring(zf.read("ppt/presentation.xml"))
    rels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
    rmap = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels if "Id" in rel.attrib and "Target" in rel.attrib}
    ordered = []
    for elem in pres.iter():
        if _local_name(elem.tag) == "sldId":
            rid = elem.attrib.get(f"{{{NS['r']}}}id")
            if rid and rid in rmap:
                resolved = _resolve_target("ppt/presentation.xml", rmap[rid])
                if resolved in names:
                    ordered.append(resolved)
    return ordered or sorted(n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))


def _parse_slide_objects(root: ET.Element) -> tuple[list[dict], dict | None]:
    objects = []
    sp_tree = None
    for elem in root.iter():
        if _local_name(elem.tag) == "spTree":
            sp_tree = elem
            break
    if sp_tree is not None:
        for child in list(sp_tree):
            tag = _local_name(child.tag)
            if tag not in {"sp", "pic", "graphicFrame", "cxnSp"}:
                continue
            cnv = None
            for sub in child.iter():
                if _local_name(sub.tag) == "cNvPr":
                    cnv = sub
                    break
            name = cnv.attrib.get("name", "") if cnv is not None else ""
            obj_id = cnv.attrib.get("id", "") if cnv is not None else ""
            descr = cnv.attrib.get("descr", "") if cnv is not None else ""
            off = None
            ext = None
            for sub in child.iter():
                lname = _local_name(sub.tag)
                if lname == "off" and off is None:
                    off = sub
                elif lname == "ext" and ext is None:
                    ext = sub
            x = int(off.attrib.get("x", 0)) if off is not None else 0
            y = int(off.attrib.get("y", 0)) if off is not None else 0
            w = int(ext.attrib.get("cx", 0)) if ext is not None else 0
            h = int(ext.attrib.get("cy", 0)) if ext is not None else 0
            texts = [t.text for t in child.iter() if _local_name(t.tag) == "t" and t.text]
            objects.append({
                "kind": tag,
                "id": obj_id,
                "name": name,
                "descr": descr,
                "x": x, "y": y, "w": w, "h": h,
                "text": " ".join(t.strip() for t in texts if t.strip()),
            })

    transition = None
    for elem in root.iter():
        if _local_name(elem.tag) == "morph":
            parent_dur = None
            for trans in root.iter():
                if _local_name(trans.tag) == "transition":
                    dur = trans.attrib.get(f"{{{NS['p14']}}}dur")
                    if dur is not None:
                        parent_dur = int(dur)
                        break
            transition = {
                "type": "morph",
                "option": elem.attrib.get("option", "byObject"),
                "duration_ms": parent_dur,
            }
            break
    return objects, transition


def _extract_chart_data(raw: bytes) -> dict:
    root = ET.fromstring(raw)
    title_parts = []
    chart_type = "unknown"
    categories = []
    series = []
    for elem in root.iter():
        lname = _local_name(elem.tag)
        if lname in {"barChart", "lineChart", "pieChart", "areaChart", "scatterChart"}:
            chart_type = lname.replace("Chart", "")
        elif lname == "title":
            title_parts = [t.text for t in elem.iter() if _local_name(t.tag) == "t" and t.text]
        elif lname == "ser":
            ser_name = ""
            ser_vals = []
            for sub in elem:
                sl = _local_name(sub.tag)
                if sl == "tx":
                    vs = [v.text for v in sub.iter() if _local_name(v.tag) == "v" and v.text]
                    ser_name = vs[0] if vs else ""
                elif sl == "cat" and not categories:
                    categories = [v.text for v in sub.iter() if _local_name(v.tag) == "v" and v.text]
                elif sl == "val":
                    for v in sub.iter():
                        if _local_name(v.tag) == "v" and v.text:
                            try:
                                ser_vals.append(float(v.text))
                            except ValueError:
                                ser_vals.append(v.text)
            series.append({"name": ser_name, "values": ser_vals})
    return {
        "chart_type": chart_type,
        "title": " ".join(title_parts),
        "categories": categories,
        "series": series,
    }


def _extract_tables(root: ET.Element) -> list[list[list[str]]]:
    tables = []
    for tbl in root.iter():
        if _local_name(tbl.tag) != "tbl":
            continue
        rows = []
        for tr in tbl:
            if _local_name(tr.tag) != "tr":
                continue
            row = []
            for tc in tr:
                if _local_name(tc.tag) != "tc":
                    continue
                txt = " ".join(t.text.strip() for t in tc.iter() if _local_name(t.tag) == "t" and t.text and t.text.strip())
                row.append(txt)
            rows.append(row)
        tables.append(rows)
    return tables


def extract_fact_tokens(texts: list[str]) -> dict:
    combined = "\n".join(texts)
    nums = sorted({m.group(0) for m in NUMBER_RE.finditer(combined)})
    dates = sorted({m.group(0) for m in DATE_RE.finditer(combined)})
    to_confirm = sorted({m.group(0) for m in TO_CONFIRM_RE.finditer(combined)})
    return {
        "numbers": nums,
        "dates": dates,
        "to_confirm": to_confirm,
        "quotes": sorted({q for q in re.findall(r'"([^"]{6,120})"', combined)}),
        "sha256": hashlib.sha256(combined.encode("utf-8")).hexdigest()[:16],
    }


def inspect_pptx(pptx_path: Path, output_dir: Path | None = None) -> dict:
    """Inspect a .pptx non-destructively and optionally write extracted assets + facts.json."""
    pptx_path = Path(pptx_path)
    out = Path(output_dir) if output_dir else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "media").mkdir(exist_ok=True)

    with zipfile.ZipFile(pptx_path, "r") as zf:
        names = set(zf.namelist())
        slide_parts = _ordered_slide_parts(zf)
        slides_data = []
        all_texts: list[str] = []
        media_saved = []

        for mname in sorted(n for n in names if n.startswith("ppt/media/")):
            if out:
                dest = out / "media" / posixpath.basename(mname)
                dest.write_bytes(zf.read(mname))
                media_saved.append(str(dest))
            else:
                media_saved.append(mname)

        for idx, spart in enumerate(slide_parts, start=1):
            root = ET.fromstring(zf.read(spart))
            objects, transition = _parse_slide_objects(root)
            tables = _extract_tables(root)
            rels_part = posixpath.join(posixpath.dirname(spart), "_rels", posixpath.basename(spart) + ".rels")
            notes_text = ""
            charts = []
            if rels_part in names:
                rels_root = ET.fromstring(zf.read(rels_part))
                for rel in rels_root:
                    rtype = rel.attrib.get("Type", "")
                    target = _resolve_target(spart, rel.attrib.get("Target", ""))
                    if target not in names:
                        continue
                    if rtype.endswith("/notesSlide"):
                        nroot = ET.fromstring(zf.read(target))
                        notes_text = "\n".join(
                            t.text for t in nroot.iter() if _local_name(t.tag) == "t" and t.text
                        )
                    elif rtype.endswith("/chart"):
                        charts.append(_extract_chart_data(zf.read(target)))

            slide_texts = [o["text"] for o in objects if o["text"]]
            all_texts.extend(slide_texts)
            if notes_text:
                all_texts.append(notes_text)
            for c in charts:
                if c.get("title"):
                    all_texts.append(c["title"])
                for s in c.get("series", []):
                    all_texts.extend(str(v) for v in s.get("values", []))

            slides_data.append({
                "index": idx,
                "part": spart,
                "transition": transition,
                "morph_ids": [o["name"] for o in objects if o["name"].startswith("!!")],
                "objects": objects,
                "tables": tables,
                "charts": charts,
                "notes": notes_text,
            })

    facts = extract_fact_tokens(all_texts)
    report = {
        "source": str(pptx_path.resolve()),
        "slide_count": len(slides_data),
        "slides": slides_data,
        "media": media_saved,
        "facts": facts,
    }
    if out:
        (out / "extracted.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (out / "facts.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")
    return report


def _boxes_overlap(a: dict, b: dict, margin_emu: int = 12700) -> bool:
    ax1, ay1 = a["x"] + margin_emu, a["y"] + margin_emu
    ax2, ay2 = a["x"] + a["w"] - margin_emu, a["y"] + a["h"] - margin_emu
    bx1, by1 = b["x"] + margin_emu, b["y"] + margin_emu
    bx2, by2 = b["x"] + b["w"] - margin_emu, b["y"] + b["h"] - margin_emu
    return ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1


def _check_tag_order(root: ET.Element, allowed_order: list[str], label: str, errors: list[str]) -> None:
    positions = {name: i for i, name in enumerate(allowed_order)}
    last_pos = -1
    for child in list(root):
        name = _local_name(child.tag)
        if name in positions:
            pos = positions[name]
            if pos < last_pos:
                errors.append(f"{label}: element <{name}> appears out of ECMA-376 order.")
            last_pos = pos


def validate_pptx(pptx_path: Path, fact_ledger: dict | None = None) -> dict:
    """Validate OOXML integrity, Morph !! pairing, bounds/overlaps, and Fact Ledger parity."""
    pptx_path = Path(pptx_path)
    errors: list[str] = []
    warnings: list[str] = []
    morph_pairs: list[dict] = []
    to_confirm_items: list[str] = []
    editable_text_runs = 0
    all_texts: list[str] = []

    if not zipfile.is_zipfile(pptx_path):
        return {"valid": False, "errors": [f"{pptx_path} is not a valid ZIP/.pptx archive."], "warnings": [], "morph_pairs": [], "to_confirm": []}

    with zipfile.ZipFile(pptx_path, "r") as zf:
        names = set(zf.namelist())
        if "[Content_Types].xml" not in names:
            errors.append("Missing [Content_Types].xml.")
        if "ppt/presentation.xml" not in names:
            errors.append("Missing ppt/presentation.xml.")

        for name in sorted(names):
            if name.endswith((".xml", ".rels")):
                try:
                    raw = zf.read(name)
                    if b"<ns0:" in raw or b"<ns1:" in raw:
                        errors.append(f"{name}: contains auto-generated ElementTree ns0:/ns1: prefix.")
                    ET.fromstring(raw)
                except ET.ParseError as exc:
                    errors.append(f"{name}: malformed XML ({exc}).")

        for name in sorted(n for n in names if n.endswith(".rels")):
            source_part = "" if name == "_rels/.rels" else posixpath.join(
                posixpath.dirname(posixpath.dirname(name)),
                posixpath.basename(name)[:-5],
            )
            try:
                rels_root = ET.fromstring(zf.read(name))
            except ET.ParseError:
                continue
            for rel in rels_root:
                if rel.attrib.get("TargetMode") == "External":
                    continue
                target = rel.attrib.get("Target", "")
                if not target:
                    continue
                resolved = _resolve_target(source_part, target)
                if resolved not in names:
                    errors.append(f"{name}: broken relationship target '{target}' -> '{resolved}'.")

        if "ppt/presentation.xml" in names:
            try:
                pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
                _check_tag_order(pres_root, ALLOWED_PRESENTATION_ORDER, "ppt/presentation.xml", errors)
            except ET.ParseError:
                pass

        slide_parts = _ordered_slide_parts(zf)
        prev_morph_map: dict[str, str] = {}

        for idx, spart in enumerate(slide_parts, start=1):
            try:
                sroot = ET.fromstring(zf.read(spart))
            except ET.ParseError:
                continue
            _check_tag_order(sroot, ALLOWED_SLIDE_ORDER, spart, errors)
            objects, transition = _parse_slide_objects(sroot)

            # Check unique cNvPr IDs
            id_counts = Counter(o["id"] for o in objects if o["id"])
            for oid, count in id_counts.items():
                if count > 1:
                    errors.append(f"Slide {idx}: duplicate cNvPr id='{oid}'.")

            # Check unique !! Morph names on this slide
            morph_names = [o["name"] for o in objects if o["name"].startswith("!!")]
            m_counts = Counter(morph_names)
            for mname, count in m_counts.items():
                if count > 1:
                    errors.append(f"Slide {idx}: duplicate Morph name '{mname}' ({count} objects on same slide).")

            current_morph_map = {o["name"]: o["kind"] for o in objects if o["name"].startswith("!!")}

            # Morph transition checks
            if transition and transition.get("type") == "morph":
                if idx == 1:
                    errors.append("Slide 1 must not have a Morph transition (apply Morph to the destination slide).")
                dur = transition.get("duration_ms")
                if dur is not None and not (MORPH_MIN_MS <= dur <= MORPH_MAX_MS):
                    errors.append(f"Slide {idx}: Morph duration {dur}ms outside {MORPH_MIN_MS}-{MORPH_MAX_MS}ms.")
                if idx > 1:
                    matched = []
                    for mname, kind in current_morph_map.items():
                        if mname in prev_morph_map:
                            if prev_morph_map[mname] != kind:
                                errors.append(
                                    f"Slide {idx}: Morph pair '{mname}' type mismatch ({prev_morph_map[mname]} -> {kind})."
                                )
                            else:
                                matched.append(mname)
                    if not matched:
                        errors.append(f"Slide {idx}: Morph transition has no matching !! object on Slide {idx - 1}.")
                    morph_pairs.append({
                        "from_slide": idx - 1,
                        "to_slide": idx,
                        "option": transition.get("option", "byObject"),
                        "duration_ms": dur,
                        "matched_ids": sorted(matched),
                    })

            # Bounds, editable text, and overlap checks
            text_boxes = []
            for o in objects:
                if o["text"]:
                    editable_text_runs += 1
                    all_texts.append(o["text"])
                    to_confirm_items.extend(m.group(0) for m in TO_CONFIRM_RE.finditer(o["text"]))
                    if o["kind"] == "sp" and o["descr"] not in {"solo-container", "solo-background"}:
                        text_boxes.append(o)
                if o["w"] > 0 and o["h"] > 0:
                    if o["x"] < -12700 or o["y"] < -12700 or (o["x"] + o["w"]) > SLIDE_W_EMU + 12700 or (o["y"] + o["h"]) > SLIDE_H_EMU + 12700:
                        errors.append(f"Slide {idx}: object '{o['name'] or o['id']}' exceeds 16:9 canvas bounds.")

            for i in range(len(text_boxes)):
                for j in range(i + 1, len(text_boxes)):
                    if _boxes_overlap(text_boxes[i], text_boxes[j]):
                        errors.append(
                            f"Slide {idx}: overlapping text objects '{text_boxes[i]['name']}' and '{text_boxes[j]['name']}'."
                        )

            prev_morph_map = current_morph_map

            # Collect speaker notes text for [TO CONFIRM] & Fact Ledger
            rels_part = posixpath.join(posixpath.dirname(spart), "_rels", posixpath.basename(spart) + ".rels")
            if rels_part in names:
                rels_root = ET.fromstring(zf.read(rels_part))
                for rel in rels_root:
                    if rel.attrib.get("Type", "").endswith("/notesSlide"):
                        target = _resolve_target(spart, rel.attrib.get("Target", ""))
                        if target in names:
                            nroot = ET.fromstring(zf.read(target))
                            ntext = " ".join(t.text for t in nroot.iter() if _local_name(t.tag) == "t" and t.text)
                            all_texts.append(ntext)
                            to_confirm_items.extend(m.group(0) for m in TO_CONFIRM_RE.finditer(ntext))

        if editable_text_runs == 0:
            errors.append("Deck contains zero editable <a:t> text objects.")

    if fact_ledger:
        joined = "\n".join(all_texts)
        for num in fact_ledger.get("numbers", []):
            if str(num) not in joined:
                warnings.append(f"Fact Ledger number missing from PPTX: {num}")
        for dt in fact_ledger.get("dates", []):
            if str(dt) not in joined:
                warnings.append(f"Fact Ledger date missing from PPTX: {dt}")

    return {
        "valid": len(errors) == 0,
        "slide_count": len(slide_parts) if zipfile.is_zipfile(pptx_path) else 0,
        "editable_text_objects": editable_text_runs,
        "errors": errors,
        "warnings": warnings,
        "morph_pairs": morph_pairs,
        "to_confirm": sorted(set(to_confirm_items)),
    }
