"""Unit and CLI tests for scripts/migrate_inventory.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "migrate_inventory.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import migrate_inventory


class MigrateInventoryTests(unittest.TestCase):
    def test_inventories_baseline_deprecations_and_waves(self):
        with TemporaryDirectory(prefix="migrate-test-") as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                json.dumps({
                    "name": "mig-app",
                    "scripts": {"test": "vitest", "build": "vite build"},
                    "dependencies": {"react": "17.0.2", "react-router-dom": "5.3.4"},
                }),
                encoding="utf-8",
            )
            (root / "Dockerfile").write_text("FROM node:18-alpine\n", encoding="utf-8")
            (root / "src").mkdir()
            # Core helper imported by 4 files -> wave_3_core
            (root / "src" / "core.ts").write_text("export function helper() { return legacyApi(); }\n", encoding="utf-8")
            for i in range(4):
                (root / "src" / f"consumer{i}.ts").write_text(
                    "import { helper } from './core';\nexport const x = helper();\n", encoding="utf-8"
                )
            # Leaf page importing react-router-dom + ReactDOM.render -> wave_1_leaf
            (root / "src" / "leaf.tsx").write_text(
                "import { Switch } from 'react-router-dom';\n"
                "ReactDOM.render(<Switch />, document.body);\n",
                encoding="utf-8",
            )
            (root / "src" / "dates.py").write_text(
                "from datetime import datetime\nnow = datetime.utcnow()\n", encoding="utf-8"
            )

            report = migrate_inventory.inventory(
                root, packages=["react-router-dom"], custom_patterns=[r"legacyApi\("]
            )
            self.assertEqual(report["baseline"]["dependencies"]["npm"]["react"], "17.0.2")
            self.assertEqual(report["baseline"]["docker_images"][0]["image"], "node:18-alpine")
            self.assertIn("npm run test", report["baseline"]["verification_commands"])

            leaf_files = {x["file"] for x in report["migration_waves"]["wave_1_leaf"]}
            core_files = {x["file"] for x in report["migration_waves"]["wave_3_core"]}
            self.assertIn("src/leaf.tsx", leaf_files)
            self.assertIn("src/dates.py", leaf_files)
            self.assertIn("src/core.ts", core_files)

            dep_kinds = {d["kind"] for d in report["deprecations"]}
            self.assertIn("react_dom_render", dep_kinds)
            self.assertIn("py_datetime_utcnow", dep_kinds)
            self.assertIn(r"custom:legacyApi\(", dep_kinds)
            self.assertIn("react-router-dom", report["target_packages"])

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--package", "react-router-dom",
                 "--pattern", r"legacyApi\(", "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertIn("# Migration Inventory & Wave Plan", res_md.stdout)
            self.assertIn("wave_3_core", res_md.stdout)


if __name__ == "__main__":
    unittest.main()
