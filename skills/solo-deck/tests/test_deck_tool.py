"""Offline unit tests for solo-deck's zero-dependency OOXML, PDF, HTML, and audit engine."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from deck_audit import audit_deck
from deck_exports import build_contact_sheet, build_html_deck, build_pdf_preview
from pptx_ooxml import build_pptx, inspect_pptx, validate_pptx


def make_12_slide_morph_spec() -> dict:
    """Build a realistic 12-slide Morph pitch deck fixture using verified/honest placeholders."""
    theme = {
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

    def mark(x, y, size, fs):
        return {
            "type": "shape", "shape": "roundRect", "radius": max(10, size * 0.2),
            "morph_id": "!!brand-mark", "x": x, "y": y, "w": size, "h": size,
            "fill": "#0F766E", "text": "N", "font_size": fs, "bold": True, "color": "#FFFFFF",
            "role": "icon",
        }

    slides = [
        {
            "id": "s1", "title": "Logo Reveal", "notes": "Cue: Pause briefly before advancing.",
            "elements": [mark(840, 420, 240, 96)],
        },
        {
            "id": "s2", "title": "Title Slide",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1400},
            "notes": "Source: User brief. Presenter contact marked [TO CONFIRM].",
            "elements": [
                mark(80, 72, 68, 30),
                {"type": "text", "x": 80, "y": 320, "w": 1400, "h": 110, "text": "Northbeam Ops", "font_size": 76, "bold": True},
                {"type": "text", "x": 80, "y": 440, "w": 1300, "h": 72, "text": "One clear checklist for weekly warehouse audits.", "font_size": 34, "color": "#475569"},
                {"type": "text", "x": 80, "y": 900, "w": 900, "h": 44, "text": "[TO CONFIRM: Presenter Name]  |  2026", "font_size": 22, "color": "#475569"},
            ],
        },
        {
            "id": "s3", "title": "Table of Contents",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1300},
            "notes": "Agenda overview.",
            "elements": [
                mark(80, 72, 56, 24),
                {"type": "text", "morph_id": "!!sec-num", "x": 80, "y": 260, "w": 120, "h": 90, "text": "01", "font_size": 60, "bold": True, "color": "#0F766E"},
                {"type": "text", "morph_id": "!!sec-title", "x": 220, "y": 270, "w": 760, "h": 70, "text": "Problem & Solution", "font_size": 44, "bold": True},
                {"type": "text", "x": 220, "y": 390, "w": 760, "h": 60, "text": "02   Product Demo & Use Cases", "font_size": 30, "color": "#475569"},
                {"type": "text", "x": 220, "y": 470, "w": 760, "h": 60, "text": "03   Model, Progress & Team", "font_size": 30, "color": "#475569"},
            ],
        },
        {
            "id": "s4", "title": "Problem",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1400},
            "notes": "Four concrete operational gaps.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "text", "morph_id": "!!sec-num", "x": 148, "y": 72, "w": 70, "h": 48, "text": "01", "font_size": 28, "bold": True, "color": "#0F766E"},
                {"type": "text", "morph_id": "!!sec-title", "x": 220, "y": 72, "w": 680, "h": 48, "text": "Problem & Solution", "font_size": 28, "bold": True},
                {"type": "card", "morph_id": "!!prob-1", "x": 80, "y": 240, "w": 840, "h": 280, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16},
                {"type": "text", "x": 120, "y": 290, "w": 740, "h": 48, "text": "Scattered spreadsheets", "font_size": 30, "bold": True},
                {"type": "text", "x": 120, "y": 356, "w": 740, "h": 90, "text": "Shift leads track stock counts across separate files each week.", "font_size": 24, "color": "#475569"},
                {"type": "card", "morph_id": "!!prob-2", "x": 1000, "y": 240, "w": 840, "h": 280, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16},
                {"type": "text", "x": 1040, "y": 290, "w": 740, "h": 48, "text": "Missed handoff notes", "font_size": 30, "bold": True},
                {"type": "text", "x": 1040, "y": 356, "w": 740, "h": 90, "text": "Exceptions buried in chat threads slow down morning checks.", "font_size": 24, "color": "#475569"},
                {"type": "card", "morph_id": "!!prob-3", "x": 80, "y": 580, "w": 840, "h": 280, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16},
                {"type": "text", "x": 120, "y": 630, "w": 740, "h": 48, "text": "Late reporting", "font_size": 30, "bold": True},
                {"type": "text", "x": 120, "y": 696, "w": 740, "h": 90, "text": "Managers only see audit gaps after the week closes.", "font_size": 24, "color": "#475569"},
                {"type": "card", "morph_id": "!!prob-4", "x": 1000, "y": 580, "w": 840, "h": 280, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16},
                {"type": "text", "x": 1040, "y": 630, "w": 740, "h": 48, "text": "Repeat data entry", "font_size": 30, "bold": True},
                {"type": "text", "x": 1040, "y": 696, "w": 740, "h": 90, "text": "Teams retype the same counts into summary slides.", "font_size": 24, "color": "#475569"},
            ],
        },
        {
            "id": "s5", "title": "Solution",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1500},
            "notes": "Four problem blocks converge into one shared workflow.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "text", "x": 80, "y": 170, "w": 1200, "h": 72, "text": "One audit workspace replaces four tools", "font_size": 48, "bold": True},
                {"type": "card", "morph_id": "!!prob-1", "x": 80, "y": 320, "w": 420, "h": 110, "fill": "#0F766E", "radius": 14, "text": "Shared Checklist", "font_size": 26, "bold": True, "color": "#FFFFFF"},
                {"type": "card", "morph_id": "!!step-1", "x": 580, "y": 320, "w": 1240, "h": 110, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 14, "text": "1. Capture counts once on any device", "font_size": 26, "color": "#0F172A"},
                {"type": "card", "morph_id": "!!step-2", "x": 580, "y": 480, "w": 1240, "h": 110, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 14, "text": "2. Flag mismatches before shift handoff", "font_size": 26, "color": "#0F172A"},
                {"type": "card", "morph_id": "!!step-3", "x": 580, "y": 640, "w": 1240, "h": 110, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 14, "text": "3. Export the weekly summary automatically", "font_size": 26, "color": "#0F172A"},
            ],
        },
        {
            "id": "s6", "title": "Product Demo",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1500},
            "notes": "Price not decided yet; kept explicit with [TO CONFIRM: Price / Offer].",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "card", "morph_id": "!!product-frame", "x": 80, "y": 210, "w": 1080, "h": 650, "fill": "#FFFFFF", "stroke": "#0F172A", "stroke_width": 2, "radius": 18},
                {"type": "table", "x": 130, "y": 290, "w": 980, "h": 340, "headers": ["Zone", "Count Status", "Owner"], "rows": [["Aisle A", "Verified", "Shift Lead"], ["Cold Bay", "Review", "Ops Lead"]]},
                {"type": "card", "morph_id": "!!step-1", "x": 1240, "y": 240, "w": 600, "h": 140, "fill": "#FFFFFF", "stroke": "#0D9488", "stroke_width": 2, "radius": 14, "text": "Guided mobile checklist", "font_size": 26, "bold": True},
                {"type": "card", "morph_id": "!!step-2", "x": 1240, "y": 420, "w": 600, "h": 140, "fill": "#FFFFFF", "stroke": "#0D9488", "stroke_width": 2, "radius": 14, "text": "Clear exception queue", "font_size": 26, "bold": True},
                {"type": "card", "morph_id": "!!step-3", "x": 1240, "y": 600, "w": 600, "h": 140, "fill": "#FFFFFF", "stroke": "#0D9488", "stroke_width": 2, "radius": 14, "text": "Offer: [TO CONFIRM: Price / Offer]", "font_size": 24, "color": "#0F766E"},
            ],
        },
        {
            "id": "s7", "title": "Target Customers and Use Cases",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1300},
            "notes": "No external market sizing supplied; using Target Customers instead of invented TAM/SAM/SOM.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "card", "morph_id": "!!product-frame", "x": 1680, "y": 64, "w": 160, "h": 72, "fill": "#FFFFFF", "stroke": "#0D9488", "stroke_width": 2, "radius": 10, "text": "App", "font_size": 20, "bold": True, "color": "#0F766E"},
                {"type": "text", "x": 80, "y": 180, "w": 1400, "h": 72, "text": "Target Customers and Use Cases", "font_size": 48, "bold": True},
                {"type": "card", "x": 80, "y": 310, "w": 560, "h": 420, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "Regional distributors\nWeekly cycle counts", "font_size": 26},
                {"type": "card", "x": 680, "y": 310, "w": 560, "h": 420, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "Cold-chain depots\nHandoff sign-off logs", "font_size": 26},
                {"type": "card", "x": 1280, "y": 310, "w": 560, "h": 420, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "Multi-site retail ops\nMonday review packs", "font_size": 26},
            ],
        },
        {
            "id": "s8", "title": "Unique Selling Point",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1400},
            "notes": "Product anchor returns from corner header.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "card", "morph_id": "!!product-frame", "x": 80, "y": 240, "w": 620, "h": 540, "fill": "#0F172A", "radius": 18, "text": "Built for floor teams", "font_size": 36, "bold": True, "color": "#FFFFFF"},
                {"type": "text", "x": 780, "y": 260, "w": 1000, "h": 110, "paragraphs": ["1. Works without re-training on spreadsheets"], "font_size": 30, "bold": True},
                {"type": "text", "x": 780, "y": 420, "w": 1000, "h": 110, "paragraphs": ["2. Tracks unresolved mismatches across shifts"], "font_size": 30, "bold": True},
                {"type": "text", "x": 780, "y": 580, "w": 1000, "h": 110, "paragraphs": ["3. Exports clean audit summaries in one click"], "font_size": 30, "bold": True},
            ],
        },
        {
            "id": "s9", "title": "Business Model",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1300},
            "notes": "No pricing or margin numbers invented.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "text", "x": 80, "y": 170, "w": 1200, "h": 72, "text": "How Northbeam Ops works commercially", "font_size": 46, "bold": True},
                {"type": "card", "x": 80, "y": 380, "w": 480, "h": 240, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "Who pays\nOperations managers", "font_size": 28},
                {"type": "line", "x": 580, "y": 500, "w": 120, "h": 0, "stroke": "#0D9488", "stroke_width": 4, "arrow_end": True},
                {"type": "card", "x": 720, "y": 380, "w": 480, "h": 240, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "What they pay for\n[TO CONFIRM: Subscription scope]", "font_size": 24},
                {"type": "line", "x": 1220, "y": 500, "w": 120, "h": 0, "stroke": "#0D9488", "stroke_width": 4, "arrow_end": True},
                {"type": "card", "x": 1360, "y": 380, "w": 480, "h": 240, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "How delivery works\nWeb app + onboarding guide", "font_size": 26},
            ],
        },
        {
            "id": "s10", "title": "Progress and Next Milestones",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1300},
            "notes": "Adaptive slide: no traction claimed; shows verified build stages and native chart.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "text", "x": 80, "y": 170, "w": 1400, "h": 72, "text": "Progress and Next Milestones", "font_size": 46, "bold": True},
                {"type": "chart", "x": 80, "y": 280, "w": 920, "h": 520, "chart_type": "bar", "title": "Checklist Milestones Complete (%)", "categories": ["Spec", "Prototype", "Pilot Prep", "Launch"], "series": [{"name": "Completion", "values": [100, 75, 25, 0]}]},
                {"type": "card", "x": 1080, "y": 300, "w": 760, "h": 460, "fill": "#FFFFFF", "stroke": "#CBD5E1", "stroke_width": 2, "radius": 16, "text": "Next 3 milestones\n[TO CONFIRM: Target dates]\n1. Finish mobile prototype\n2. Run first site walkthrough\n3. Confirm pricing offer", "font_size": 26, "align": "left"},
            ],
        },
        {
            "id": "s11", "title": "Team",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1300},
            "notes": "Initial circles used since no photos were supplied.",
            "elements": [
                mark(80, 72, 48, 22),
                {"type": "text", "x": 80, "y": 170, "w": 1000, "h": 72, "text": "Team", "font_size": 48, "bold": True},
                {"type": "shape", "shape": "ellipse", "x": 280, "y": 330, "w": 180, "h": 180, "fill": "#0F766E", "text": "AK", "font_size": 52, "bold": True, "color": "#FFFFFF", "role": "avatar"},
                {"type": "text", "x": 140, "y": 540, "w": 460, "h": 160, "text": "[TO CONFIRM: Founder 1]\nRole & proof point", "font_size": 24, "align": "center"},
                {"type": "shape", "shape": "ellipse", "x": 1040, "y": 330, "w": 180, "h": 180, "fill": "#0F172A", "text": "SR", "font_size": 52, "bold": True, "color": "#FFFFFF", "role": "avatar"},
                {"type": "text", "x": 900, "y": 540, "w": 460, "h": 160, "text": "[TO CONFIRM: Founder 2]\nRole & proof point", "font_size": 24, "align": "center"},
            ],
        },
        {
            "id": "s12", "title": "Closing and Questions",
            "transition": {"type": "morph", "option": "byObject", "duration_ms": 1500},
            "notes": "End on clear ask and contact placeholder.",
            "elements": [
                mark(860, 210, 200, 76),
                {"type": "text", "x": 160, "y": 460, "w": 1600, "h": 84, "text": "One clear checklist for weekly warehouse audits.", "font_size": 40, "bold": True, "align": "center"},
                {"type": "text", "x": 260, "y": 580, "w": 1400, "h": 72, "text": "Any Questions?", "font_size": 56, "bold": True, "color": "#0F766E", "align": "center"},
                {"type": "text", "x": 260, "y": 720, "w": 1400, "h": 60, "text": "Next step: 20-minute workflow review  |  [TO CONFIRM: Contact Email]", "font_size": 24, "color": "#475569", "align": "center"},
            ],
        },
    ]
    return {"title": "Northbeam Ops Pitch", "author": "Solo Deck Test", "company": "Northbeam Ops", "density": "low", "theme": theme, "slides": slides}


class SoloDeckTest(unittest.TestCase):
    def test_12_slide_morph_pipeline_roundtrip(self) -> None:
        spec = make_12_slide_morph_spec()
        with TemporaryDirectory(prefix="solo-deck-test-") as tmp:
            root = Path(tmp)
            pptx_out = root / "deck.pptx"
            html_out = root / "deck.html"
            pdf_out = root / "preview.pdf"
            cs_out = root / "thumbnails.html"

            built = build_pptx(spec, pptx_out)
            self.assertEqual(built["slides"], 12)
            self.assertEqual(built["charts"], 1)
            self.assertEqual(built["notes_slides"], 12)

            # Inspect round-trip
            info = inspect_pptx(pptx_out)
            self.assertEqual(info["slide_count"], 12)
            self.assertEqual(info["slides"][1]["transition"]["type"], "morph")
            self.assertEqual(info["slides"][1]["transition"]["duration_ms"], 1400)
            self.assertIn("!!brand-mark", info["slides"][0]["morph_ids"])
            self.assertEqual(len(info["slides"][9]["charts"]), 1)
            self.assertEqual(info["slides"][9]["charts"][0]["series"][0]["values"], [100.0, 75.0, 25.0, 0.0])
            self.assertIn("Price / Offer", info["slides"][5]["notes"])

            # Validate Morph OOXML, bounds, overlaps, relationships
            val = validate_pptx(pptx_out)
            self.assertTrue(val["valid"], f"Unexpected validation errors: {val['errors']}")
            self.assertEqual(len(val["morph_pairs"]), 11)
            self.assertIn("[TO CONFIRM: Price / Offer]", val["to_confirm"])

            # Export HTML, PDF, and thumbnail contact sheet
            build_html_deck(spec, html_out)
            self.assertIn("prefers-reduced-motion", html_out.read_text(encoding="utf-8"))

            pdf_info = build_pdf_preview(spec, pdf_out)
            pdf_bytes = pdf_out.read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertIn(b"/Count 12", pdf_bytes)
            self.assertIn(b"Northbeam Ops", pdf_bytes)
            self.assertEqual(pdf_info["pages"], 12)

            cs_info = build_contact_sheet(spec, cs_out)
            cs_text = cs_out.read_text(encoding="utf-8")
            self.assertEqual(cs_info["slides"], 12)
            self.assertGreaterEqual(cs_info["to_confirm_count"], 4)
            self.assertIn("Morph 1400ms", cs_text)

            # Full audit passes cleanly
            aud = audit_deck(html_path=html_out, pptx_path=pptx_out, spec=spec)
            self.assertTrue(aud["passed"], f"Unexpected audit errors: {aud['errors']}")
            self.assertEqual(aud["humanizer_hits"], [])

    def test_validate_catches_morph_and_ooxml_defects(self) -> None:
        with TemporaryDirectory(prefix="solo-deck-bad-") as tmp:
            root = Path(tmp)
            bad_spec = {
                "title": "Bad Deck",
                "slides": [
                    {
                        "title": "One",
                        "elements": [
                            {"type": "shape", "morph_id": "!!dup", "x": 100, "y": 100, "w": 200, "h": 100, "fill": "#0D9488", "text": "A"},
                            {"type": "shape", "morph_id": "!!dup", "x": 400, "y": 100, "w": 200, "h": 100, "fill": "#0D9488", "text": "B"},
                            {"type": "text", "x": 1800, "y": 100, "w": 400, "h": 80, "text": "Overflow"},
                        ],
                    },
                    {
                        "title": "Two",
                        "transition": {"type": "morph", "option": "byObject", "duration_ms": 400},
                        "elements": [
                            {"type": "shape", "morph_id": "!!unpaired", "x": 100, "y": 100, "w": 200, "h": 100, "fill": "#0D9488", "text": "C"},
                        ],
                    },
                ],
            }
            bad_pptx = root / "bad.pptx"
            build_pptx(bad_spec, bad_pptx)
            res = validate_pptx(bad_pptx)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            self.assertIn("duplicate Morph name '!!dup'", joined)
            self.assertIn("exceeds 16:9 canvas bounds", joined)
            self.assertIn("400ms", joined)
            self.assertIn("no matching !! object", joined)

            # Corrupt a .rels target
            broken_rels = root / "broken.pptx"
            with zipfile.ZipFile(bad_pptx, "r") as zin, zipfile.ZipFile(broken_rels, "w") as zout:
                for item in zin.infolist():
                    data = zin.read(item.filename)
                    if item.filename == "ppt/slides/_rels/slide1.xml.rels":
                        data = data.replace(b"slideLayout1.xml", b"missingLayout.xml")
                    zout.writestr(item, data)
            r2 = validate_pptx(broken_rels)
            self.assertFalse(r2["valid"])
            self.assertTrue(any("broken relationship target" in e for e in r2["errors"]))

    def test_contact_sheet_escapes_html_and_audit_catches_slop(self) -> None:
        with TemporaryDirectory(prefix="solo-deck-audit-") as tmp:
            root = Path(tmp)
            spec = {
                "title": "<script>xss()</script>",
                "slides": [{"title": "Dirty", "elements": [{"type": "text", "x": 100, "y": 100, "w": 800, "h": 100, "text": "Lorem ipsum"}]}],
            }
            cs = root / "cs.html"
            build_contact_sheet(spec, cs)
            self.assertNotIn("<script>xss()</script>", cs.read_text(encoding="utf-8"))

            dirty_html = root / "dirty.html"
            dirty_html.write_text(
                "<html><head><style>.hero{background:linear-gradient(90deg,#6366f1,#9333ea);}</style></head>"
                "<body><div class='slide'><p style='color:#999999;background:#FFFFFF;font-size:16px;'>"
                "We delve into a game-changer: not just an app, it's 999% faster. Lorem ipsum.</p></div></body></html>",
                encoding="utf-8",
            )
            aud = audit_deck(
                html_path=dirty_html,
                fact_ledger={"numbers": ["42%"], "strict_numbers": True},
            )
            self.assertFalse(aud["passed"])
            joined = "\n".join(aud["errors"])
            self.assertIn("purple/indigo gradient", joined)
            self.assertIn("Contrast failure", joined)
            self.assertIn("Lorem ipsum", joined)
            self.assertIn("missing required number '42%'", joined)
            self.assertIn("unverified number(s) introduced: 999%", joined)
            self.assertGreaterEqual(len(aud["humanizer_hits"]), 2)

    def test_cli_smoke(self) -> None:
        spec = make_12_slide_morph_spec()
        with TemporaryDirectory(prefix="solo-deck-cli-") as tmp:
            root = Path(tmp)
            spec_path = root / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            pptx_path = root / "out.pptx"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "deck_tool.py"), "build-pptx", str(spec_path), "-o", str(pptx_path)],
                capture_output=True, text=True, timeout=15, check=True,
            )
            self.assertEqual(json.loads(proc.stdout)["slides"], 12)
            val = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "deck_tool.py"), "validate-pptx", str(pptx_path)],
                capture_output=True, text=True, timeout=15, check=True,
            )
            self.assertTrue(json.loads(val.stdout)["valid"])


if __name__ == "__main__":
    unittest.main()
