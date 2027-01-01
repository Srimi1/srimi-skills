"""Unit and CLI tests for scripts/cost_scan.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "cost_scan.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import cost_scan


class CostScanTests(unittest.TestCase):
    def _build_fixture(self, root):
        (root / "src").mkdir()
        (root / "src" / "ai.ts").write_text(
            "export async function run(items: string[]) {\n"
            "  const client = getOpenAI({ maxRetries: 6 });\n"
            "  for (const item of items) {\n"
            "    await client.chat.completions.create({ model: 'gpt-4o', messages: [{ role: 'user', content: item }] });\n"
            "  }\n"
            "}\n",
            encoding="utf-8",
        )
        (root / "src" / "orders.ts").write_text(
            "export async function hydrate(ids: string[]) {\n"
            "  for (const id of ids) {\n"
            "    await prisma.order.findUnique({ where: { id } });\n"
            "  }\n"
            "  return db.query('SELECT * FROM events');\n"
            "}\n",
            encoding="utf-8",
        )
        (root / "apphosting.yaml").write_text("runConfig:\n  cpu: 1\n", encoding="utf-8")
        (root / "public").mkdir()
        (root / "public" / "hero.png").write_bytes(b"\x89PNG" + b"0" * (600 * 1024))

    def test_detects_all_cost_traps_and_projects_tiers(self):
        with TemporaryDirectory(prefix="cost-guard-") as tmp:
            root = Path(tmp)
            self._build_fixture(root)
            report = cost_scan.scan(root, tiers=(100, 1000, 10000))
            categories = {f["category"] for f in report["findings"]}

            self.assertIn("unbounded_llm_tokens", categories)
            self.assertIn("missing_llm_timeout", categories)
            self.assertIn("llm_in_loop_or_retry", categories)
            self.assertIn("uncached_or_heavy_model", categories)
            self.assertIn("n_plus_one_loop", categories)
            self.assertIn("unbounded_query", categories)
            self.assertIn("missing_scaling_cap", categories)
            self.assertIn("large_static_asset", categories)

            tiers = [t["monthly_active_users"] for t in report["projections"]["tiers"]]
            self.assertEqual(tiers, [100, 1000, 10000])
            for tier in report["projections"]["tiers"]:
                self.assertGreater(tier["before_monthly_usd"], tier["after_capped_monthly_usd"])

    def test_cli_json_and_markdown(self):
        with TemporaryDirectory(prefix="cost-cli-") as tmp:
            root = Path(tmp)
            self._build_fixture(root)

            res_json = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--format", "json"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_json.returncode, 0, res_json.stderr)
            payload = json.loads(res_json.stdout)
            self.assertEqual(len(payload["projections"]["tiers"]), 3)

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertIn("# Cost Guard Audit Report", res_md.stdout)
            self.assertIn("10,000", res_md.stdout)


if __name__ == "__main__":
    unittest.main()
