"""End-to-end checks for policymaker.py CLI, SQLite persistence, and loopback viewer."""

import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "policymaker.py"
FIXTURE = ROOT / "assets" / "demo-fixture.json"


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        workdir = TemporaryDirectory(prefix="policymaker-test-")
        self.addCleanup(workdir.cleanup)
        self.root = Path(workdir.name)
        self.data_dir = self.root / "history"
        self.env = os.environ.copy()
        self.env.pop("OPENROUTER_API_KEY", None)
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"
        self.http = build_opener(ProxyHandler({}))

    def command(self, *args):
        return [sys.executable, str(RUNNER), "--data-dir", str(self.data_dir), *args]

    def run_cli(self, *args, env=None, checked=True):
        process = subprocess.run(
            self.command(*args),
            cwd=self.root,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if checked:
            self.assertEqual(process.returncode, 0, process.stderr or process.stdout)
        return process

    def cli_json(self, *args):
        return json.loads(self.run_cli(*args).stdout)

    def test_cli_run_persists_and_exports_html_and_markdown(self):
        session = self.cli_json("new")
        res = self.run_cli(
            "run", "--session", session["id"], "--fixture", str(FIXTURE),
            "--question", "Draft and audit a transparent trial, cancellation, and data-handling policy?",
        )
        events = [json.loads(line) for line in res.stdout.splitlines()]
        self.assertEqual(events[-1]["type"], "turn_completed")
        self.assertEqual(events[-1]["status"], "complete")

        saved = self.cli_json("open", session["id"])
        self.assertEqual(saved["title"], "Trial & Privacy Policy")
        turn = saved["turns"][0]
        self.assertTrue(turn["applicability"]["passed"])
        self.assertEqual(turn["applicability"]["comfort_score"], 8)

        exports = self.cli_json("export", session["id"], "--output-dir", str(self.root / "exports"))
        html = Path(exports["html"]).read_text(encoding="utf-8")
        md = Path(exports["markdown"]).read_text(encoding="utf-8")
        for doc in (html, md):
            self.assertIn("APPLICABLE — CUSTOMER APPROVED", doc)
            self.assertIn("60-second Plain-English Promise", doc)

    def test_loopback_viewer_runs_fixture_and_serves_exports(self):
        process = subprocess.Popen(
            self.command("serve", "--fixture", str(FIXTURE), "--port", "0"),
            cwd=self.root,
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        def stop():
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()

        self.addCleanup(stop)
        queue = Queue()
        Thread(target=lambda: queue.put(process.stdout.readline()), daemon=True).start()
        try:
            line = queue.get(timeout=10)
        except Empty:
            self.fail("Viewer did not announce URL.")
        url = json.loads(line)["url"].rstrip("/")
        self.assertEqual(urlsplit(url).hostname, "127.0.0.1")

        def req(path, body=None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            r = Request(url + path, data=data, headers={"Content-Type": "application/json"} if data else {})
            with self.http.open(r, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")

        self.assertIn("Lawyer Policymaker", req("/")[1])
        self.assertEqual(req("/viewer.js")[0], 200)
        self.assertEqual(json.loads(req("/api/settings")[1])["mode"], "mock")

        created = json.loads(req("/api/sessions", {})[1])
        sid = created["id"]
        status, payload = req(f"/api/sessions/{sid}/turns", {"question": "Test policy check", "context": ""})
        self.assertEqual(status, 202)
        tid = json.loads(payload)["turn_id"]

        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            session = json.loads(req(f"/api/sessions/{sid}")[1])
            if session["turns"] and session["turns"][0]["id"] == tid and session["turns"][0]["status"] == "complete":
                break
            time.sleep(0.05)
        else:
            self.fail("Boardroom turn did not finish.")

        self.assertIn("APPLICABLE — CUSTOMER APPROVED", req(f"/api/sessions/{sid}/report.html")[1])
        self.assertIn("APPLICABLE — CUSTOMER APPROVED", req(f"/api/sessions/{sid}/transcript.md")[1])

    def test_paid_execution_blocked_without_allow_paid(self):
        config = self.root / "config.json"
        config.write_text(
            json.dumps({
                "judge_models": ["test/reg", "test/comm"],
                "customer_model": "test/customer",
                "chair_model": "test/chair",
            }),
            encoding="utf-8",
        )
        session = self.cli_json("new")
        env = {**self.env, "OPENROUTER_API_KEY": "fake-key-do-not-leak"}
        res = self.run_cli(
            "--config", str(config), "run", "--session", session["id"],
            "--question", "Check without flag", env=env, checked=False,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("--allow-paid", res.stderr)
        self.assertNotIn("fake-key-do-not-leak", res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
