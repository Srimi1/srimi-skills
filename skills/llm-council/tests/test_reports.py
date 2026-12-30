import sys
from pathlib import Path
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from council_reports import render_html, render_markdown


def conversation_fixture():
    return {
        "id": "conversation-id",
        "title": "Roadmap <script>unsafe()</script>",
        "created_at": "2026-12-21T11:00:00+00:00",
        "updated_at": "2026-12-21T11:03:00+00:00",
        "turns": [{
            "id": "turn-1",
            "created_at": "2026-12-21T11:01:00+00:00",
            "question": "Can we test <img src=x onerror=alert(1)>?",
            "context": "Only this detail belongs in the round.",
            "models": ["demo/alpha", "demo/beta"],
            "chairman_model": "demo/chair",
            "status": "partial",
            "stages": {"answers": {"status": "complete"}, "reviews": {"status": "partial"},
                       "chairman": {"status": "complete"}},
            "answers": [
                {"model": "demo/alpha-v2", "requested_model": "demo/alpha", "text": "Start with a narrow test."},
                {"model": "demo/beta", "requested_model": "demo/beta", "text": "Compare two short trials."},
            ],
            "reviews": [
                {"model": "demo/alpha-v2", "requested_model": "demo/alpha", "valid": True,
                 "ballot": ["Response B", "Response A"], "text": "Response A is narrower. Response B is clearer."},
                {"model": None, "requested_model": "demo/beta", "valid": False, "ballot": ["Response A"],
                 "text": "Response A is enough.\n```\n<script>unsafe()</script>",
                 "error": "Ballot omits an answer."},
            ],
            "label_to_model": {"Response A": "demo/alpha-v2", "Response B": "demo/beta"},
            "standings": [
                {"label": "Response B", "model": "demo/beta", "average_rank": 1.0, "votes": 1},
                {"label": "Response A", "model": "demo/alpha-v2", "average_rank": 2.0, "votes": 1},
            ],
            "chairman": {"model": "demo/chair", "requested_model": "demo/chair", "text": "Use two short trials."},
            "errors": [{"stage": "reviews", "model": "demo/beta", "message": "Ballot omits an answer."}],
        }],
    }


class ReportTests(unittest.TestCase):
    def test_html_keeps_inspectable_evidence_without_active_markup(self):
        report = render_html(conversation_fixture())
        self.assertIn("<details>", report)
        self.assertIn("Response A (demo/alpha-v2) is narrower.", report)
        self.assertIn("Response A is narrower.", report)
        self.assertIn("Ballot omits an answer.", report)
        self.assertIn("demo/beta (returned model unavailable)", report)
        self.assertIn("<td>1.00</td><td>1</td>", report)
        self.assertIn("Use two short trials.", report)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", report)
        self.assertNotIn("<script>", report)
        self.assertNotIn("<img", report)

    def test_markdown_fences_raw_content_and_keeps_parsed_ballots(self):
        report = render_markdown(conversation_fixture())
        self.assertIn("1. Response B (demo/beta)\n2. Response A (demo/alpha-v2)", report)
        self.assertIn("Response B · demo/beta · mean rank 1.00 · 1 votes", report)
        self.assertIn("````text\nResponse A is enough.\n```\n<script>unsafe()</script>\n````", report)
        self.assertIn("### Run issues", report)
        self.assertIn("Only this detail belongs in the round.", report)

    def test_empty_and_failed_history_still_exports(self):
        saved = conversation_fixture()
        turn = saved["turns"][0]
        saved["turns"] = []
        for renderer in (render_html, render_markdown):
            self.assertIn("No turns were recorded.", renderer(saved))

        saved["turns"] = [turn]
        turn.update(answers=[], reviews=[], standings=[], chairman=None,
                    standings_note="No responses returned.", status="failed")
        for renderer in (render_html, render_markdown):
            report = renderer(saved)
            self.assertIn("No responses returned.", report)
            self.assertIn("Configured chairman: demo/chair", report)


if __name__ == "__main__":
    unittest.main()
