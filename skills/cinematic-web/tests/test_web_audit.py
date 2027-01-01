"""Offline unit tests for cinematic-web's zero-dependency web_audit.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from web_audit import snapshot_html, verify_html

BASELINE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>MySite</title>
  <script defer data-domain="example.com" src="https://plausible.io/js/script.js"></script>
</head>
<body>
  <header><a href="/login">Log in</a></header>
  <main>
    <h1>Know what to learn next.</h1>
    <p>Upload one resume to spot 3 skill gaps in plain English.</p>
    <form action="/signup"><input name="email" type="email"><button>Start</button></form>
  </main>
  <footer><a href="/privacy">Privacy</a><a href="/terms">Terms</a></footer>
</body>
</html>
"""

CLEAN_UPGRADED_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>MySite</title>
  <script>document.documentElement.classList.add('js-motion-ready');</script>
  <script defer data-domain="example.com" src="https://plausible.io/js/script.js"></script>
</head>
<body>
  <header><a href="/login">Log in</a></header>
  <main>
    <section class="cw-track" data-cw-track>
      <div class="cw-sticky">
        <div class="cw-camera">
          <h1>Know what to learn next.</h1>
          <p>Upload one resume to spot 3 skill gaps in plain English.</p>
        </div>
        <svg viewBox="0 0 1200 600" aria-hidden="true">
          <path class="cw-path" pathLength="1" d="M 120 440 C 320 120, 680 510, 980 210"/>
          <circle class="cw-node--known" cx="120" cy="440" r="14"/>
          <circle class="cw-node--gap" cx="980" cy="210" r="14"/>
        </svg>
      </div>
    </section>
    <section>
      <h2>Sample report</h2>
      <video muted playsinline preload="none" poster="/assets/hero-poster.webp" aria-hidden="true"></video>
      <form action="/signup"><input name="email" type="email"><button class="cw-cta">Start</button></form>
    </section>
  </main>
  <footer><a href="/privacy">Privacy</a><a href="/terms">Terms</a></footer>
</body>
</html>
"""

CLEAN_CSS = """
.js-motion-ready .cw-reveal { opacity: 0; transform: translate3d(0, 18px, 0); }
.cw-cta { min-height: 48px; transition: transform 320ms ease-out; }
.cw-path { stroke-dasharray: 1; stroke-dashoffset: calc(1 - var(--p, 1)); }
@keyframes cw-gap-pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.55; } }
@media (prefers-reduced-motion: reduce) {
  .js-motion-ready .cw-reveal { opacity: 1 !important; transform: none !important; }
  .cw-path { stroke-dashoffset: 0 !important; }
}
"""


class WebAuditTest(unittest.TestCase):
    def test_clean_5_act_upgrade_passes_and_ignores_svg_coords(self) -> None:
        with TemporaryDirectory(prefix="cinematic-web-ok-") as tmp:
            root = Path(tmp)
            orig = root / "orig.html"
            upg = root / "upg.html"
            css = root / "styles.css"
            orig.write_text(BASELINE_HTML, encoding="utf-8")
            upg.write_text(CLEAN_UPGRADED_HTML, encoding="utf-8")
            css.write_text(CLEAN_CSS, encoding="utf-8")

            baseline = snapshot_html(orig, root / "baseline.json")
            self.assertIn("/privacy", baseline["links"])
            self.assertEqual(baseline["numbers"], ["3"])
            self.assertIn("plausible", baseline["analytics"])

            res = verify_html(upg, css_paths=[css], baseline=baseline)
            self.assertTrue(res["passed"], f"Unexpected errors: {res['errors']}")
            # SVG Bézier coordinates 120, 440, 980, 210 must NOT appear in visible_numbers
            self.assertEqual(res["visible_numbers"], ["3"])

    def test_verify_catches_dropped_links_invented_metrics_and_a11y_traps(self) -> None:
        with TemporaryDirectory(prefix="cinematic-web-bad-") as tmp:
            root = Path(tmp)
            orig = root / "orig.html"
            bad = root / "bad.html"
            css = root / "bad.css"
            orig.write_text(BASELINE_HTML, encoding="utf-8")
            baseline = snapshot_html(orig)

            bad.write_text(
                "<html><body><h1>Title</h1><h3>Skipped Heading</h3>"
                "<p>Trusted by 10,000+ users.</p>"
                "<video autoplay></video>"
                "<a href='/only'></a></body></html>",
                encoding="utf-8",
            )
            css.write_text(
                ".hero { opacity: 0; background: linear-gradient(90deg, #6366f1, #8b5cf6); }"
                ".orb { animation: bounce 1s infinite; }",
                encoding="utf-8",
            )
            res = verify_html(bad, css_paths=[css], baseline=baseline)
            self.assertFalse(res["passed"])
            joined = "\n".join(res["errors"])
            self.assertIn("dropped link '/privacy'", joined)
            self.assertIn("dropped <form action='/signup'>", joined)
            self.assertIn("dropped analytics marker 'plausible'", joined)
            self.assertIn("new unverified number in visible copy: '10,000+'", joined)
            self.assertIn("Heading order skip: <h1> followed directly by <h3>", joined)
            self.assertIn("<a> missing accessible name", joined)
            self.assertIn("missing 'muted'", joined)
            self.assertIn("missing 'playsinline'", joined)
            self.assertIn("missing 'poster'", joined)
            self.assertIn("prefers-reduced-motion", joined)
            self.assertIn("unguarded opacity:0 selector '.hero'", joined)
            self.assertIn("purple/indigo gradient", joined)
            self.assertIn("infinite bounce/spin", joined)

    def test_cli_smoke(self) -> None:
        with TemporaryDirectory(prefix="cinematic-web-cli-") as tmp:
            root = Path(tmp)
            orig = root / "orig.html"
            upg = root / "upg.html"
            css = root / "styles.css"
            base = root / "base.json"
            orig.write_text(BASELINE_HTML, encoding="utf-8")
            upg.write_text(CLEAN_UPGRADED_HTML, encoding="utf-8")
            css.write_text(CLEAN_CSS, encoding="utf-8")

            subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "web_audit.py"), "snapshot", str(orig), "-o", str(base)],
                check=True, capture_output=True, text=True, timeout=15,
            )
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "web_audit.py"), "verify", str(upg), "--css", str(css), "--baseline", str(base)],
                check=True, capture_output=True, text=True, timeout=15,
            )
            self.assertTrue(json.loads(proc.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()
