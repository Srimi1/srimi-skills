"""Render saved council evidence without loading scripts or external assets."""

from html import escape
import re


STAGES = (("answers", "Independent answers"), ("reviews", "Peer review"), ("chairman", "Synthesis"))
LABEL_PATTERN = re.compile(r"\bResponse [A-Z]+\b")


def _named_review(text, labels):
    return LABEL_PATTERN.sub(
        lambda match: f"{match[0]} ({labels[match[0]]})" if match[0] in labels else match[0],
        text,
    )


def _model_name(result):
    requested = result["requested_model"]
    returned = result["model"]
    if not returned:
        return f"{requested} (returned model unavailable)"
    return returned if returned == requested else f"{returned} (requested {requested})"


def _rank_note(turn):
    return turn.get("standings_note") or "No comparative standings are available."


def _review_sections(review, labels):
    """Return the same review evidence for both output formats."""
    ballot = review["ballot"]
    if review["valid"]:
        state = "Accepted ballot"
    else:
        detail = review.get("error") or "Ballot did not qualify for the tally."
        state = f"Excluded ballot. {detail}"
    parsed = [f"{label} ({labels[label]})" if label in labels else label for label in ballot]
    return state, parsed, _named_review(review["text"], labels)


def _plain_block(text):
    """Use a fence longer than any backtick sequence in the supplied text."""
    longest = max((len(part) for part in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def render_markdown(conversation):
    """Return a complete Markdown transcript of all saved turns."""
    blocks = [
        "# LLM Council transcript",
        _plain_block(
            f"{conversation['title']}\nConversation {conversation['id']}\n"
            f"Created {conversation['created_at']}\nUpdated {conversation['updated_at']}"
        ),
    ]
    for number, turn in enumerate(conversation["turns"], start=1):
        blocks.extend((
            f"## Turn {number}",
            _plain_block(f"ID {turn['id']}\n{turn['created_at']} · {turn['status']}"),
            "### Question",
            _plain_block(turn["question"]),
        ))
        if turn["context"]:
            blocks.extend(("### Selected context", _plain_block(turn["context"])))
        blocks.extend((
            "### Stages",
            _plain_block("\n".join(
                f"{title}: {turn['stages'].get(stage, {}).get('status', 'pending')}"
                for stage, title in STAGES
            )),
            "### Independent answers",
            _plain_block("Council: " + ", ".join(turn["models"])),
        ))
        if not turn["answers"]:
            blocks.append("No answers were recorded.")
        for answer in turn["answers"]:
            blocks.append(_plain_block(f"{_model_name(answer)}\n\n{answer['text']}"))

        labels = turn["label_to_model"]
        blocks.append("### Peer review")
        if labels:
            blocks.append(_plain_block("\n".join(f"{label}: {model}" for label, model in labels.items())))
        if not turn["reviews"]:
            blocks.append("No reviews were recorded.")
        for review in turn["reviews"]:
            state, ballot, named = _review_sections(review, labels)
            ordering = "\n".join(f"{index}. {entry}" for index, entry in enumerate(ballot, start=1))
            blocks.extend((
                _plain_block(f"{_model_name(review)}\n{state}\n{ordering or 'No parsed ballot.'}"),
                "**Original review**",
                _plain_block(review["text"]),
                "**Review with model names**",
                _plain_block(named),
            ))

        blocks.append("### Aggregate rankings")
        if turn["standings"]:
            blocks.append(_plain_block("\n".join(
                f"{row.get('label', 'Answer')} · {row['model']} · mean rank {row['average_rank']:.2f}"
                f" · {row['votes']} votes"
                for row in turn["standings"]
            )))
        else:
            blocks.append(_plain_block(_rank_note(turn)))

        blocks.append("### Chairman synthesis")
        chairman = turn["chairman"]
        if chairman:
            blocks.append(_plain_block(f"{_model_name(chairman)}\n\n{chairman['text']}"))
        else:
            blocks.append(_plain_block(f"No synthesis recorded. Configured chairman: {turn['chairman_model']}"))
        if turn["errors"]:
            blocks.extend(("### Run issues", _plain_block("\n".join(
                f"{issue['stage']} · {issue.get('model') or 'Council'} · {issue['message']}"
                for issue in turn["errors"]
            ))))
    if not conversation["turns"]:
        blocks.append("No turns were recorded.")
    return "\n\n".join(blocks) + "\n"


def _stage_status(turn):
    return "".join(
        f"<li><strong>{title}</strong> <span>{escape(turn['stages'].get(stage, {}).get('status', 'pending'))}</span></li>"
        for stage, title in STAGES
    )


def _standings_table(turn):
    if not turn["standings"]:
        return f"<p>{escape(_rank_note(turn))}</p>"
    rows = "".join(
        f'<tr><td>{escape(row.get("label", ""))}</td><th scope="row">{escape(row["model"])}</th>'
        f'<td>{row["average_rank"]:.2f}</td><td>{row["votes"]:d}</td></tr>'
        for row in turn["standings"]
    )
    return (
        '<div class="table-wrap"><table><thead><tr><th scope="col">Answer</th><th scope="col">Model</th>'
        '<th scope="col">Mean rank</th><th scope="col">Votes</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def _review_details(review, labels):
    state, ballot, named = _review_sections(review, labels)
    if ballot:
        items = "".join(f"<li>{escape(entry)}</li>" for entry in ballot)
        ordering = f"<ol>{items}</ol>"
    else:
        ordering = "<p>No parsed ballot.</p>"
    return (
        f"<details><summary>{escape(_model_name(review))}</summary>"
        f"<p>{escape(state)}</p>{ordering}"
        f"<details><summary>Original review</summary><pre>{escape(review['text'])}</pre></details>"
        f"<details open><summary>Review with model names</summary><pre>{escape(named)}</pre></details>"
        "</details>"
    )


def _turn_html(turn, number):
    context = ""
    if turn["context"]:
        context = f"<details><summary>Selected context</summary><pre>{escape(turn['context'])}</pre></details>"
    answers = "".join(
        f"<details><summary>{escape(_model_name(answer))}</summary><pre>{escape(answer['text'])}</pre></details>"
        for answer in turn["answers"]
    )
    labels = turn["label_to_model"]
    reviews = "".join(_review_details(review, labels) for review in turn["reviews"])
    label_rows = "".join(f"<li>{escape(label)} · {escape(model)}</li>" for label, model in labels.items())
    label_map = f"<details><summary>Answer labels</summary><ul>{label_rows}</ul></details>" if labels else ""
    chairman = turn["chairman"]
    synthesis = (
        f"<p class=\"muted\">{escape(_model_name(chairman))}</p><pre>{escape(chairman['text'])}</pre>"
        if chairman else f"<p>No synthesis recorded. Configured chairman: {escape(turn['chairman_model'])}</p>"
    )
    issues = "".join(
        f"<li>{escape(issue['stage'])} · {escape(issue.get('model') or 'Council')} · {escape(issue['message'])}</li>"
        for issue in turn["errors"]
    )
    issue_section = f"<h3>Run issues</h3><ul>{issues}</ul>" if issues else ""
    return f"""<article>
<p class="muted">Turn {number} · {escape(turn["created_at"])} · {escape(turn["status"])}</p>
<h2>Question</h2><pre>{escape(turn["question"])}</pre>{context}
<ul class="stages">{_stage_status(turn)}</ul>
<h3>Independent answers</h3>{answers or "<p>No answers were recorded.</p>"}
<h3>Peer review</h3>{label_map}{reviews or "<p>No reviews were recorded.</p>"}
<h3>Aggregate rankings</h3>{_standings_table(turn)}
<h3>Chairman synthesis</h3>{synthesis}{issue_section}
</article>"""


def render_html(conversation):
    """Return an offline report with expandable answers and reviews."""
    turns = "\n".join(_turn_html(turn, number) for number, turn in enumerate(conversation["turns"], start=1))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(conversation["title"])} · LLM Council</title>
<style>
:root {{ font-family: system-ui,sans-serif; color: #172b33; background: #f2f3ee; line-height: 1.55; }}
body {{ margin: 0; }}
main {{ max-width: 52rem; margin: auto; padding: clamp(1rem,5vw,4rem); }}
h1,h2,h3 {{ line-height: 1.2; }}
h1 {{ font-size: clamp(2rem,6vw,3.25rem); letter-spacing: -.04em; margin: .4rem 0 .8rem; }}
article {{ background: #fff; border: 1px solid #d9ded6; border-radius: 1rem; margin: 2rem 0; padding: clamp(1rem,4vw,2.2rem); }}
pre {{ font: inherit; white-space: pre-wrap; overflow-wrap: anywhere; margin: .75rem 0; }}
details {{ padding: .65rem .85rem; border: 1px solid #d9ded6; border-radius: .5rem; margin: .5rem 0; }}
summary {{ cursor: pointer; font-weight: 650; overflow-wrap: anywhere; }}
h3 {{ margin-top: 1.6rem; }}
.muted {{ color: #4a6065; margin: 0; overflow-wrap: anywhere; }}
.stages {{ list-style: none; padding: 0; display: flex; flex-wrap: wrap; gap: .45rem; }}
.stages li {{ background: #e8efeb; border-radius: .4rem; padding: .35rem .6rem; }}
.stages span {{ color: #4a6065; padding-left: .3rem; }}
.table-wrap {{ overflow: auto; }}
table {{ border-collapse: collapse; width: 100%; text-align: left; }}
th,td {{ padding: .5rem; border-bottom: 1px solid #d9ded6; }}
summary:focus-visible {{ outline: 3px solid #13695f; outline-offset: 3px; }}
</style>
</head>
<body><main>
<p class="muted">LLM Council report</p>
<h1>{escape(conversation["title"])}</h1>
<p class="muted">Updated {escape(conversation["updated_at"])} · {escape(conversation["id"])}</p>
{turns or "<p>No turns were recorded.</p>"}
</main></body>
</html>
"""
