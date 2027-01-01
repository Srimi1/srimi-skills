# Solo Deck

A self-contained presentation overhaul and native PowerPoint **Morph** pitch-deck skill that runs solo in ChatGPT, Antigravity, Codex, or Claude Code with **zero external apps, npm installs, hooks, telemetry, or paid APIs**.

## What it does

- **Mode A — Overhaul Existing Deck**: Inspects an existing presentation on a copy, extracts a Fact Ledger, studies 3–4 optional references, commits to a 5-bullet design system, renders 3 genuinely distinct style previews (auto-picking the best match solo), rebuilds live `1920x1080` HTML slides, runs a fact-locked Humanizer pass and WCAG/anti-slop audit, exports editable `.pptx` + vector `.pdf` + visual thumbnails, and delivers a check report.
- **Mode B — Original Morph Pitch Deck**: Builds an original editable 12-slide 16:9 pitch deck (logo reveal, title, contents, 4-block problem, solution, product demo, adaptive market/target-customers, USP, business model diagram, adaptive traction/progress, team with initials circles, and closing) with real OOXML `<p159:morph>` transitions (`1200–1800ms`), `!!` object-pair matching, `<p:fade/>` + instant-cut fallbacks, `[TO CONFIRM: ...]` markers for missing facts, speaker notes, PDF preview, slide thumbnails, and a Morph Pair Map.

## Install

### Agent tools (Antigravity, Codex, Claude Code)
Copy `skills/solo-deck/` into your host's skills directory (for example, `~/.agents/skills/solo-deck/`, `.agents/skills/solo-deck/`, or `~/.claude/skills/solo-deck/`).

### ChatGPT / web chat (paste-only mode)
Copy the contents of [`SKILL.md`](SKILL.md) into a chat (or upload the folder in Code Interpreter / Projects), then paste one of the prompts below.

## Prompt templates

### Overhaul an existing presentation
```text
Use solo-deck (Mode A) to overhaul this presentation.
Presentation: [file path or attached file]
Audience: [who will see it]
Goal: [what they should understand, feel, or do]
References: [3–4 decks/screenshots/sites, or write none]
Brand rules: [colours, fonts, logo rules, or write none]
```

### Build an original Morph pitch deck
```text
Use solo-deck (Mode B) to build an original 12-slide editable PowerPoint Morph pitch deck.
Company or project: [name]
What it does: [one clear sentence]
Audience: [investors, customers, partners, judges, or other]
Goal: [meeting, funding, sales, demo, or other]
Verified facts I can use: [only true facts, numbers, dates, and proof]
Logo, colours and images: [files or write none]
Price or offer: [exact price or write not decided]
```

## Zero-dependency CLI (Python 3.10+ stdlib only)

```sh
python3 scripts/deck_tool.py inspect input.pptx --output-dir work/
python3 scripts/deck_tool.py build-html work/deck-spec.json -o out/deck.html
python3 scripts/deck_tool.py build-pptx work/deck-spec.json -o out/deck.pptx
python3 scripts/deck_tool.py validate-pptx out/deck.pptx --fact-ledger work/facts.json
python3 scripts/deck_tool.py build-pdf work/deck-spec.json -o out/preview.pdf
python3 scripts/deck_tool.py contact-sheet work/deck-spec.json -o out/thumbnails.html
python3 scripts/deck_tool.py audit out/deck.html --pptx out/deck.pptx --fact-ledger work/facts.json
```

Run the offline test suite:

```sh
python3 -B -m unittest discover -s tests -v
```

## Credits

Workflow principles are inspired by `frontend-slides` (MIT), `ui-ux-pro-max-skill` (MIT), `impeccable` (Apache-2.0), `humanizer` (MIT), `anthropics/skills/pptx` (Apache-2.0), and Microsoft's `[MS-PPTX]` / ECMA-376 Morph specification. All scripts, references, and templates in this skill are implemented from scratch using the Python standard library.

## License

MIT
