"""Offline tests for the OpenRouter adapter boundary in policy_runtime."""

import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import policy_engine
    import policy_runtime

SETTINGS = {
    "judge_models": ["test/reg", "test/comm"],
    "customer_model": "test/customer",
    "chair_model": "test/chair",
    "title_model": "test/title",
    "comfort_threshold": 7,
    "timeout_seconds": 12,
    "max_output_tokens": 512,
}
FAKE_KEY = "fixture-credential"


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        self.settings = policy_runtime.Settings.parse(SETTINGS)
        self.provider = policy_runtime.OpenRouter(FAKE_KEY, self.settings)
        opener = patch("policy_runtime.build_opener")
        self.addCleanup(opener.stop)
        self.open = opener.start().return_value.open

    def reply(self, value):
        return io.BytesIO(json.dumps(value).encode("utf-8"))

    def test_catalog_preflight_checks_all_required_seats_without_auth_header(self):
        self.open.return_value = self.reply({"data": [{"id": "test/reg"}, {"id": "test/title"}]})
        with self.assertRaises(policy_runtime.ProviderError) as raised:
            self.provider.preflight()
        message = str(raised.exception)
        for missing in ("test/comm", "test/customer", "test/chair"):
            self.assertIn(missing, message)
        self.assertNotIn(FAKE_KEY, message)
        request = self.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.get_header("Authorization"))

    def test_missing_optional_title_falls_back_to_none(self):
        self.open.return_value = self.reply({"data": [
            {"id": "test/reg"}, {"id": "test/comm"}, {"id": "test/customer"}, {"id": "test/chair"},
        ]})
        self.assertIsNone(self.provider.preflight())

    def test_completion_payload_and_title_token_cap(self):
        response = {"model": "actual/returned", "choices": [{"message": {"content": "Fixture reply."}}]}
        self.open.side_effect = [self.reply(response), self.reply(response)]
        title_msg = [{"role": "user", "content": policy_engine.TITLE_PROMPT_PREFIX + " now."}]
        self.provider("test/reg", [{"role": "user", "content": "Draft policy."}])
        self.provider("test/title", title_msg)
        requests = [call.args[0] for call in self.open.call_args_list]
        self.assertEqual(json.loads(requests[0].data)["max_tokens"], 512)
        self.assertLess(json.loads(requests[1].data)["max_tokens"], 512)

    def test_http_error_is_sanitized_and_closed(self):
        body = self.reply({"error": "secret-upstream-detail", "token": FAKE_KEY})
        self.open.side_effect = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions", 429, FAKE_KEY, {}, body,
        )
        with self.assertRaises(policy_runtime.ProviderError) as raised:
            self.provider("test/reg", [{"role": "user", "content": "Draft."}])
        self.assertEqual(str(raised.exception), "OpenRouter returned HTTP 429.")
        self.assertNotIn(FAKE_KEY, str(raised.exception))
        self.assertTrue(body.closed)


class SettingsTests(unittest.TestCase):
    def test_invalid_settings_rejected(self):
        invalid = (
            {"judge_models": ["test/reg", "test/reg"]},
            {"customer_model": "no-namespace"},
            {"chair_model": ""},
            {"comfort_threshold": 0},
            {"comfort_threshold": 11},
            {"comfort_threshold": True},
            {"timeout_seconds": float("nan")},
            {"max_workers": False},
        )
        for override in invalid:
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    policy_runtime.Settings.parse({**SETTINGS, **override})


if __name__ == "__main__":
    unittest.main()
