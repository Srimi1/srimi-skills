"""Unit and CLI tests for scripts/perf_scan.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "perf_scan.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import perf_scan


class PerfScanTests(unittest.TestCase):
    def test_detects_all_perf_hotspots(self):
        with TemporaryDirectory(prefix="perf-test-") as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                json.dumps({"name": "perf-app", "dependencies": {"moment": "2.30.1", "dayjs": "1.11.13"}}),
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src" / "dashboard.tsx").write_text(
                "import * as _ from 'lodash';\n"
                "const cache = new Map();\n"
                "export async function load() {\n"
                "  const a = await fetch('/api/a');\n"
                "  const b = await fetch('/api/b');\n"
                "  cache.set('k', b);\n"
                "  window.addEventListener('resize', () => {});\n"
                "  return a;\n"
                "}\n",
                encoding="utf-8",
            )
            (root / "src" / "worker.py").write_text(
                "import time\n"
                "async def handler():\n"
                "    time.sleep(2)\n",
                encoding="utf-8",
            )
            (root / "schema.sql").write_text(
                "CREATE TABLE orders (\n"
                "  id INT PRIMARY KEY,\n"
                "  user_id INT REFERENCES users(id)\n"
                ");\n",
                encoding="utf-8",
            )
            (root / "public").mkdir()
            (root / "public" / "banner.png").write_bytes(b"\x89PNG" + b"0" * (350 * 1024))

            report = perf_scan.scan(root)
            cats = {f["category"] for f in report["findings"]}

            self.assertIn("heavy_dependency", cats)
            self.assertIn("duplicate_library", cats)
            self.assertIn("barrel_wildcard_import", cats)
            self.assertIn("sequential_await_waterfall", cats)
            self.assertIn("missing_listener_cleanup", cats)
            self.assertIn("unbounded_memory_cache", cats)
            self.assertIn("blocking_sync_io", cats)
            self.assertIn("missing_fk_index", cats)
            self.assertIn("unoptimized_image", cats)

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertIn("# Performance Audit Report", res_md.stdout)


if __name__ == "__main__":
    unittest.main()
