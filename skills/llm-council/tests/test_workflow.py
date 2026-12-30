"""End-to-end checks for the skill runner and its local viewer."""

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
RUNNER = ROOT / "scripts" / "council.py"
MARKUP = "<script>fixtureAttack()</script>"
VERDICT = "The council recommends a staged launch."
REVIEW_REASON = "Response B considers the operating cost and dependencies."
BALLOT = f"{REVIEW_REASON}\n\nFINAL RANKING:\n1. Response B\n2. Response A"


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        workdir = TemporaryDirectory(prefix="council-test-")
        self.addCleanup(workdir.cleanup)
        self.root = Path(workdir.name)
        self.data_dir = self.root / "history"
        self.fixture = self.root / "fixtures.json"
        self.fixture.write_text(
            json.dumps(
                {
                    "models": ["test/alpha", "test/beta"],
                    "chairman_model": "test/chair",
                    "title_model": "test/titler",
                    "responses": {
                        "test/alpha": [
                            {"model": "actual/alpha", "text": "Launch all features at once."},
                            {"model": "actual/alpha", "text": BALLOT},
                        ],
                        "test/beta": [
                            {"model": "actual/beta", "text": f"Launch in stages. {MARKUP}"},
                            {"model": "actual/beta", "text": BALLOT},
                        ],
                        "test/chair": [{"model": "actual/chair", "text": VERDICT}],
                        "test/titler": ["Launch Plan"],
                    },
                }
            ),
            encoding="utf-8",
        )
        self.env = os.environ.copy()
        self.env.pop("OPENROUTER_API_KEY", None)
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"
        self.http = build_opener(ProxyHandler({}))

    def command(self, *arguments):
        return [sys.executable, str(RUNNER), "--data-dir", str(self.data_dir), *arguments]

    def run_cli(self, *arguments, env=None, checked=True):
        process = subprocess.run(
            self.command(*arguments),
            cwd=self.root,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if checked:
            self.assertEqual(process.returncode, 0, process.stderr or process.stdout)
        return process

    def cli_json(self, *arguments):
        return json.loads(self.run_cli(*arguments).stdout)

    def assert_complete_turn(self, turn):
        self.assertEqual(turn["status"], "complete")
        for stage in ("answers", "reviews", "chairman"):
            self.assertEqual(turn["stages"][stage]["status"], "complete")
        self.assertEqual(
            [(answer["requested_model"], answer["model"]) for answer in turn["answers"]],
            [("test/alpha", "actual/alpha"), ("test/beta", "actual/beta")],
        )
        self.assertEqual(
            turn["label_to_model"],
            {"Response A": "actual/alpha", "Response B": "actual/beta"},
        )
        self.assertEqual(len(turn["reviews"]), 2)
        for review in turn["reviews"]:
            self.assertTrue(review["valid"])
            self.assertEqual(review["ballot"], ["Response B", "Response A"])
            self.assertEqual(review["text"], BALLOT)
        self.assertEqual(
            [(row["model"], row["average_rank"], row["votes"]) for row in turn["standings"]],
            [("actual/beta", 1.0, 2), ("actual/alpha", 2.0, 2)],
        )
        self.assertEqual(turn["chairman"]["requested_model"], "test/chair")
        self.assertEqual(turn["chairman"]["model"], "actual/chair")
        self.assertEqual(turn["chairman"]["text"], VERDICT)
        self.assertEqual(turn["errors"], [])

    def test_cli_run_survives_restart_and_exports_same_evidence(self):
        conversation = self.cli_json("new")
        self.assertEqual(conversation["turns"], [])
        question = "Should we launch the beta in stages?"
        context = "The user explicitly included a two-person staffing limit."
        question_file = self.root / "question.txt"
        question_file.write_text(question, encoding="utf-8")
        context_file = self.root / "context.txt"
        context_file.write_text(context, encoding="utf-8")
        result = self.run_cli(
            "run", "--conversation", conversation["id"], "--fixture", str(self.fixture),
            "--question-file", str(question_file), "--context-file", str(context_file),
        )
        events = [json.loads(line) for line in result.stdout.splitlines()]
        stages = [
            (event["type"], event["stage"]) for event in events
            if event["type"] in ("stage_started", "stage_completed")
        ]
        self.assertEqual(
            stages,
            [(event, stage) for stage in ("answers", "reviews", "chairman")
             for event in ("stage_started", "stage_completed")],
        )
        self.assertEqual(events[-1]["type"], "turn_completed")

        # Each command starts a new process and opens the same durable history.
        saved = self.cli_json("open", conversation["id"])
        self.assertEqual(saved["title"], "Launch Plan")
        self.assertEqual(len(saved["turns"]), 1)
        turn = saved["turns"][0]
        self.assertEqual(turn["id"], events[-1]["turn_id"])
        self.assertEqual(turn["question"], question)
        self.assertEqual(turn["context"], context)
        self.assert_complete_turn(turn)
        listing = self.cli_json("list")
        self.assertEqual([(item["id"], item["title"]) for item in listing],
                         [(conversation["id"], "Launch Plan")])

        exports = self.cli_json("export", conversation["id"], "--output-dir", str(self.root / "exports"))
        html = Path(exports["html"]).read_text(encoding="utf-8")
        markdown = Path(exports["markdown"]).read_text(encoding="utf-8")
        self.assert_report_contents(html, markdown)
        self.assertEqual(self.cli_json("open", conversation["id"]), saved)

    def assert_report_contents(self, html, markdown):
        for report in (html, markdown):
            for evidence in (VERDICT, "actual/beta", "operating cost and dependencies"):
                self.assertIn(evidence, report)
        self.assertNotIn(MARKUP, html)
        self.assertIn("&lt;script&gt;fixtureAttack()&lt;/script&gt;", html)
        self.assertIn("Response B", markdown)

    def start_viewer(self):
        errors = (self.root / "viewer.stderr").open("w+")
        self.addCleanup(errors.close)
        process = subprocess.Popen(
            self.command("serve", "--fixture", str(self.fixture), "--port", "0"),
            cwd=self.root,
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
        )

        def stop():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            process.stdout.close()

        self.addCleanup(stop)
        first_line = Queue()
        reader = Thread(target=lambda: first_line.put(process.stdout.readline()), daemon=True)
        reader.start()
        try:
            announcement = first_line.get(timeout=10)
        except Empty:
            self.fail("Viewer did not announce a loopback URL.")
        errors.seek(0)
        self.assertTrue(announcement.strip(), errors.read())
        url = json.loads(announcement)["url"].rstrip("/")
        self.assertEqual(urlsplit(url).hostname, "127.0.0.1")
        return url

    def request(self, base_url, path, body=None):
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(
            base_url + path,
            data=payload,
            headers={"Content-Type": "application/json"} if payload is not None else {},
        )
        with self.http.open(request, timeout=5) as response:
            return response.status, response.read().decode("utf-8")

    def read_json(self, base_url, path, body=None, status=None):
        actual_status, contents = self.request(base_url, path, body)
        if status is not None:
            self.assertEqual(actual_status, status)
        return json.loads(contents)

    def wait_for_turn(self, url, conversation_id, turn_id):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            conversation = self.read_json(url, f"/api/conversations/{conversation_id}")
            for turn in conversation["turns"]:
                if turn["id"] == turn_id and turn["status"] in {"complete", "partial", "failed"}:
                    return conversation, turn
            time.sleep(0.05)
        self.fail(f"Conversation {conversation_id} did not reach a terminal state.")

    def test_local_viewer_creates_isolated_runs_and_reads_their_reports(self):
        url = self.start_viewer()
        status, page = self.request(url, "/")
        self.assertEqual(status, 200)
        self.assertIn("Council", page)
        self.assertIn("/viewer.js", page)
        self.assertEqual(self.request(url, "/viewer.js")[0], 200)
        self.assertEqual(self.read_json(url, "/api/settings")["mode"], "mock")

        submitted = {}
        for question in ("Should the browser beta launch now?", "Should a second cohort be invited?"):
            created = self.read_json(url, "/api/conversations", {})
            conversation_id = created["id"]
            pending = self.read_json(
                url, f"/api/conversations/{conversation_id}/turns",
                {"question": question, "context": "", "allow_paid": False}, status=202,
            )
            submitted[conversation_id] = question, pending["turn_id"]
        self.assertEqual(len(submitted), 2)
        self.assertEqual(
            {item["id"] for item in self.read_json(url, "/api/conversations")}, set(submitted)
        )

        for conversation_id, (question, turn_id) in submitted.items():
            with self.subTest(conversation=conversation_id):
                conversation, turn = self.wait_for_turn(url, conversation_id, turn_id)
                self.assertEqual(len(conversation["turns"]), 1)
                self.assertEqual(turn["question"], question)
                self.assert_complete_turn(turn)
                path = f"/api/conversations/{conversation_id}"
                html_status, html = self.request(url, f"{path}/report.html")
                markdown_status, markdown = self.request(url, f"{path}/transcript.md")
                self.assertEqual((html_status, markdown_status), (200, 200))
                self.assert_report_contents(html, markdown)

    def test_viewer_reopens_an_interrupted_turn_and_accepts_another_question(self):
        conversation_id = self.cli_json("new")["id"]
        # Save a checkpoint in a short-lived process, then leave the turn unfinished.
        seed = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from council_runtime import Store, load_mode, prepare_run
store = Store(Path(sys.argv[2]))
mode = load_mode(None, Path(sys.argv[3]))
turn, first = prepare_run(store, sys.argv[4], "An interrupted question", "", mode)
turn["status"] = "running"
turn["stages"]["answers"]["status"] = "running"
store.save_turn(sys.argv[4], turn)
"""
        subprocess.run(
            [sys.executable, "-c", seed, str(RUNNER.parent), str(self.data_dir),
             str(self.fixture), conversation_id],
            cwd=self.root, env=self.env, check=True, timeout=10,
        )
        base_url = self.start_viewer()
        path = f"/api/conversations/{conversation_id}"
        saved = self.read_json(base_url, path)
        self.assertEqual(saved["turns"][0]["status"], "running")
        self.assertEqual(saved["active_turn_ids"], [])
        accepted = self.read_json(base_url, f"{path}/turns",
                                  {"question": "What should we do next?"}, status=202)
        conversation, turn = self.wait_for_turn(base_url, conversation_id, accepted["turn_id"])
        self.assertEqual(len(conversation["turns"]), 2)
        self.assert_complete_turn(turn)

    def test_paid_execution_requires_explicit_authorization(self):
        config = self.root / "config.json"
        config.write_text(json.dumps({"models": ["test/alpha", "test/beta"],
                                      "chairman_model": "test/chair"}), encoding="utf-8")
        # If the gate regresses, the subprocess records the attempted connection
        # and raises before opening a socket. Even the fake key cannot leave this machine.
        (self.root / "sitecustomize.py").write_text(
            """from pathlib import Path
import os
import socket

Path(os.environ["TEST_CLI_SOCKET_GUARD"]).touch()

def block_network(*args, **kwargs):
    Path(os.environ["TEST_CLI_SOCKET_ATTEMPT"]).touch()
    raise RuntimeError("network disabled for this test")

socket.create_connection = block_network
socket.socket.connect = block_network
socket.socket.connect_ex = block_network
""",
            encoding="utf-8",
        )
        guard_marker = self.root / "socket-guard-loaded"
        attempt_marker = self.root / "outbound-attempt"
        environment = {
            **self.env,
            "OPENROUTER_API_KEY": "test-key-not-a-real-credential",
            "PYTHONPATH": str(self.root),
            "TEST_CLI_SOCKET_GUARD": str(guard_marker),
            "TEST_CLI_SOCKET_ATTEMPT": str(attempt_marker),
        }
        conversation = self.cli_json("new")
        result = self.run_cli(
            "--config", str(config), "run", "--conversation", conversation["id"],
            "--question", "Can the council run without consent?", env=environment, checked=False,
        )
        self.assertTrue(guard_marker.is_file(), result.stderr)
        self.assertFalse(attempt_marker.exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--allow-paid", result.stderr)
        self.assertNotIn(environment["OPENROUTER_API_KEY"], result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
