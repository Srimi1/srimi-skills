"""Unit and CLI tests for scripts/repo_map.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS_DIR / "repo_map.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import repo_map


class RepoMapTests(unittest.TestCase):
    def test_maps_architecture_and_never_reads_env_values(self):
        with TemporaryDirectory(prefix="repo-map-") as tmp:
            root = Path(tmp)
            secret_marker = "SHOULD_NEVER_BE_READ_999"
            (root / ".env").write_text(f"DATABASE_URL=postgres://u:{secret_marker}@h/db\n", encoding="utf-8")
            (root / ".env.example").write_text("DATABASE_URL=postgres://placeholder\n", encoding="utf-8")
            (root / "package.json").write_text(
                json.dumps({
                    "name": "demo",
                    "scripts": {"dev": "next dev", "test": "vitest"},
                    "dependencies": {"next": "15.0.0", "express": "4.21.0"},
                }),
                encoding="utf-8",
            )
            (root / "Makefile").write_text("test:\n\tpytest\n", encoding="utf-8")
            (root / "prisma").mkdir()
            (root / "prisma" / "schema.prisma").write_text("model User { id Int @id }\n", encoding="utf-8")
            (root / "app" / "api" / "health").mkdir(parents=True)
            (root / "app" / "api" / "health" / "route.ts").write_text(
                "export async function GET() { return new Response('ok'); }\n", encoding="utf-8"
            )
            (root / "src" / "middleware").mkdir(parents=True)
            (root / "src" / "middleware" / "auth.ts").write_text(
                "import jwt from 'jsonwebtoken';\n"
                "export function requireAuth() { return process.env.JWT_SECRET; }\n",
                encoding="utf-8",
            )
            (root / "src" / "routes").mkdir(parents=True)
            (root / "src" / "routes" / "server.ts").write_text(
                "import { requireAuth } from '../middleware/auth';\n"
                "app.get('/api/orders', requireAuth);\n",
                encoding="utf-8",
            )

            report = repo_map.analyze(root)
            serialized = json.dumps(report)
            self.assertNotIn(secret_marker, serialized)

            self.assertIn("Next.js", report["stack"]["frameworks"])
            self.assertIn("Express", report["stack"]["frameworks"])
            self.assertIn("prisma/schema.prisma", report["data_schema_files"])
            self.assertIn("src/middleware/auth.ts", report["auth_boundary_files"])
            self.assertIn("JWT_SECRET", report["env_var_names_only"]["all_names"])
            self.assertIn("DATABASE_URL", report["env_var_names_only"]["all_names"])

            route_paths = {r["path"] for r in report["routes"]}
            self.assertIn("/api/health", route_paths)
            self.assertIn("/api/orders", route_paths)

            edges = {(e["from"], e["to"]) for e in report["module_dependencies"]["edges"]}
            self.assertIn(("src/routes", "src/middleware"), edges)
            self.assertIn("flowchart LR", report["module_dependencies"]["mermaid"])

            res_md = subprocess.run(
                [sys.executable, str(CLI), "--root", str(root), "--format", "markdown"],
                capture_output=True, text=True,
            )
            self.assertEqual(res_md.returncode, 0, res_md.stderr)
            self.assertIn("# Repository Architecture Map", res_md.stdout)
            self.assertNotIn(secret_marker, res_md.stdout)


if __name__ == "__main__":
    unittest.main()
