"""Configuration, providers, and local persistence for the policy boardroom runner."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from policy_engine import TITLE_PROMPT_PREFIX, ProviderError, create_turn, run_turn


MAX_INPUT_BYTES = 250_000
API_ROOT = "https://openrouter.ai/api/v1"
MODEL_ID = re.compile(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.:/-]+")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class Settings:
    judge_models: tuple[str, ...]
    customer_model: str
    chair_model: str
    title_model: str | None
    comfort_threshold: int
    timeout_seconds: float
    max_output_tokens: int
    max_workers: int

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Configuration must be a JSON object.")
        judges = data.get("judge_models")
        if (
            not isinstance(judges, list) or not 2 <= len(judges) <= 26
            or not all(isinstance(model, str) and MODEL_ID.fullmatch(model) for model in judges)
            or len(set(judges)) != len(judges)
        ):
            raise ValueError("Configure 2–26 distinct judge model IDs in 'judge_models'.")
        customer = data.get("customer_model")
        chair = data.get("chair_model")
        title = data.get("title_model")
        if not isinstance(customer, str) or not MODEL_ID.fullmatch(customer):
            raise ValueError("Configure an OpenRouter model ID in 'customer_model'.")
        if not isinstance(chair, str) or not MODEL_ID.fullmatch(chair):
            raise ValueError("Configure an OpenRouter model ID in 'chair_model'.")
        if title is not None and (not isinstance(title, str) or not MODEL_ID.fullmatch(title)):
            raise ValueError("'title_model' must be an OpenRouter model ID or null.")
        threshold = data.get("comfort_threshold", 7)
        if type(threshold) is not int or not 1 <= threshold <= 10:
            raise ValueError("'comfort_threshold' must be an integer from 1 to 10.")
        timeout = data.get("timeout_seconds", 90)
        if type(timeout) not in (int, float) or not 0 < timeout <= 180 or not math.isfinite(timeout):
            raise ValueError("'timeout_seconds' must be positive and at most 180.")
        tokens = data.get("max_output_tokens", 3500)
        if type(tokens) is not int or not 128 <= tokens <= 16_384:
            raise ValueError("'max_output_tokens' must be an integer from 128 to 16384.")
        workers = data.get("max_workers", 4)
        if type(workers) is not int or not 1 <= workers <= 12:
            raise ValueError("'max_workers' must be an integer from 1 to 12.")
        return cls(tuple(judges), customer, chair, title, threshold, timeout, tokens, workers)


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OpenRouter:
    def __init__(self, key, settings):
        self.key = key
        self.settings = settings

    def fetch(self, suffix, data=None):
        headers = {"Accept": "application/json"}
        if data is not None:
            headers.update({
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
            })
        request = Request(API_ROOT + suffix, data=data, headers=headers)
        try:
            with build_opener(NoRedirects()).open(request, timeout=self.settings.timeout_seconds) as response:
                body = response.read(8 * 1024 * 1024 + 1)
            if len(body) > 8 * 1024 * 1024:
                raise ProviderError("OpenRouter returned an oversized response.")
            return json.loads(body)
        except HTTPError as exc:
            exc.close()
            raise ProviderError(f"OpenRouter returned HTTP {exc.code}.") from None
        except (OSError, ValueError):
            raise ProviderError("OpenRouter could not be reached or returned invalid JSON.") from None

    def preflight(self):
        catalog = self.fetch("/models")
        try:
            available = {item["id"] for item in catalog["data"]}
        except (KeyError, TypeError):
            raise ProviderError("OpenRouter returned an invalid model catalog.") from None
        required = set(self.settings.judge_models) | {self.settings.customer_model, self.settings.chair_model}
        missing = sorted(required - available)
        if missing:
            raise ProviderError("Models missing from the current OpenRouter catalog: " + ", ".join(missing))
        return self.settings.title_model if self.settings.title_model in available else None

    def __call__(self, model, messages):
        token_limit = self.settings.max_output_tokens
        if model == self.settings.title_model and messages[0]["content"].startswith(TITLE_PROMPT_PREFIX):
            token_limit = 96
        response = self.fetch("/chat/completions", json.dumps({
            "model": model,
            "messages": messages,
            "max_tokens": token_limit,
        }).encode("utf-8"))
        try:
            return {"model": response["model"], "text": response["choices"][0]["message"]["content"]}
        except (IndexError, KeyError, TypeError):
            raise ProviderError("OpenRouter did not return a text completion.") from None


class MockProvider:
    def __init__(self, responses):
        self.responses = {model: iter(items) for model, items in responses.items()}
        self.lock = Lock()

    def __call__(self, model, messages):
        with self.lock:
            reply = next(self.responses.get(model, iter(())), None)
        if isinstance(reply, str):
            return {"model": model, "text": reply}
        if isinstance(reply, dict):
            if "error" in reply:
                raise ProviderError("The mock fixture marks this response as failed.")
            return {"model": reply.get("model", model), "text": reply.get("text")}
        raise ProviderError("No mock response remains for this model.")


@dataclass(frozen=True)
class RunMode:
    settings: Settings
    fixture: dict | None = None

    def get_provider(self):
        if self.fixture is not None:
            return MockProvider(self.fixture), self.settings.title_model
        key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not key:
            raise ValueError("Set OPENROUTER_API_KEY in the environment for a live run.")
        provider = OpenRouter(key, self.settings)
        return provider, provider.preflight()


def load_mode(config_path, fixture_path):
    path = fixture_path if fixture_path is not None else config_path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        raise ValueError(f"Could not read a JSON configuration from {path}.") from None
    settings = Settings.parse(data)
    if fixture_path is None:
        return RunMode(settings)
    replies = data.get("responses")
    if not isinstance(replies, dict) or not all(isinstance(items, list) for items in replies.values()):
        raise ValueError("A fixture needs a 'responses' object containing per-model lists.")
    return RunMode(settings, replies)


def validate_input(question, context):
    if not isinstance(question, str) or not question.strip() or "\0" in question:
        raise ValueError("Provide a nonempty policy brief.")
    if not isinstance(context, str) or "\0" in context:
        raise ValueError("Context must be text.")
    try:
        size = len(question.encode("utf-8")) + len(context.encode("utf-8"))
    except UnicodeError:
        raise ValueError("Inputs must be valid UTF-8 text.") from None
    if size > MAX_INPUT_BYTES:
        raise ValueError(f"Question and context together must be at most {MAX_INPUT_BYTES} bytes.")


class Store:
    def __init__(self, directory):
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.database = directory / "sessions.sqlite3"
        fd = os.open(self.database, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        with closing(self.connect()) as db, db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError(f"Unsupported session database version {version}.")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(id),
                    created_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS turn_session ON turns(session_id, created_at);
                PRAGMA user_version = 1;
            """)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def new(self):
        now = utc_now()
        session = {"id": str(uuid4()), "title": "New policy session", "created_at": now, "updated_at": now}
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO sessions VALUES (:id, :title, :created_at, :updated_at)", session)
        return {**session, "turns": []}

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("""
                SELECT s.*, COUNT(t.id) AS turn_count
                FROM sessions s LEFT JOIN turns t ON t.session_id = s.id
                GROUP BY s.id ORDER BY s.updated_at DESC, s.id
            """)]

    def open(self, session_id):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if row is None:
                raise KeyError("Session not found.")
            saved = db.execute(
                "SELECT payload FROM turns WHERE session_id = ? ORDER BY created_at, id",
                (session_id,),
            )
            return {**dict(row), "turns": [json.loads(item["payload"]) for item in saved]}

    def add_turn(self, session_id, turn):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute("SELECT 1 FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not exists:
                raise KeyError("Session not found.")
            first = not db.execute("SELECT 1 FROM turns WHERE session_id = ? LIMIT 1", (session_id,)).fetchone()
            db.execute(
                "INSERT INTO turns VALUES (?, ?, ?, ?)",
                (turn["id"], session_id, turn["created_at"], json.dumps(turn)),
            )
            db.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (utc_now(), session_id))
            if first:
                db.execute("UPDATE sessions SET title = ? WHERE id = ?", (turn["title"], session_id))
        return first

    def save_turn(self, session_id, turn, update_title=False):
        with closing(self.connect()) as db, db:
            db.execute(
                "UPDATE turns SET payload = ? WHERE id = ? AND session_id = ?",
                (json.dumps(turn), turn["id"], session_id),
            )
            db.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (utc_now(), session_id))
            if update_title:
                db.execute("UPDATE sessions SET title = ? WHERE id = ?", (turn["title"], session_id))


