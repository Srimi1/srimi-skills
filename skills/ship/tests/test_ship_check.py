"""Unit and CLI tests for scripts/ship_check.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "ship_check.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ship_check


class ShipCheckTests(unittest.TestCase):
    def _git(self, root, *args):
        subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            env={
                "PATH": "/usr/bin:/bin:/usr/local/bin",
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            },
        )

    def test_detects_blockers_warnings_and_never_reads_env_secret(self):
        with TemporaryDirectory(prefix="ship-test-") as tmp:
            root = Path(tmp)
            self._git(root, "init", "-b", "main")
            (root / ".env.example").write_text("EXISTING_KEY=placeholder\n", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "api.ts").write_text(
                "export function legacyApi() { return 1; }\n"
                "export function keepApi() { return process.env.EXISTING_KEY; }\n",
                encoding="utf-8",
            )
            (root / "prisma").mkdir()
            (root / "prisma" / "schema.prisma").write_text("model User { id Int @id }\n", encoding="utf-8")
            self._git(root, "add", "-A")
            self._git(root, "commit", "-m", "initial")

            # Add an untracked real .env file that MUST NOT be read
            secret_marker = "NEVER_READ_SHIP_SECRET_888111"
            (root / ".env").write_text(f"REAL_SECRET={secret_marker}\n", encoding="utf-8")

            # Modify files to trigger blockers & warnings
            (root / "src" / "api.ts").write_text(
                "export function keepApi() {\n"
                "  console.log('debug');\n"
                "  // TODO clean up later\n"
                "  return process.env.NEW_WEBHOOK_URL;\n"
                "}\n",
                encoding="utf-8",
            )
            (root / "prisma" / "schema.prisma").write_text(
                "model User { id Int @id\n email String }\n", encoding="utf-8"
            )
            (root / "tests").mkdir()
            (root / "tests" / "api.test.ts").write_text(
                "it.only('runs only this', () => {});\n", encoding="utf-8"
            )
            (root / "drop.sql").write_text("DROP TABLE temp_old;\n", encoding="utf-8")

            report = ship_check.analyze(root)
            serialized = json.dumps(report)
            self.assertEqual(report["verdict"], "BLOCKED")
            self.assertNotIn(secret_marker, serialized)

            blocker_cats = {b["category"] for b in report["blockers"]}
            warning_cats = {w["category"] for w in report["warnings"]}

            self.assertIn("missing_env_example", blocker_cats)
            self.assertIn("missing_migration", blocker_cats)
            self.assertIn("potential_breaking_change", blocker_cats)
            self.assertIn("focused_test", blocker_cats)
            self.assertIn("destructive_migration", blocker_cats)
            self.assertIn("env_file_in_diff", blocker_cats)
            self.assertIn("console_log_leftover", warning_cats)
            self.assertIn("bare_todo", warning_cats)

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertIn("BLOCKED", res_md.stdout)
            self.assertNotIn(secret_marker, res_md.stdout)


if __name__ == "__main__":
    unittest.main()
