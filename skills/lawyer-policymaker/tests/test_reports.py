from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from policy_reports import render_html, render_markdown


def session_fixture():
    return {
        "id": "session-1",
        "title": "Privacy <script>bad()</script>",
        "created_at": "2026-12-30T10:00:00+00:00",
        "updated_at": "2026-12-30T10:02:00+00:00",
        "turns": [{
            "id": "turn-1",
            "created_at": "2026-12-30T10:01:00+00:00",
            "question": "Check <img src=x onerror=alert(1)>?",
            "context": "Verified client-side parsing.",
            "judge_models": ["demo/reg", "demo/growth"],
            "customer_model": "demo/customer",
            "chair_model": "demo/chair",
            "comfort_threshold": 7,
            "status": "complete",
            "stages": {s: {"status": "complete"} for s in ("proposals", "reviews", "customer", "chair")},
            "proposals": [
                {"model": "demo/reg", "requested_model": "demo/reg", "angle_label": "Regulatory Judge", "text": "Notice + consent."},
                {"model": "demo/growth", "requested_model": "demo/growth", "angle_label": "Growth Judge", "text": "Plain English.\n```\n<script>x</script>"},
            ],
            "reviews": [{
                "model": "demo/reg", "requested_model": "demo/reg", "valid": True,
                "scores": {}, "ballot": ["Proposal B", "Proposal A"],
                "text": "Proposal B is clearer.",
            }],
            "label_to_model": {"Proposal A": "demo/reg", "Proposal B": "demo/growth"},
            "standings": [{
                "label": "Proposal B", "model": "demo/growth", "average_rank": 1.0, "average_score": 8.8,
                "criteria_averages": {"legal": 8.0, "accuracy": 9.0, "growth": 9.0, "clarity": 9.0, "comfort": 9.0},
                "votes": 1,
            }],
            "customer_audit": {
                "model": "demo/customer", "requested_model": "demo/customer", "valid": True,
                "comfort_score": 4, "preferred_proposal": None, "dealbreakers": ["Hidden retention <script>y</script>"],
                "verdict": "NOT_APPLICABLE", "text": "I cannot accept hidden retention.",
            },
            "applicability": {
                "status": "not_applicable", "passed": False, "comfort_score": 4, "threshold": 7,
                "verdict": "NOT_APPLICABLE", "preferred_proposal": None,
                "dealbreakers": ["Hidden retention <script>y</script>"],
                "summary": "Customer Seat vetoed the policy.",
            },
            "chair": {"model": "demo/chair", "requested_model": "demo/chair", "text": "BLOCKED — NOT APPLICABLE"},
            "errors": [],
        }],
    }


class ReportTests(unittest.TestCase):
    def test_html_renders_veto_gate_and_escapes_markup(self):
        html = render_html(session_fixture())
        self.assertIn("NOT APPLICABLE — VETOED", html)
        self.assertIn("gate-not_applicable", html)
        self.assertIn("Proposal B (demo/growth) is clearer.", html)
        self.assertIn("&lt;script&gt;y&lt;/script&gt;", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)

    def test_markdown_fences_raw_content_and_records_dealbreakers(self):
        md = render_markdown(session_fixture())
        self.assertIn("NOT APPLICABLE — VETOED", md)
        self.assertIn("Hidden retention <script>y</script>", md)
        self.assertIn("````text\nGrowth Judge · demo/growth\n\nPlain English.\n```\n<script>x</script>\n````", md)

    def test_empty_session_exports_cleanly(self):
        data = session_fixture()
        data["turns"] = []
        for renderer in (render_html, render_markdown):
            self.assertIn("No turns were recorded.", renderer(data))


if __name__ == "__main__":
    unittest.main()
