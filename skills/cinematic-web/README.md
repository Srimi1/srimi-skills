# Cinematic Web

Upgrade an existing homepage or landing page solo with a continuous, presentation-style **5-act camera-move scroll journey** while keeping routes, forms, auth flows, analytics, privacy/terms links, live-copy facts, accessibility, and mobile speed intact.

## Install

### Agent tools (Antigravity, Codex, Claude Code)
Copy `skills/cinematic-web/` into your host's skills directory (for example, `~/.agents/skills/cinematic-web/`, `.agents/skills/cinematic-web/`, or `~/.claude/skills/cinematic-web/`).

### ChatGPT / web chat (paste-only mode)
Paste [`SKILL.md`](SKILL.md) into a chat along with your homepage source files or site summary and the prompt template below.

## Prompt template

```text
Use cinematic-web to upgrade [site URL / repo path].
Preserve: all routes, forms, auth, analytics, privacy/terms links, and existing copy facts.
Journey sequence: [starting artifact -> diagnostic map -> sample output -> option library -> CTA].
Work on a preview branch and do not deploy to production without my approval.
```

## Zero-dependency audit CLI (Python 3.10+ stdlib only)

```sh
python3 scripts/web_audit.py snapshot path/to/original.html -o work/baseline.json
python3 scripts/web_audit.py verify path/to/upgraded.html --css path/to/styles.css --baseline work/baseline.json
```

Run the offline test suite:

```sh
python3 -B -m unittest discover -s tests -v
```

## License

MIT
