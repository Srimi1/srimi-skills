# LLM Council

**Advisor mode** uses five host subagents to pressure-test a decision. The Contrarian, First Principles Thinker, Expansionist, Outsider, and Executor answer independently, review lettered responses, and contribute to a decision brief with HTML and Markdown exports. Ask “council this” or name Advisor mode explicitly.

**Multi-model mode** follows Karpathy's three rounds using OpenRouter. Configured models answer in parallel and rank the anonymized answers. A configured chairman synthesizes the evidence. The skill saves the full conversation and provides a local viewer, HTML report, and Markdown transcript.

## Install the skill

Copy `SKILL.md`, `scripts/`, `assets/`, and `references/` together into the `llm-council` folder under your host's skills directory. Codex user skills go in `~/.agents/skills/`. A Claude Code installation uses `~/.claude/skills/`. See [SKILL.md](SKILL.md) for invocation and the full Advisor workflow.

## Try Multi-model mode offline

Use Python 3.10 or newer from this checkout. The shipped fixture uses canned answers, so you can inspect the complete workflow without an API key.

```sh
python3 scripts/council.py serve --fixture assets/demo-fixture.json --port 0
```

Open the local URL printed by the command and create a conversation. For command-line usage, model configuration, and live approval, see the [multi-model reference](references/multi-model.md). Recorded questions and results are stored locally.

## Credit

- Multi-model methodology by [Andrej Karpathy](https://github.com/karpathy/llm-council).
- Claude Code adaptation inspired by [@olelehmann](https://x.com/olelehmann) and published by [@tenfoldmarc](https://instagram.com/tenfoldmarc).

## License

The original skill README declares MIT for the skill.
