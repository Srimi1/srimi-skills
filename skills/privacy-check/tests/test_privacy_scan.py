"""Unit and CLI tests for scripts/privacy_scan.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "privacy_scan.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import privacy_scan


class PrivacyScanTests(unittest.TestCase):
    def test_traces_pii_flows_and_scrubs_literal_pii(self):
        with TemporaryDirectory(prefix="privacy-test-") as tmp:
            root = Path(tmp)
            fake_email = "alice.private" + "@example.org"
            fake_ssn = "123-" + "45-" + "6789"
            (root / "schema.sql").write_text(
                "CREATE TABLE users (\n"
                "  id INT PRIMARY KEY,\n"
                "  email TEXT,\n"
                "  ssn TEXT\n"
                ");\n"
                "CREATE TABLE orders (\n"
                "  id INT PRIMARY KEY,\n"
                "  user_id INT REFERENCES users(id)\n"
                ");\n",
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src" / "signup.ts").write_text(
                f"const sample = '{fake_email} {fake_ssn}';\n"
                "export async function signup(req, user) {\n"
                "  console.log('signup', user.email, req.body);\n"
                "  await openai.chat.completions.create({ model: 'gpt-4o', messages: [{ role: 'user', content: user.phone }] });\n"
                "}\n",
                encoding="utf-8",
            )
            (root / "src" / "analytics.ts").write_text("posthog.init('phc_demo');\n", encoding="utf-8")

            report = privacy_scan.scan(root)
            cats = {f["category"] for f in report["findings"]}
            self.assertIn("missing_delete_cascade", cats)
            self.assertIn("pii_in_logs", cats)
            self.assertIn("pii_to_third_party_or_llm", cats)
            self.assertIn("unmasked_tracker", cats)
            self.assertIn("missing_account_deletion_flow", cats)
            self.assertIn("missing_retention_policy", cats)

            dfm = report["data_flow_map"]
            self.assertEqual(len(dfm["storage"]), 1)
            self.assertIn("ssn", dfm["storage"][0]["sensitive_pii"])
            self.assertIn("email", dfm["storage"][0]["standard_pii"])

            serialized = privacy_scan.scrub_pii(json.dumps(report))
            self.assertNotIn(fake_email, serialized)
            self.assertNotIn(fake_ssn, serialized)

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertNotIn(fake_email, res_md.stdout)
            self.assertNotIn(fake_ssn, res_md.stdout)
            self.assertIn("# Privacy & PII Data-Flow Audit (Redacted)", res_md.stdout)


if __name__ == "__main__":
    unittest.main()
