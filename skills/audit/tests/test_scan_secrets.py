"""Unit tests for Step 1 secrets scanning and strict zero-leak redaction."""

import base64
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import audit_scan
import scan_secrets


def _fake_jwt(role):
    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"role": role, "sub": "u1"}).encode()).decode().rstrip("=")
    sig = "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    return f"{header}.{payload}.{sig}"


class SecretsScannerTests(unittest.TestCase):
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

    def test_detects_all_surfaces_and_never_emits_secret_values(self):
        with TemporaryDirectory(prefix="audit-sec-") as tmp:
            root = Path(tmp)
            self._git(root, "init")

            # Construct synthetic secrets dynamically so static scanners don't flag test code
            stripe_key = "sk_" + "live_" + "9xK2mP7qR4tV8wZ1aB3cD5eF"
            openai_key = "sk-" + "proj-" + "AbCdEf1234567890GhIjKlMnOpQr"
            hist_token = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
            db_pass = "Sup3rS3cretDbP4ss99"
            log_secret = "xoxb-" + "1234567890-9876543210-AbCdEfGhIjKlMnOp"
            service_jwt = _fake_jwt("service_role")
            anon_jwt = _fake_jwt("anon")

            # Commit 1: plant a secret that will be deleted in Commit 2 (Git history leak)
            (root / "old_config.py").write_text(f'GH_TOKEN = "{hist_token}"\n', encoding="utf-8")
            self._git(root, "add", "old_config.py")
            self._git(root, "commit", "-m", "add token")

            # Commit 2: delete old_config.py, add .gitignore and frontend/server/shipped/log files
            (root / "old_config.py").unlink()
            (root / ".gitignore").write_text(".env.local\n", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "App.tsx").write_text(
                f'const k = "{stripe_key}";\nconst pub = process.env.NEXT_PUBLIC_STRIPE_SECRET_KEY;\n'
                f'const anon = "{anon_jwt}";\n',
                encoding="utf-8",
            )
            (root / "dist").mkdir()
            (root / "dist" / "bundle.js").write_text(
                f'window.__CFG__ = {{ key: "{openai_key}" }};\n',
                encoding="utf-8",
            )
            (root / "app.log").write_text(
                f"2026-01-01 ERROR auth failed token={log_secret}\n",
                encoding="utf-8",
            )
            (root / ".env").write_text(
                f"DATABASE_URL=postgres://admin:{db_pass}@db.example.internal:5432/prod\n"
                f"SUPABASE_SERVICE_ROLE_KEY={service_jwt}\n",
                encoding="utf-8",
            )
            self._git(root, "add", "-A")
            self._git(root, "commit", "-m", "remove old file and add app")

            report, guard_values = scan_secrets.scan(root, git_history=True)
            serialized_json = audit_scan.scrub_output(json.dumps(report), guard_values)
            serialized_md = audit_scan.scrub_output(
                audit_scan.render_markdown({"root": str(root), "step": "secrets", "secrets": report}),
                guard_values,
            )

            # Verify every planted secret surface was detected
            surfaces = {f["surface"] for f in report["findings"]}
            self.assertIn("frontend_code", surfaces)
            self.assertIn("shipped_bundle", surfaces)
            self.assertIn("log_file", surfaces)
            self.assertIn("env_file", surfaces)
            self.assertIn("git_history", surfaces)

            # Verify providers and rotation flags
            providers = set(report["providers_detected"])
            self.assertTrue({"Stripe", "OpenAI", "GitHub", "Database", "Slack"}.issubset(providers))
            public_env_hits = [f for f in report["findings"] if f["kind"] == "public_env_name"]
            self.assertEqual(len(public_env_hits), 1)
            self.assertEqual(public_env_hits[0]["key_name"], "NEXT_PUBLIC_STRIPE_SECRET_KEY")

            # Supabase anon JWT is informational / not_needed; service_role JWT requires rotation
            anon_hits = [f for f in report["findings"] if f.get("jwt_role") == "anon"]
            svc_hits = [f for f in report["findings"] if f.get("jwt_role") == "service_role"]
            self.assertEqual(anon_hits[0]["rotation"], "not_needed")
            self.assertEqual(svc_hits[0]["rotation"], "required")

            # Zero-leak invariant: NO secret string or 8-char slice may appear in JSON or Markdown
            planted = [stripe_key, openai_key, hist_token, db_pass, log_secret, service_jwt]
            for secret in planted:
                self.assertNotIn(secret, serialized_json)
                self.assertNotIn(secret, serialized_md)
                self.assertNotIn(secret[-10:], serialized_json)
                self.assertNotIn(secret[-10:], serialized_md)

    def test_ignores_template_placeholders(self):
        with TemporaryDirectory(prefix="audit-sec-clean-") as tmp:
            root = Path(tmp)
            (root / ".env.example").write_text(
                "OPENAI_API_KEY=your_openai_api_key_here\n"
                "DATABASE_URL=postgres://user:changeme@localhost:5432/app\n"
                "JWT_SECRET=placeholder_change_me\n",
                encoding="utf-8",
            )
            report, _ = scan_secrets.scan(root, git_history=False)
            self.assertEqual(report["findings"], [])


if __name__ == "__main__":
    unittest.main()
