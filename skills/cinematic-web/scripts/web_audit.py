#!/usr/bin/env python3
"""Zero-dependency HTML/CSS preservation, accessibility, resilience, and motion auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re

NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_#])(?:\$|€|£)?\d{1,3}(?:,\d{3})*(?:\.\d+)?(?:\+|%|x|X|k|K|m|M|b|B)?(?![A-Za-z0-9_])"
)
ANALYTICS_HINTS = ("gtag", "googletagmanager", "plausible", "posthog", "segment", "analytics", "data-domain", "umami", "fathom")
PURPLE_GRADIENT_RE = re.compile(
    r"linear-gradient\([^)]*(?:#(?:6366f1|7c3aed|8b5cf6|a855f7|9333ea|6d28d9)|purple|indigo|violet)[^)]*\)",
    re.IGNORECASE,
)


class _PageInspector(HTMLParser):
    """Collect links, forms, headings, scripts, videos, styles, and visible prose only.

    Ignores <svg> geometry attributes/data so Bézier path coordinates are never
    misclassified as invented numeric copy claims.
    """

    def __init__(self) -> None:
        super().__init__()
        self.links: list[dict] = []
        self.forms: list[dict] = []
        self.headings: list[int] = []
        self.analytics: set[str] = set()
        self.videos: list[dict] = []
        self.styles: list[str] = []
        self.text_chunks: list[str] = []
        self.missing_names: list[str] = []

        self._current_form: dict | None = None
        self._current_control: dict | None = None
        self._in_style = False
        self._in_script = False
        self._in_svg = False
        self._in_svg_text = False
        self._in_head = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): (v if v is not None else "") for k, v in attrs}
        t = tag.lower()

        if t == "head":
            self._in_head = True
        elif t == "style":
            self._in_style = True
        elif t == "script":
            self._in_script = True
            blob = " ".join([amap.get("src", ""), amap.get("data-domain", ""), amap.get("id", "")]).lower()
            for hint in ANALYTICS_HINTS:
                if hint in blob:
                    self.analytics.add(hint)
        elif t == "svg":
            self._in_svg = True
        elif t == "text" and self._in_svg:
            self._in_svg_text = True
        elif t == "a":
            self._current_control = {
                "tag": "a",
                "href": amap.get("href", ""),
                "label": amap.get("aria-label", "").strip(),
                "text": "",
                "has_img_alt": False,
            }
        elif t == "button":
            self._current_control = {
                "tag": "button",
                "label": amap.get("aria-label", "").strip(),
                "text": "",
                "has_img_alt": False,
            }
        elif t == "img" and self._current_control is not None and amap.get("alt", "").strip():
            self._current_control["has_img_alt"] = True
        elif t == "form":
            self._current_form = {"action": amap.get("action", ""), "inputs": []}
        elif t in ("input", "select", "textarea") and self._current_form is not None:
            name = amap.get("name", "")
            if name:
                self._current_form["inputs"].append(name)
        elif t == "video":
            self.videos.append({
                "muted": any(k.lower() == "muted" for k, _ in attrs),
                "playsinline": any(k.lower() == "playsinline" for k, _ in attrs),
                "poster": amap.get("poster", "").strip(),
            })
        elif re.fullmatch(r"h[1-6]", t):
            self.headings.append(int(t[1]))

        if amap.get("style"):
            self.styles.append(amap["style"])

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "head":
            self._in_head = False
        elif t == "style":
            self._in_style = False
        elif t == "script":
            self._in_script = False
        elif t == "svg":
            self._in_svg = False
            self._in_svg_text = False
        elif t == "text" and self._in_svg:
            self._in_svg_text = False
        elif t == "form" and self._current_form is not None:
            self.forms.append(self._current_form)
            self._current_form = None
        elif t in ("a", "button") and self._current_control is not None:
            ctrl = self._current_control
            self._current_control = None
            has_name = bool(ctrl["label"] or ctrl["text"].strip() or ctrl["has_img_alt"])
            if not has_name:
                self.missing_names.append(f"<{ctrl['tag']}> missing accessible name.")
            if ctrl["tag"] == "a" and ctrl["href"]:
                self.links.append({"href": ctrl["href"], "text": ctrl["text"].strip() or ctrl["label"]})

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.styles.append(data)
            return
        if self._in_script:
            low = data.lower()
            for hint in ANALYTICS_HINTS:
                if hint in low:
                    self.analytics.add(hint)
            return
        if self._in_head or (self._in_svg and not self._in_svg_text):
            return
        if self._current_control is not None:
            self._current_control["text"] += " " + data
        if data.strip():
            self.text_chunks.append(data.strip())


def _extract_numbers(text_chunks: list[str]) -> list[str]:
    joined = "\n".join(text_chunks)
    return sorted({m.group(0) for m in NUMBER_RE.finditer(joined)})


def snapshot_html(html_path: Path, output_path: Path | None = None) -> dict:
    """Create a preservation baseline JSON from an existing HTML page."""
    raw = Path(html_path).read_text(encoding="utf-8")
    inspector = _PageInspector()
    inspector.feed(raw)
    baseline = {
        "source": str(Path(html_path).resolve()),
        "links": sorted({lnk["href"] for lnk in inspector.links}),
        "forms": inspector.forms,
        "analytics": sorted(inspector.analytics),
        "headings": inspector.headings,
        "numbers": _extract_numbers(inspector.text_chunks),
    }
    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    return baseline


def _strip_guarded_blocks(css: str) -> list[str]:
    """Return CSS rule headers + bodies that set opacity: 0 without a JS/scripting guard."""
    unguarded: list[str] = []
    # Remove @keyframes blocks so keyframe 0%/from { opacity: 0 } is never flagged
    cleaned = re.sub(r"@keyframes\s+[^{]+\{(?:[^{}]|\{[^{}]*\})*\}", "", css, flags=re.IGNORECASE)
    for m in re.finditer(r"([^{};]+)\{([^{}]*opacity\s*:\s*0(?:\.0+)?\s*(?:;|!important|\}))", cleaned, flags=re.IGNORECASE):
        selector = m.group(1).strip()
        if any(tok in selector for tok in (".js-motion-ready", "[data-motion-ready]", ".is-hidden", "scripting")):
            continue
        if selector.startswith("@"):
            continue
        unguarded.append(selector)
    return unguarded


def verify_html(
    html_path: Path,
    css_paths: list[Path] | None = None,
    baseline: dict | None = None,
) -> dict:
    """Verify preservation parity, accessibility, no-JS resilience, and motion discipline."""
    raw = Path(html_path).read_text(encoding="utf-8")
    inspector = _PageInspector()
    inspector.feed(raw)
    css_parts = list(inspector.styles)
    for cp in css_paths or []:
        css_parts.append(Path(cp).read_text(encoding="utf-8"))
    css_blob = "\n".join(css_parts)

    errors: list[str] = []
    warnings: list[str] = []

    # 1. Baseline parity
    if baseline:
        cur_links = {lnk["href"] for lnk in inspector.links}
        for href in baseline.get("links", []):
            if href not in cur_links:
                errors.append(f"Preservation: dropped link '{href}'.")
        cur_form_map = {f.get("action", ""): set(f.get("inputs", [])) for f in inspector.forms}
        for bf in baseline.get("forms", []):
            act = bf.get("action", "")
            if act not in cur_form_map:
                errors.append(f"Preservation: dropped <form action='{act}'>.")
            else:
                for inp in bf.get("inputs", []):
                    if inp not in cur_form_map[act]:
                        errors.append(f"Preservation: dropped form input '{inp}' on action '{act}'.")
        for an in baseline.get("analytics", []):
            if an not in inspector.analytics:
                errors.append(f"Preservation: dropped analytics marker '{an}'.")

        base_nums = set(baseline.get("numbers", []))
        cur_nums = set(_extract_numbers(inspector.text_chunks))
        for n in sorted(base_nums - cur_nums):
            errors.append(f"Preservation: baseline number missing from visible copy: '{n}'.")
        for n in sorted(cur_nums - base_nums):
            errors.append(f"Truth lock: new unverified number in visible copy: '{n}'.")

    # 2. Accessibility & resilience
    headings = inspector.headings
    if not headings or headings[0] != 1:
        warnings.append("Heading order: page should start with an <h1>.")
    for prev, cur in zip(headings, headings[1:]):
        if cur > prev + 1:
            errors.append(f"Heading order skip: <h{prev}> followed directly by <h{cur}>.")
    errors.extend(inspector.missing_names)

    for idx, v in enumerate(inspector.videos, start=1):
        if not v["muted"]:
            errors.append(f"Video #{idx}: missing 'muted' attribute.")
        if not v["playsinline"]:
            errors.append(f"Video #{idx}: missing 'playsinline' attribute.")
        if not v["poster"]:
            errors.append(f"Video #{idx}: missing 'poster' attribute.")

    if css_blob:
        if "prefers-reduced-motion" not in css_blob:
            errors.append("Accessibility: missing @media (prefers-reduced-motion: reduce) fallback.")
        for sel in _strip_guarded_blocks(css_blob):
            errors.append(f"No-JS resilience: unguarded opacity:0 selector '{sel}' (gate with .js-motion-ready).")
        if not re.search(r"min-height\s*:\s*(?:4[4-9]|[5-9]\d|\d{3})px|min-height\s*:\s*(?:2\.7[5-9]|[3-9])rem", css_blob):
            warnings.append("Touch targets: no >= 44px min-height rule detected in CSS.")
        if PURPLE_GRADIENT_RE.search(css_blob):
            errors.append("Anti-slop: purple/indigo gradient detected in CSS.")
        if re.search(r"animation[^;]*(?:bounce|spin)[^;]*infinite", css_blob, re.IGNORECASE):
            errors.append("Motion rule: distracting infinite bounce/spin animation detected.")
        for m in re.finditer(r"transition(?:-duration)?\s*:[^;]*?(\d{4,})ms", css_blob, re.IGNORECASE):
            if int(m.group(1)) > 2000:
                warnings.append(f"Motion rule: transition duration {m.group(1)}ms exceeds 2000ms.")
        for m in re.finditer(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", css_blob, re.IGNORECASE):
            if float(m.group(1)) < 12:
                warnings.append(f"Readability: tiny font-size {m.group(1)}px (< 12px).")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "links_count": len(inspector.links),
        "forms_count": len(inspector.forms),
        "videos_count": len(inspector.videos),
        "visible_numbers": _extract_numbers(inspector.text_chunks),
    }


def build_parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    p_snap = sub.add_parser("snapshot", help="Capture baseline links, forms, analytics, headings, and numbers")
    p_snap.add_argument("html", type=Path)
    p_snap.add_argument("-o", "--output", type=Path, required=True)

    p_ver = sub.add_parser("verify", help="Verify upgraded HTML/CSS against baseline and accessibility/motion rules")
    p_ver.add_argument("html", type=Path)
    p_ver.add_argument("--css", type=Path, action="append", default=[])
    p_ver.add_argument("--baseline", type=Path, default=None)
    return cli


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "snapshot":
            print(json.dumps(snapshot_html(args.html, args.output), indent=2))
            return 0
        baseline = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
        res = verify_html(args.html, css_paths=args.css, baseline=baseline)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    except Exception as exc:  # pragma: no cover - CLI boundary
        print(json.dumps({"error": str(exc)}), indent=2)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
