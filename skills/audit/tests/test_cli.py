"""End-to-end CLI tests for scripts/audit_scan.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts" / "audit_scan.py"


class AuditCliTests(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True)

    def test_all_steps_json_and_markdown_and_zero_secret_leak(self):
        with TemporaryDirectory(prefix="audit-cli-") as tmp:
            root = Path(tmp)
            fake_anthropic = "sk-ant-" + "api03-ZxCvBnM1234567890QwErTyUiOp"
            (root / "client.tsx").write_text(
                f'const apiKey = "{fake_anthropic}";\n'
                "setInterval(() => fetch('/api/ping'), 3000);\n",
                encoding="utf-8",
            )
            (root / "BillingV2.ts").write_text("export const v = 2;\n", encoding="utf-8")
            (root / "BillingV3.ts").write_text("export const v = 3;\n", encoding="utf-8")
            (root / "package.json").write_text(
                json.dumps({"name": "cli-fixture", "dependencies": {"express": "^5.0.0"}}),
                encoding="utf-8",
            )

            res_json = self._run("--root", str(root), "--step", "all", "--format", "json", "--no-git-history")
            self.assertEqual(res_json.returncode, 0, res_json.stderr)
            self.assertNotIn(fake_anthropic, res_json.stdout)
            payload = json.loads(res_json.stdout)
            self.assertIn("secrets", payload)
            self.assertIn("packages", payload)
            self.assertIn("runtime", payload)
            self.assertGreaterEqual(len(payload["secrets"]["findings"]), 1)
            self.assertGreaterEqual(len(payload["packages"]["findings"]), 1)
            self.assertEqual(payload["runtime"]["polling_findings"][0]["estimated_requests_per_user_per_hour"], 1200.0)

            res_md = self._run("--root", str(root), "--step", "all", "--format", "markdown", "--no-git-history")
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertNotIn(fake_anthropic, res_md.stdout)
            self.assertIn("# Pre-Launch Audit Automated Scan (Redacted)", res_md.stdout)
            self.assertIn("Step 1: Secrets", res_md.stdout)
            self.assertIn("Step 3: Packages and Hidden Instructions", res_md.stdout)
            self.assertIn("Step 4: Polling and Version Chaos", res_md.stdout)

    def test_missing_root_exits_nonzero(self):
        res = self._run("--root", "/nonexistent/audit/path/12345")
        self.assertEqual(res.returncode, 2)


if __name__ == "__main__":
    unittest.main()
