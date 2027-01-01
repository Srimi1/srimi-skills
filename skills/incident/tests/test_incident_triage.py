"""Unit and CLI tests for scripts/incident_triage.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "incident_triage.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import incident_triage


class IncidentTriageTests(unittest.TestCase):
    def _git(self, root, *args):
        subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            env={
                "PATH": "/usr/bin:/bin:/usr/local/bin",
                "GIT_AUTHOR_NAME": "Dev",
                "GIT_AUTHOR_EMAIL": "dev@example.com",
                "GIT_COMMITTER_NAME": "Dev",
                "GIT_COMMITTER_EMAIL": "dev@example.com",
            },
        )

    def test_correlates_suspect_commit_and_redacts_log_secrets(self):
        with TemporaryDirectory(prefix="incident-test-") as tmp:
            root = Path(tmp)
            self._git(root, "init", "-b", "main")
            (root / "src").mkdir()
            (root / "src" / "payments.py").write_text("def charge(x): return x\n", encoding="utf-8")
            (root / "src" / "util.py").write_text("def ok(): return True\n", encoding="utf-8")
            self._git(root, "add", "-A")
            self._git(root, "commit", "-m", "initial commit")

            (root / "src" / "payments.py").write_text("def charge(x): return x['amount']\n", encoding="utf-8")
            self._git(root, "add", "src/payments.py")
            self._git(root, "commit", "-m", "refactor charge payload")

            bearer = "super_secret_tok_98765"
            stripe = "sk_" + "live_" + "AbCdEf1234567890GhIjKl"
            log_file = root / "crash.log"
            log_file.write_text(
                f"2026-12-30T07:00:00Z ERROR auth header Authorization: Bearer {bearer}\n"
                f"2026-12-30T07:00:01Z ERROR stripe key {stripe} failed\n"
                "Traceback (most recent call last):\n"
                f'  File "{root / "src" / "payments.py"}", line 1, in charge\n'
                "KeyError: 'amount'\n"
                "2026-12-30T07:00:02Z ERROR KeyError: 'amount'\n"
                "2026-12-30T07:00:03Z ERROR KeyError: 'amount'\n"
                "    at processCheckout (src/util.js:12:4)\n",
                encoding="utf-8",
            )

            report = incident_triage.triage(root, log_path=log_file)
            serialized = json.dumps(report)

            # Secrets must never appear in output
            self.assertNotIn(bearer, serialized)
            self.assertNotIn(stripe, serialized)
            self.assertIn("<REDACTED>", serialized)

            # Commit touching src/payments.py must rank #1
            self.assertGreaterEqual(len(report["suspect_commits"]), 1)
            self.assertEqual(report["suspect_commits"][0]["subject"], "refactor charge payload")

            # Repeated KeyError grouped accurately
            key_errors = [s for s in report["error_signatures"] if "KeyError" in s["signature"]]
            self.assertEqual(key_errors[0]["count"], 2)

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--log", str(log_file), "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertNotIn(bearer, res_md.stdout)
            self.assertNotIn(stripe, res_md.stdout)
            self.assertIn("refactor charge payload", res_md.stdout)


if __name__ == "__main__":
    unittest.main()
