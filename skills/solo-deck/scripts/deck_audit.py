"""Deterministic Fact Ledger, [TO CONFIRM], WCAG contrast, anti-slop, and humanizer auditor."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re

from pptx_ooxml import NUMBER_RE, TO_CONFIRM_RE, inspect_pptx, validate_pptx

SLOP_PLACEHOLDER_PATTERNS = [
    re.compile(r"\blorem ipsum\b", re.IGNORECASE),
    re.compile(r"\bdolor sit amet\b", re.IGNORECASE),
    re.compile(r"\b(?:TODO|TBD)\b"),
    re.compile(r"\[insert\b", re.IGNORECASE),
    re.compile(r"\bplaceholder text\b", re.IGNORECASE),
]

AI_CLICHE_PATTERNS = [
    (re.compile(r"\bdelve\b", re.IGNORECASE), "Stock AI verb: 'delve'"),
    (re.compile(r"\btapestry\b", re.IGNORECASE), "Stock AI noun: 'tapestry'"),
    (re.compile(r"\btestament to\b", re.IGNORECASE), "Inflated phrase: 'testament to'"),
    (re.compile(r"\bgame[- ]chang(?:er|ing)\b", re.IGNORECASE), "Empty superlative: 'game-changer'"),
    (re.compile(r"\bseamlessly\b", re.IGNORECASE), "Hype adverb: 'seamlessly'"),
    (re.compile(r"\bunlock the power\b", re.IGNORECASE), "Promo cliché: 'unlock the power'"),
    (re.compile(r"\bin today'?s fast[- ]paced\b", re.IGNORECASE), "Staged opener: 'in today's fast-paced'"),
    (re.compile(r"\bnot just\b.{1,60}\bit'?s\b", re.IGNORECASE), "Formulaic contrast: 'not just X, it's Y'"),
    (re.compile(r"\bnot only\b.{1,60}\bbut also\b", re.IGNORECASE), "Formulaic contrast: 'not only X, but also Y'"),
    (re.compile(r"\bwe'?re thrilled to\b", re.IGNORECASE), "Fake enthusiasm opener"),
]

PURPLE_GRADIENT_RE = re.compile(
    r"linear-gradient\([^)]*(?:#(?:6366f1|7c3aed|8b5cf6|a855f7|9333ea|6d28d9)|purple|indigo|violet)[^)]*\)",
    re.IGNORECASE,
)


def _luminance(hex_color: str) -> float | None:
    val = str(hex_color).strip().lstrip("#")
    if len(val) == 3:
        val = "".join(c * 2 for c in val)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", val):
        return None
    channels = []
    for i in (0, 2, 4):
        c = int(val[i : i + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str, bg: str) -> float | None:
    l1, l2 = _luminance(fg), _luminance(bg)
    if l1 is None or l2 is None:
        return None
    bright, dark = max(l1, l2), min(l1, l2)
    return (bright + 0.05) / (dark + 0.05)


class _VisibleTextParser(HTMLParser):
    """Extract prose text & inline CSS without counting SVG path coordinates as numbers."""

    def __init__(self) -> None:
        super().__init__()
        self._ignore_depth = 0
        self._in_style = False
        self._in_svg = False
        self._in_svg_text = False
        self._card_stack: list[bool] = []
        self.max_card_depth = 0
        self.styles: list[str] = []
        self.text_chunks: list[str] = []
        self.slide_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = (attr_map.get("class") or "").split()
        if "slide" in cls:
            self.slide_count += 1
        if tag in ("script",):
            self._ignore_depth += 1
        elif tag == "style":
            self._in_style = True
        elif tag == "svg":
            self._in_svg = True
        elif tag == "text" and self._in_svg:
            self._in_svg_text = True
        if tag in ("div", "section", "article"):
            is_card = "card" in cls or "el-card" in cls
            self._card_stack.append(is_card)
            depth = sum(1 for flag in self._card_stack if flag)
            self.max_card_depth = max(self.max_card_depth, depth)
        style_attr = attr_map.get("style")
        if style_attr:
            self.styles.append(style_attr)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script",) and self._ignore_depth > 0:
            self._ignore_depth -= 1
        elif tag == "style":
            self._in_style = False
        elif tag == "svg":
            self._in_svg = False
            self._in_svg_text = False
        elif tag == "text" and self._in_svg:
            self._in_svg_text = False
        if tag in ("div", "section", "article") and self._card_stack:
            self._card_stack.pop()

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0:
            return
        if self._in_style:
            self.styles.append(data)
            return
        if self._in_svg and not self._in_svg_text:
            return
        if data.strip():
            self.text_chunks.append(data.strip())


def audit_deck(
    html_path: Path | None = None,
    pptx_path: Path | None = None,
    spec: dict | None = None,
    fact_ledger: dict | None = None,
) -> dict:
    """Run deterministic Fact Ledger, [TO CONFIRM], WCAG contrast, anti-slop, and humanizer checks."""
    errors: list[str] = []
    warnings: list[str] = []
    texts: list[str] = []
    css_blob = ""
    slide_count = 0

    if html_path is not None:
        raw_html = Path(html_path).read_text(encoding="utf-8")
        parser = _VisibleTextParser()
        parser.feed(raw_html)
        texts.extend(parser.text_chunks)
        css_blob = "\n".join(parser.styles)
        slide_count = max(slide_count, parser.slide_count)

        if "prefers-reduced-motion" not in css_blob:
            warnings.append("HTML deck lacks @media (prefers-reduced-motion: reduce).")
        if PURPLE_GRADIENT_RE.search(css_blob):
            errors.append("Anti-slop: purple/indigo gradient detected in CSS.")
        if parser.max_card_depth >= 3:
            errors.append(f"Anti-slop: nested card depth {parser.max_card_depth} (>= 3).")
        for m in re.finditer(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", css_blob):
            val = float(m.group(1))
            if val < 12:
                warnings.append(f"Tiny font-size detected: {val:g}px (< 12px).")

        # Check explicit inline color/background contrast pairs
        for style_str in parser.styles:
            cm = re.search(r"(?:^|;)\s*color\s*:\s*(#[0-9A-Fa-f]{3,6})", style_str)
            bm = re.search(r"(?:^|;)\s*background(?:-color)?\s*:\s*(#[0-9A-Fa-f]{3,6})", style_str)
            if cm and bm:
                ratio = contrast_ratio(cm.group(1), bm.group(1))
                fs_m = re.search(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", style_str)
                is_large = bool(fs_m and float(fs_m.group(1)) >= 32)
                threshold = 3.0 if is_large else 4.5
                if ratio is not None and ratio < threshold:
                    errors.append(
                        f"Contrast failure: {cm.group(1)} on {bm.group(1)} is {ratio:.2f}:1 (< {threshold}:1)."
                    )

    if spec is not None:
        theme = spec.get("theme") or {}
        if theme.get("ink") and theme.get("bg"):
            ratio = contrast_ratio(theme["ink"], theme["bg"])
            if ratio is not None and ratio < 4.5:
                errors.append(f"Theme ink/bg contrast failure: {ratio:.2f}:1 (< 4.5:1).")
        slide_count = max(slide_count, len(spec.get("slides") or []))
        for s in spec.get("slides") or []:
            if s.get("notes"):
                texts.append(str(s["notes"]))
            for el in s.get("elements") or []:
                if el.get("text"):
                    texts.append(str(el["text"]))
                for p in el.get("paragraphs") or []:
                    texts.append(str(p))

    pptx_validation = None
    if pptx_path is not None:
        pptx_validation = validate_pptx(Path(pptx_path), fact_ledger=fact_ledger)
        if not pptx_validation["valid"]:
            errors.extend(f"PPTX: {e}" for e in pptx_validation["errors"])
        warnings.extend(f"PPTX: {w}" for w in pptx_validation["warnings"])
        inspected = inspect_pptx(Path(pptx_path))
        slide_count = max(slide_count, inspected["slide_count"])
        for s in inspected["slides"]:
            if s.get("notes"):
                texts.append(str(s["notes"]))
            for o in s.get("objects", []):
                if o.get("text"):
                    texts.append(str(o["text"]))

    joined = "\n".join(texts)
    to_confirm = sorted({m.group(0) for m in TO_CONFIRM_RE.finditer(joined)})

    for pat in SLOP_PLACEHOLDER_PATTERNS:
        m = pat.search(joined)
        if m:
            errors.append(f"Unlabelled placeholder text detected: '{m.group(0)}'.")

    humanizer_hits = []
    for pat, label in AI_CLICHE_PATTERNS:
        m = pat.search(joined)
        if m:
            humanizer_hits.append(f"{label} ('{m.group(0)}')")
    if humanizer_hits:
        warnings.extend(f"Humanizer: {h}" for h in humanizer_hits)

    # Fact Ledger parity & invented-number check (only when fact_ledger supplied)
    if fact_ledger is not None:
        allowed_nums = {str(n).strip() for n in fact_ledger.get("numbers", [])}
        # Allow slide indices 1..N and zero-padded slide labels 01..N
        for i in range(1, max(2, slide_count + 1)):
            allowed_nums.add(str(i))
            allowed_nums.add(f"{i:02d}")
        for num in fact_ledger.get("numbers", []):
            if str(num) not in joined:
                errors.append(f"Fact Ledger: missing required number '{num}'.")
        for dt in fact_ledger.get("dates", []):
            if str(dt) not in joined:
                errors.append(f"Fact Ledger: missing required date '{dt}'.")
        for q in fact_ledger.get("quotes", []):
            if str(q) not in joined:
                errors.append(f"Fact Ledger: missing required quote \"{q}\".")
        if fact_ledger.get("strict_numbers", False):
            found_nums = {m.group(0) for m in NUMBER_RE.finditer(joined)}
            invented = sorted(found_nums - allowed_nums)
            if invented:
                errors.append(f"Fact Ledger: unverified number(s) introduced: {', '.join(invented)}.")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "to_confirm": to_confirm,
        "humanizer_hits": humanizer_hits,
        "pptx_validation": pptx_validation,
    }
