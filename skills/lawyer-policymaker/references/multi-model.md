# Multi-Model Policy Boardroom Runner

The runner uses Python 3.10+ and its standard library only. Run commands from your project workspace so session history stays in `.lawyer-policymaker/sessions.sqlite3`. Pass `--data-dir PATH` before the subcommand to change the storage directory.

## Offline run

From this skill checkout:

```sh
python3 scripts/policymaker.py run --fixture assets/demo-fixture.json --question "Draft and audit a transparent trial, cancellation, and data-handling policy for our product"
python3 scripts/policymaker.py list
python3 scripts/policymaker.py open SESSION_ID
python3 scripts/policymaker.py export SESSION_ID --output-dir .
python3 scripts/policymaker.py serve --fixture assets/demo-fixture.json --port 0
```

The fixture returns deterministic canned responses with zero network traffic. Open the loopback URL printed by `serve` to create or inspect sessions, review Customer Seat verdicts, and download HTML/Markdown exports.

## Live OpenRouter configuration

Save `config.json` in your working directory (or pass `--config PATH` before the subcommand):

```json
{
  "judge_models": [
    "openai/gpt-5.1",
    "google/gemini-3.1-pro-preview",
    "anthropic/claude-sonnet-4.5"
  ],
  "customer_model": "anthropic/claude-sonnet-4.5",
  "chair_model": "google/gemini-3.1-pro-preview",
  "title_model": null,
  "comfort_threshold": 7,
  "timeout_seconds": 90,
  "max_output_tokens": 3500,
  "max_workers": 4
}
```

Set `OPENROUTER_API_KEY` only in the environment—never inside `config.json` or transcripts. Before calling completions, the runner fetches the public OpenRouter catalog (`GET /api/v1/models`) without credentials to confirm all required models exist.

A live run makes:
- `N` Stage 1 Judge proposal calls (`judge_models`)
- `N` Stage 2 Judge rubric peer-review calls
- `1` Stage 2 Customer Seat audit call (`customer_model`)
- `1` Stage 3 General Counsel Chair synthesis call (`chair_model`)
- `1` optional title call on the first turn when `title_model` is configured

Always obtain explicit user confirmation before passing `--allow-paid` on the CLI or checking the authorization box inside `serve --allow-paid`.

```sh
python3 scripts/policymaker.py run --allow-paid --question-file brief.txt --context-file facts.txt
python3 scripts/policymaker.py serve --allow-paid
```

## Stages & Customer Veto Gate

1. **`proposals`**: Each Judge answers independently from its assigned angle (Regulatory & Privacy, Commercial & Risk, Growth & Trust, Technical Truth — cycled across configured `judge_models`).
2. **`reviews`**: Each Judge scores anonymized `Proposal A..N` on `legal`, `accuracy`, `growth`, `clarity`, and `comfort` (`0`–`10`) and ends with `BOARDROOM RANKING:`.
3. **`customer`**: The `customer_model` inspects the same anonymized proposals using the Customer Comfort Rule and outputs `CUSTOMER AUDIT:` (`COMFORT SCORE`, `PREFERRED PROPOSAL`, `DEALBREAKERS`, `CUSTOMER VERDICT`).
4. **Applicability Gate**:
   - `applicable`: `CUSTOMER VERDICT: APPLICABLE`, `COMFORT SCORE >= comfort_threshold`, and zero dealbreakers.
   - `amend_required`: `CUSTOMER VERDICT: AMEND_REQUIRED` or non-empty dealbreakers with score meeting threshold.
   - `not_applicable`: `CUSTOMER VERDICT: NOT_APPLICABLE`, `COMFORT SCORE < comfort_threshold`, or missing/invalid audit.
5. **`chair`**: The General Counsel Chair receives full evidence plus the Applicability Gate result. When not `applicable`, the Chair is instructed to rewrite/strip every flagged dealbreaker and issue clear remediation gates.

## Verification

```sh
python3 -B -m unittest discover -s tests -v
```