def prepare_run(store, session_id, question, context, mode):
    validate_input(question, context)
    settings = mode.settings
    turn = create_turn(
        question,
        context,
        list(settings.judge_models),
        settings.customer_model,
        settings.chair_model,
        settings.title_model,
        settings.comfort_threshold,
    )
    first = store.add_turn(session_id, turn)
    return turn, first


def execute_run(store, session_id, turn, first, mode, emit):
    def checkpoint(event):
        store.save_turn(session_id, turn, first and event["type"] == "title_updated")
        emit({"session_id": session_id, **event})

    try:
        provider, title = mode.get_provider()
    except (ProviderError, ValueError) as exc:
        message = str(exc)
        turn["status"] = "failed"
        turn["errors"].append({"stage": "configuration", "model": None, "message": message})
        for stage in turn["stages"].values():
            stage["status"] = "skipped"
        turn["completed_at"] = utc_now()
        checkpoint({
            "type": "stage_error",
            "stage": "configuration",
            "turn_id": turn["id"],
            "status": "failed",
            "message": message,
        })
        checkpoint({"type": "turn_completed", "turn_id": turn["id"], "status": "failed"})
        return turn

    turn["title_model"] = title
    return run_turn(turn, provider, checkpoint, title_requested=first, max_workers=mode.settings.max_workers)
