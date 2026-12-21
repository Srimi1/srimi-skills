"""Loopback-only history and run viewer using the same runner as the CLI."""

from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit

from council_reports import render_html, render_markdown
from council_runtime import execute_run, prepare_run, utc_now


ASSETS = Path(__file__).resolve().parent.parent / "assets"
COLLECTION = "/api/conversations"
ROUTE = re.compile(r"/api/conversations/([0-9a-f-]{36})(?:/(turns|report\.html|transcript\.md))?")
ACTIVE_RUNS = 2


class Viewer(ThreadingHTTPServer):
    def __init__(self, port, store, mode, allow_paid):
        super().__init__(("127.0.0.1", port), Handler)
        self.store = store
        self.mode = mode
        self.allow_paid = allow_paid
        self.slots = BoundedSemaphore(ACTIVE_RUNS)
        self.jobs = ThreadPoolExecutor(max_workers=ACTIVE_RUNS)
        self.active_turns = {}
        self.active_lock = Lock()

    @property
    def mode_name(self):
        if self.mode and self.mode.fixture is not None:
            return "mock"
        return "live" if self.allow_paid else "history"

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}"

    def open_for_viewer(self, conversation_id):
        with self.active_lock:
            conversation = self.store.open(conversation_id)
            conversation["active_turn_ids"] = [
                turn_id for turn_id, owner in self.active_turns.items() if owner == conversation_id
            ]
        return conversation

    def start_turn(self, conversation_id, turn, first):
        with self.active_lock:
            self.active_turns[turn["id"]] = conversation_id
        self.jobs.submit(self.run_in_background, conversation_id, turn, first)

    def run_in_background(self, conversation_id, turn, first):
        try:
            execute_run(self.store, conversation_id, turn, first, self.mode, lambda event: None)
        except Exception:
            turn.update(status="failed", completed_at=utc_now())
            turn["errors"].append({"stage": "runner", "model": None, "message": "The local runner stopped unexpectedly."})
            for stage in turn["stages"].values():
                if stage["status"] in ("pending", "running"):
                    stage["status"] = "skipped" if stage["status"] == "pending" else "failed"
            self.store.save_turn(conversation_id, turn)
        finally:
            with self.active_lock:
                self.active_turns.pop(turn["id"], None)
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def respond(self, status, content_type, text):
        content = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'unsafe-inline' 'self'; "
                         "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def respond_json(self, status, data):
        self.respond(status, "application/json", json.dumps(data))

    def error(self, status, message):
        self.respond_json(status, {"error": message})

    def local_request(self, *, write=False):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in hosts or (write and origin is not None and origin != f"http://{host}"):
            self.error(HTTPStatus.FORBIDDEN, "Open the viewer using its local address.")
            return False
        return True

    def do_GET(self):
        if not self.local_request():
            return
        path = urlsplit(self.path).path
        assets = {"/": ("viewer.html", "text/html"), "/viewer.js": ("viewer.js", "text/javascript")}
        if path in assets:
            filename, content_type = assets[path]
            self.respond(HTTPStatus.OK, content_type, (ASSETS / filename).read_text(encoding="utf-8"))
        elif path == "/api/settings":
            self.respond_json(HTTPStatus.OK, {"mode": self.server.mode_name})
        elif path == COLLECTION:
            self.respond_json(HTTPStatus.OK, self.server.store.list())
        elif route := ROUTE.fullmatch(path):
            self.get_conversation(*route.groups())
        else:
            self.error(HTTPStatus.NOT_FOUND, "Page not found.")

    def get_conversation(self, identifier, action):
        try:
            conversation = self.server.open_for_viewer(identifier) if action is None else self.server.store.open(identifier)
        except KeyError:
            self.error(HTTPStatus.NOT_FOUND, "Conversation not found.")
            return
        if action is None:
            self.respond_json(HTTPStatus.OK, conversation)
        elif action == "report.html":
            self.respond(HTTPStatus.OK, "text/html", render_html(conversation))
        elif action == "transcript.md":
            self.respond(HTTPStatus.OK, "text/plain", render_markdown(conversation))
        else:
            self.error(HTTPStatus.NOT_FOUND, "Page not found.")

    def read_object(self):
        length = int(self.headers.get("Content-Length", "0"))
        if self.headers.get_content_type() != "application/json" or not 0 < length <= 1_600_000:
            raise ValueError("Submit a JSON object within the input limit.")
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError("Submit a JSON object.")
        return data

    def do_POST(self):
        if not self.local_request(write=True):
            return
        path = urlsplit(self.path).path
        try:
            data = self.read_object()
        except (ValueError, UnicodeError):
            self.error(HTTPStatus.BAD_REQUEST, "Submit a valid JSON object within the input limit.")
            return
        if path == COLLECTION:
            self.respond_json(HTTPStatus.CREATED, self.server.store.new())
        elif (route := ROUTE.fullmatch(path)) and route[2] == "turns":
            self.submit_turn(route[1], data)
        else:
            self.error(HTTPStatus.NOT_FOUND, "Page not found.")

    def submit_turn(self, conversation_id, data):
        if self.server.mode_name == "history":
            self.error(HTTPStatus.FORBIDDEN, "The viewer is open in history mode.")
            return
        if self.server.mode_name == "live" and data.get("allow_paid") is not True:
            self.error(HTTPStatus.FORBIDDEN, "Confirm this paid OpenRouter run before submitting it.")
            return
        if not self.server.slots.acquire(blocking=False):
            self.error(HTTPStatus.TOO_MANY_REQUESTS, "Wait for one of the active council runs to finish.")
            return
        try:
            turn, first = prepare_run(self.server.store, conversation_id, data.get("question"),
                                      data.get("context", ""), self.server.mode)
        except KeyError:
            self.server.slots.release()
            self.error(HTTPStatus.NOT_FOUND, "Conversation not found.")
            return
        except ValueError as exc:
            self.server.slots.release()
            self.error(HTTPStatus.BAD_REQUEST, str(exc))
            return
        except Exception:
            self.server.slots.release()
            raise
        self.server.start_turn(conversation_id, turn, first)
        self.respond_json(HTTPStatus.ACCEPTED, {"turn_id": turn["id"]})


def serve(port, store, mode, allow_paid, started):
    with Viewer(port, store, mode, allow_paid) as viewer:
        try:
            started({"url": viewer.url, "mode": viewer.mode_name})
            viewer.serve_forever()
        finally:
            viewer.jobs.shutdown()
