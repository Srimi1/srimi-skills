#!/usr/bin/env python3
"""Zero-dependency CLI for solo-deck: inspect, build HTML/PPTX/PDF/thumbnails, validate, and audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from deck_audit import audit_deck
from deck_exports import build_contact_sheet, build_html_deck, build_pdf_preview
from pptx_ooxml import build_pptx, inspect_pptx, validate_pptx


def _emit(data: dict) -> None:
    print(json.dumps(data, indent=2), flush=True)


def _load_json(path: Path | None) -> dict | None:
    if path is None:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Extract slides, text, charts, notes, media, and facts.json from a .pptx")
    p_ins.add_argument("input", type=Path)
    p_ins.add_argument("--output-dir", type=Path, default=None)

    p_html = sub.add_parser("build-html", help="Build a live 1920x1080 HTML deck from deck-spec.json")
    p_html.add_argument("spec", type=Path)
    p_html.add_argument("-o", "--output", type=Path, required=True)

    p_pptx = sub.add_parser("build-pptx", help="Build an editable native-Morph .pptx from deck-spec.json")
    p_pptx.add_argument("spec", type=Path)
    p_pptx.add_argument("-o", "--output", type=Path, required=True)

    p_val = sub.add_parser("validate-pptx", help="Validate OOXML integrity, Morph !! pairs, bounds, and overlaps")
    p_val.add_argument("pptx", type=Path)
    p_val.add_argument("--fact-ledger", type=Path, default=None)

    p_pdf = sub.add_parser("build-pdf", help="Build a standalone 16:9 vector %PDF-1.4 preview from deck-spec.json")
    p_pdf.add_argument("spec", type=Path)
    p_pdf.add_argument("-o", "--output", type=Path, required=True)

    p_cs = sub.add_parser("contact-sheet", help="Build an offline HTML/SVG slide thumbnail contact sheet")
    p_cs.add_argument("spec", type=Path)
    p_cs.add_argument("-o", "--output", type=Path, required=True)

    p_aud = sub.add_parser("audit", help="Run Fact Ledger, [TO CONFIRM], WCAG contrast, anti-slop, and humanizer checks")
    p_aud.add_argument("html", type=Path, nargs="?", default=None)
    p_aud.add_argument("--pptx", type=Path, default=None)
    p_aud.add_argument("--spec", type=Path, default=None)
    p_aud.add_argument("--fact-ledger", type=Path, default=None)
    return cli


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "inspect":
            _emit(inspect_pptx(args.input, args.output_dir))
            return 0
        if args.command == "build-html":
            spec = _load_json(args.spec)
            _emit(build_html_deck(spec, args.output))
            return 0
        if args.command == "build-pptx":
            spec = _load_json(args.spec)
            _emit(build_pptx(spec, args.output, base_dir=args.spec.parent))
            return 0
        if args.command == "validate-pptx":
            res = validate_pptx(args.pptx, fact_ledger=_load_json(args.fact_ledger))
            _emit(res)
            return 0 if res["valid"] else 1
        if args.command == "build-pdf":
            spec = _load_json(args.spec)
            _emit(build_pdf_preview(spec, args.output))
            return 0
        if args.command == "contact-sheet":
            spec = _load_json(args.spec)
            _emit(build_contact_sheet(spec, args.output))
            return 0
        if args.command == "audit":
            res = audit_deck(
                html_path=args.html,
                pptx_path=args.pptx,
                spec=_load_json(args.spec),
                fact_ledger=_load_json(args.fact_ledger),
            )
            _emit(res)
            return 0 if res["passed"] else 1
    except Exception as exc:  # pragma: no cover - CLI boundary
        _emit({"error": str(exc)})
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
