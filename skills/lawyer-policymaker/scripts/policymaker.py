#!/usr/bin/env python3
"""Run, inspect, and export the multi-judge Lawyer Policymaker boardroom."""

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from policy_reports import render_html, render_markdown
from policy_runtime import Store, execute_run, load_mode, prepare_run


def output(data):
    print(json.dumps(data), flush=True)


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data-dir", type=Path, default=Path(".lawyer-policymaker"), help="Local session storage")
    cli.add_argument("--config", type=Path, default=Path("config.json"), help="Live model configuration")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("new", help="Create a policy boardroom session")
    commands.add_parser("list", help="List saved sessions")
    opened = commands.add_parser("open", help="Read one session and its turns")
    opened.add_argument("session")

    run = commands.add_parser("run", help="Run a policy boardroom and print progress as newline-delimited JSON")
    run.add_argument("--session", help="Append to a session, or omit to create one")
    question = run.add_mutually_exclusive_group(required=True)
    question.add_argument("--question")
    question.add_argument("--question-file", type=Path)
    run.add_argument("--context-file", type=Path, help="Verified product facts or NotebookLM source text")
    run.add_argument("--fixture", type=Path, help="Use mock replies with no network requests")
    run.add_argument("--allow-paid", action="store_true", help="Authorize this run to call OpenRouter")

    export = commands.add_parser("export", help="Write a standalone HTML report and Markdown transcript")
    export.add_argument("session")
    export.add_argument("--output-dir", type=Path, default=Path("."))

    view = commands.add_parser("serve", help="Open a loopback viewer in history mode by default")
    view.add_argument("--port", type=int, default=8184, help="Local port (0 for an available port)")
    view.add_argument("--fixture", type=Path, help="Enable offline mock runs")
    view.add_argument("--allow-paid", action="store_true", help="Enable live runs with confirmation for each session")
    return cli


def save_export(path, text):
    temp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".policy-", encoding="utf-8", mode="w", delete=False) as file:
            temp_path = Path(file.name)
            file.write(text)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def export_session(session, directory):
    directory.mkdir(parents=True, exist_ok=True)
    identifier = session["id"]
    page = directory / f"policy-boardroom-report-{identifier}.html"
    transcript = directory / f"policy-boardroom-transcript-{identifier}.md"
    save_export(page, render_html(session))
    save_export(transcript, render_markdown(session))
    output({"html": str(page.resolve()), "markdown": str(transcript.resolve())})


def run_command(args, store):
    question = args.question_file.read_text(encoding="utf-8") if args.question_file else args.question
    context = args.context_file.read_text(encoding="utf-8") if args.context_file else ""
    mode = load_mode(args.config, args.fixture)
    session = args.session or store.new()["id"]
    turn, first = prepare_run(store, session, question, context, mode)
    result = execute_run(store, session, turn, first, mode, output)
    return 1 if result["status"] == "failed" else 0


def main():
    args = parser().parse_args()
    try:
        if args.command == "run" and not (args.fixture or args.allow_paid):
            raise ValueError("Use --fixture for an offline run or explicitly authorize paid OpenRouter calls with --allow-paid.")
        store = Store(args.data_dir)
        if args.command == "new":
            output(store.new())
        elif args.command == "list":
            output(store.list())
        elif args.command == "open":
            output(store.open(args.session))
        elif args.command == "run":
            return run_command(args, store)
        elif args.command == "export":
            export_session(store.open(args.session), args.output_dir)
        elif args.command == "serve":
            from policy_web import serve

            if not 0 <= args.port <= 65535:
                raise ValueError("Port must be between 0 and 65535.")
            mode = load_mode(args.config, args.fixture) if args.fixture or args.allow_paid else None
            serve(args.port, store, mode, args.allow_paid, output)
    except KeyError:
        print("Session not found.", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
