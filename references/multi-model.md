# Multi-model council

The runner uses Python 3.10 or newer and its standard library. Run these commands from the project directory. When invoking an installed skill from a different project, use the full path to its `scripts/council.py`. The runner keeps conversations in `.llm-council/conversations.sqlite3` under the working directory. Pass `--data-dir PATH` before the subcommand to use a different location.

## Offline run

From the project checkout:

```sh
python3 scripts/council.py run --fixture assets/demo-fixture.json --question "Should we launch a workshop before building a course?"
python3 scripts/council.py list
python3 scripts/council.py open CONVERSATION_ID
python3 scripts/council.py export CONVERSATION_ID --output-dir .
python3 scripts/council.py serve --fixture assets/demo-fixture.json --port 0
```

The fixture supplies canned results and makes no network requests. Each turn gets a fresh copy of the fixture. Open the URL printed by `serve` to create or reopen conversations, submit a mock turn, and inspect answers, rankings, and the verdict. Run `serve` without a fixture or live authorization to view existing history.

## Live configuration

Save a local `config.json` in the working directory or pass `--config PATH` before the subcommand. An example four-model roster, checked against the public catalog during implementation:

```json
{
  "models": [
    "openai/gpt-5.1",
    "google/gemini-3.1-pro-preview",
    "anthropic/claude-sonnet-4.5",
    "x-ai/grok-4.3"
  ],
  "chairman_model": "google/gemini-3.1-pro-preview",
  "title_model": null,
  "timeout_seconds": 90,
  "max_output_tokens": 3000,
  "max_workers": 4
}
```

Set `OPENROUTER_API_KEY` in the environment. Keep it out of configuration files and transcripts. Before a live run the client checks the current public catalog for the required models. The optional title model falls back to a local title when unset, unavailable, or unsuccessful. The historical app used GPT-5.1, Gemini 3 Pro Preview, Claude Sonnet 4.5, and Grok 4, with Gemini 3 Pro Preview as chairman and Gemini 2.5 Flash for titles. Several historical model IDs are absent from the current catalog. [Upstream roster](https://github.com/karpathy/llm-council/blob/92e1fccb1bdcf1bab7221aa9ed90f9dc72529131/backend/config.py#L8-L23) · [OpenRouter model catalog](https://openrouter.ai/docs/api/api-reference/models/list-all-models-and-their-properties)

An authorized live run can make two requests per member and one chairman request, with one additional request for an optional model-generated title on the first turn. For four members this is normally nine requests before the optional title. The CLI requires `--allow-paid` on every live run. Live browser use requires `serve --allow-paid` and the confirmation checkbox for each question.

```sh
python3 scripts/council.py run --allow-paid --question-file question.txt
python3 scripts/council.py serve --allow-paid
```

Use `new` to create a conversation without starting a run. Omit `--conversation` to create one as part of a run, or pass `--conversation CONVERSATION_ID` to append an independent question. Pass `--context-file PATH` only for text the user selected for this request. Earlier turns stay in local history.

## Results and partial runs

`run` emits stage and terminal events as newline-delimited JSON, including the conversation ID and turn ID. Use `open` for the stored record and `export` for human-readable reports. A resumed viewer opens the same saved results and does not re-send previous questions. If a process is interrupted, the last committed stage remains available. Start a new run to retry it.

Each reviewer sees the same lettered answers, including its own if available. Reviewer prompts omit the model map and obvious author signatures. A ballot earns a vote only when it has one consecutive ranking for every label, with no duplicates. Standings use average one-based rank and vote counts. Invalid reviews remain available for inspection. A run with zero usable drafts stops before review and synthesis. Partial reviews or a failed chairman leave earlier evidence available.

## Verification

```sh
python3 -B -m unittest discover -s tests -v
```

The test suite uses mock completions, mocked OpenRouter transport, and the loopback viewer. It does not make paid requests.
