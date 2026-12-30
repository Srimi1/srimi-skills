"""Offline tests for requests at the OpenRouter adapter boundary."""

import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import council_engine
    import council_runtime


SETTINGS = {
    "models": ["test/alpha", "test/beta"],
    "chairman_model": "test/chair",
    "title_model": "test/title",
    "timeout_seconds": 12,
    "max_output_tokens": 512,
}
FAKE_KEY = "fixture-credential"


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        self.settings = council_runtime.Settings.parse(SETTINGS)
        self.provider = council_runtime.OpenRouter(FAKE_KEY, self.settings)
        opener = patch("council_runtime.build_opener")
        self.addCleanup(opener.stop)
        self.open = opener.start().return_value.open

    def reply(self, value):
        return io.BytesIO(json.dumps(value).encode("utf-8"))

    def test_catalog_preflight_uses_unauthenticated_get_and_checks_required_models(self):
        self.open.return_value = self.reply({"data": [
            {"id": "test/alpha"}, {"id": "test/title"},
        ]})
        with self.assertRaises(council_runtime.ProviderError) as raised:
            self.provider.preflight()
        message = str(raised.exception)
        self.assertIn("test/beta", message)
        self.assertIn("test/chair", message)
        self.assertNotIn(FAKE_KEY, message)
        self.open.assert_called_once()
        request = self.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, "https://openrouter.ai/api/v1/models")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertIsNone(request.data)
        self.assertEqual(self.open.call_args.kwargs["timeout"], 12)

    def test_missing_optional_title_uses_local_fallback(self):
        self.open.return_value = self.reply({"data": [
            {"id": "test/alpha"}, {"id": "test/beta"}, {"id": "test/chair"},
        ]})
        self.assertIsNone(self.provider.preflight())
        self.open.assert_called_once()

    def test_completion_requests_carry_expected_payload_and_title_budget(self):
        response = {"model": "actual/returned", "choices": [{"message": {"content": "Fixture text."}}]}
        self.open.side_effect = [self.reply(response), self.reply(response)]
        answer = [{"role": "user", "content": "What is the strongest option?"}]
        title = [{"role": "user", "content": council_engine.TITLE_PROMPT_PREFIX + " for this question."}]
        self.assertEqual(
            self.provider("test/title", answer),
            {"model": "actual/returned", "text": "Fixture text."},
        )
        self.provider("test/title", title)
        requests = [call.args[0] for call in self.open.call_args_list]
        for request in requests:
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.full_url, "https://openrouter.ai/api/v1/chat/completions")
            self.assertEqual(request.get_header("Authorization"), f"Bearer {FAKE_KEY}")
            self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(requests[0].data), {
            "model": "test/title", "messages": answer, "max_tokens": 512,
        })
        title_data = json.loads(requests[1].data)
        self.assertEqual(title_data["model"], "test/title")
        self.assertEqual(title_data["messages"], title)
        self.assertGreater(title_data["max_tokens"], 0)
        self.assertLess(title_data["max_tokens"], 512)

    def test_http_error_is_sanitized_and_response_is_closed(self):
        diagnostic = "mock-error-body"
        body = self.reply({"error": diagnostic, "token": FAKE_KEY})
        self.open.side_effect = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions", 429, FAKE_KEY, {}, body,
        )
        with self.assertRaises(council_runtime.ProviderError) as raised:
            self.provider("test/alpha", [{"role": "user", "content": "Fixture question."}])
        self.assertEqual(str(raised.exception), "OpenRouter returned HTTP 429.")
        self.assertNotIn(diagnostic, str(raised.exception))
        self.assertNotIn(FAKE_KEY, str(raised.exception))
        self.assertTrue(body.closed)


class SettingsTests(unittest.TestCase):
    def test_invalid_settings_fail_before_provider_use(self):
        invalid = (
            {"models": ["test/alpha", "test/alpha"]},
            {"chairman_model": "missing-namespace"},
            {"title_model": []},
            {"timeout_seconds": float("nan")},
            {"max_workers": True},
            {"max_output_tokens": 0},
        )
        for override in invalid:
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    council_runtime.Settings.parse({**SETTINGS, **override})


if __name__ == "__main__":
    unittest.main()
