"""Render saved policy boardroom sessions without loading scripts or external assets."""

from html import escape
import re


STAGES = (
    ("proposals", "Judge proposals"),
    ("reviews", "Rubric review"),
    ("customer", "Customer Seat veto"),
    ("chair", "Chair synthesis"),
)
LABEL_PATTERN = re.compile(r"\bProposal [A-Z]+\b")
APPLICABILITY_LABELS = {
    "applicable": "APPLICABLE — CUSTOMER APPROVED",
    "amend_required": "AMENDMENTS REQUIRED — NOT YET APPLICABLE",
    "not_applicable": "NOT APPLICABLE — VETOED",
}


def _named_text(text, labels):
    return LABEL_PATTERN.sub(
        lambda match: f"{match[0]} ({labels[match[0]]})" if match[0] in labels else match[0],
        text,
    )


def _model_name(result):
    requested = result["requested_model"]
    returned = result.get("model")
    if not returned:
        return f"{requested} (returned model unavailable)"
    return returned if returned == requested else f"{returned} (requested {requested})"


def _plain_block(text):
    longest = max((len(part) for part in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def _applicability_summary(turn):
    app = turn.get("applicability") or {}
    status = app.get("status", "not_applicable")
    label = APPLICABILITY_LABELS.get(status, status.upper())
    summary = app.get("summary") or "No applicability evaluation recorded."
    score = app.get("comfort_score")
    threshold = app.get("threshold", turn.get("comfort_threshold", 7))
    score_text = f"{score}/10 (threshold {threshold}/10)" if score is not None else "unavailable"
    return status, label, score_text, summary, app.get("dealbreakers") or []


def render_markdown(session):
    blocks = [
        "# Lawyer Policymaker Boardroom Transcript",
        _plain_block(
            f"{session['title']}\nSession {session['id']}\n"
            f"Created {session['created_at']}\nUpdated {session['updated_at']}"
        ),
    ]
    for number, turn in enumerate(session["turns"], start=1):
        app_status, app_label, score_text, app_summary, dealbreakers = _applicability_summary(turn)
        blocks.extend((
            f"## Turn {number}",
            _plain_block(f"ID {turn['id']}\n{turn['created_at']} · {turn['status']}\nApplicability: {app_label}"),
            "### Policy brief",
            _plain_block(turn["question"]),
        ))
        if turn.get("context"):
            blocks.extend(("### Verified context & sources", _plain_block(turn["context"])))
        blocks.extend((
            "### Applicability Gate",
            _plain_block(
                f"Status: {app_status}\nComfort Score: {score_text}\nSummary: {app_summary}\n"
                + ("Dealbreakers:\n" + "\n".join(f"- {item}" for item in dealbreakers) if dealbreakers else "Dealbreakers: None")
            ),
            "### Stages",
            _plain_block("\n".join(
                f"{title}: {turn['stages'].get(stage, {}).get('status', 'pending')}"
                for stage, title in STAGES
            )),
            "### Judge proposals",
            _plain_block("Judges: " + ", ".join(turn["judge_models"])),
        ))
        if not turn["proposals"]:
            blocks.append("No judge proposals were recorded.")
        for proposal in turn["proposals"]:
            angle = proposal.get("angle_label", "Judge")
            blocks.append(_plain_block(f"{angle} · {_model_name(proposal)}\n\n{proposal['text']}"))

        labels = turn["label_to_model"]
        blocks.append("### Rubric review")
        if labels:
            blocks.append(_plain_block("\n".join(f"{label}: {model}" for label, model in labels.items())))
        if not turn["reviews"]:
            blocks.append("No judge reviews were recorded.")
        for review in turn["reviews"]:
            state = "Accepted rubric ballot" if review["valid"] else f"Excluded ballot. {review.get('error') or 'Invalid ballot.'}"
            ballot = [f"{label} ({labels[label]})" if label in labels else label for label in review.get("ballot", [])]
            ordering = "\n".join(f"{index}. {entry}" for index, entry in enumerate(ballot, start=1))
            blocks.extend((
                _plain_block(f"{_model_name(review)}\n{state}\n{ordering or 'No parsed ballot.'}"),
                "**Original review**",
                _plain_block(review["text"]),
                "**Review with model names**",
                _plain_block(_named_text(review["text"], labels)),
            ))

        blocks.append("### Judge rubric standings")
        if turn["standings"]:
            blocks.append(_plain_block("\n".join(
                f"{row['label']} · {row['model']} · mean rank {row['average_rank']:.2f} · "
                f"mean score {row['average_score']:.2f}/10 · {row['votes']} votes"
                for row in turn["standings"]
            )))
        else:
            blocks.append(_plain_block(turn.get("standings_note") or "No comparative standings are available."))

        blocks.append("### Customer Seat audit")
        customer = turn.get("customer_audit")
        if customer:
            blocks.append(_plain_block(f"{_model_name(customer)}\n\n{customer['text']}"))
        else:
            blocks.append(_plain_block(f"No Customer Seat audit recorded. Configured customer seat: {turn['customer_model']}"))

        blocks.append("### Chair synthesis")
        chair = turn.get("chair")
        if chair:
            blocks.append(_plain_block(f"{_model_name(chair)}\n\n{chair['text']}"))
        else:
            blocks.append(_plain_block(f"No synthesis recorded. Configured chair: {turn['chair_model']}"))

        if turn["errors"]:
            blocks.extend(("### Run issues", _plain_block("\n".join(
                f"{issue['stage']} · {issue.get('model') or 'Boardroom'} · {issue['message']}"
                for issue in turn["errors"]
            ))))
    if not session["turns"]:
        blocks.append("No turns were recorded.")
    return "\n\n".join(blocks) + "\n"


def _stage_status(turn):
    return "".join(
        f"<li><strong>{escape(title)}</strong> <span>{escape(turn['stages'].get(stage, {}).get('status', 'pending'))}</span></li>"
        for stage, title in STAGES
    )


def _standings_table(turn):
    if not turn["standings"]:
        return f"<p>{escape(turn.get('standings_note') or 'No comparative standings are available.')}</p>"
    rows = []
    for row in turn["standings"]:
        avg = row.get("criteria_averages") or {}
        rows.append(
            f"<tr><td>{escape(row.get('label', ''))}</td><th scope=\"row\">{escape(row['model'])}</th>"
            f"<td>{row['average_rank']:.2f}</td><td>{row['average_score']:.2f}</td>"
            f"<td>{avg.get('legal', 0):.1f}</td><td>{avg.get('accuracy', 0):.1f}</td>"
            f"<td>{avg.get('growth', 0):.1f}</td><td>{avg.get('clarity', 0):.1f}</td>"
            f"<td>{avg.get('comfort', 0):.1f}</td><td>{row['votes']:d}</td></tr>"
        )
    return (
        '<div class="table-wrap"><table><thead><tr>'
        '<th scope="col">Proposal</th><th scope="col">Model</th>'
        '<th scope="col">Mean rank</th><th scope="col">Avg</th>'
        '<th scope="col">Legal</th><th scope="col">Accuracy</th>'
        '<th scope="col">Growth</th><th scope="col">Clarity</th>'
        '<th scope="col">Comfort</th><th scope="col">Votes</th>'
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
    )


def _turn_html(turn, number):
    app_status, app_label, score_text, app_summary, dealbreakers = _applicability_summary(turn)
    context = (
        f"<details><summary>Verified context &amp; sources</summary><pre>{escape(turn['context'])}</pre></details>"
        if turn.get("context") else ""
    )
    proposals = "".join(
        f"<details><summary>{escape(proposal.get('angle_label', 'Judge'))} · {escape(_model_name(proposal))}</summary>"
        f"<pre>{escape(proposal['text'])}</pre></details>"
        for proposal in turn["proposals"]
    )
    labels = turn["label_to_model"]
    label_map = (
        f"<details><summary>Proposal labels</summary><ul>"
        f"{''.join(f'<li>{escape(k)} · {escape(v)}</li>' for k, v in labels.items())}</ul></details>"
        if labels else ""
    )
    reviews = []
    for review in turn["reviews"]:
        state = "Accepted rubric ballot" if review["valid"] else f"Excluded ballot. {review.get('error') or 'Invalid ballot.'}"
        ballot_items = "".join(
            f"<li>{escape(f'{lbl} ({labels[lbl]})' if lbl in labels else lbl)}</li>"
            for lbl in review.get("ballot", [])
        )
        ordering = f"<ol>{ballot_items}</ol>" if ballot_items else "<p>No parsed ballot.</p>"
        reviews.append(
            f"<details><summary>{escape(_model_name(review))}</summary>"
            f"<p>{escape(state)}</p>{ordering}"
            f"<details><summary>Original review</summary><pre>{escape(review['text'])}</pre></details>"
            f"<details open><summary>Review with model names</summary><pre>{escape(_named_text(review['text'], labels))}</pre></details>"
            "</details>"
        )
    dealbreaker_html = (
        "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in dealbreakers) + "</ul>"
        if dealbreakers else "<p><strong>Dealbreakers:</strong> None</p>"
    )
    customer = turn.get("customer_audit")
    customer_html = (
        f"<p class=\"muted\">{escape(_model_name(customer))}</p><pre>{escape(customer['text'])}</pre>"
        if customer else f"<p>No Customer Seat audit recorded. Configured customer seat: {escape(turn['customer_model'])}</p>"
    )
    chair = turn.get("chair")
    synthesis = (
        f"<p class=\"muted\">{escape(_model_name(chair))}</p><pre>{escape(chair['text'])}</pre>"
        if chair else f"<p>No synthesis recorded. Configured chair: {escape(turn['chair_model'])}</p>"
    )
    issues = "".join(
        f"<li>{escape(issue['stage'])} · {escape(issue.get('model') or 'Boardroom')} · {escape(issue['message'])}</li>"
        for issue in turn["errors"]
    )
    issue_section = f"<h3>Run issues</h3><ul>{issues}</ul>" if issues else ""
    return f"""<article>
<p class="muted">Turn {number} · {escape(turn['created_at'])} · {escape(turn['status'])}</p>
<div class="gate gate-{escape(app_status)}">
  <strong>{escape(app_label)}</strong>
  <p>Comfort score: {escape(score_text)} · {escape(app_summary)}</p>
  {dealbreaker_html}
</div>
<h2>Policy brief</h2><pre>{escape(turn['question'])}</pre>{context}
<ul class="stages">{_stage_status(turn)}</ul>
<h3>Judge proposals</h3>{proposals or "<p>No judge proposals were recorded.</p>"}
<h3>Rubric review</h3>{label_map}{''.join(reviews) or "<p>No judge reviews were recorded.</p>"}
<h3>Judge rubric standings</h3>{_standings_table(turn)}
<h3>Customer Seat audit</h3>{customer_html}
<h3>Chair synthesis</h3>{synthesis}{issue_section}
</article>"""


def render_html(session):
    turns = "\n".join(_turn_html(turn, number) for number, turn in enumerate(session["turns"], start=1))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(session['title'])} · Lawyer Policymaker</title>
<style>
:root {{ font-family: system-ui,sans-serif; color: #172b33; background: #f2f3ee; line-height: 1.55; }}
body {{ margin: 0; }}
main {{ max-width: 58rem; margin: auto; padding: clamp(1rem,5vw,3.5rem); }}
h1,h2,h3 {{ line-height: 1.2; }}
h1 {{ font-size: clamp(1.9rem,5vw,3rem); letter-spacing: -.04em; margin: .4rem 0 .8rem; }}
article {{ background: #fff; border: 1px solid #d9ded6; border-radius: 1rem; margin: 2rem 0; padding: clamp(1rem,4vw,2.2rem); }}
pre {{ font: inherit; white-space: pre-wrap; overflow-wrap: anywhere; margin: .75rem 0; }}
details {{ padding: .65rem .85rem; border: 1px solid #d9ded6; border-radius: .5rem; margin: .5rem 0; }}
summary {{ cursor: pointer; font-weight: 650; overflow-wrap: anywhere; }}
h3 {{ margin-top: 1.6rem; }}
.muted {{ color: #4a6065; margin: 0; overflow-wrap: anywhere; }}
.gate {{ border-radius: .65rem; padding: 1rem 1.2rem; margin: 1rem 0 1.4rem; border-left: 5px solid #6b7280; background: #f3f4f6; }}
.gate p {{ margin: .35rem 0 0; }}
.gate-applicable {{ border-color: #156d57; background: #e6f4ef; color: #0f4739; }}
.gate-amend_required {{ border-color: #9b6b00; background: #fdf4dc; color: #5c3f00; }}
.gate-not_applicable {{ border-color: #a3262d; background: #fbeaea; color: #6e181d; }}
.stages {{ list-style: none; padding: 0; display: flex; flex-wrap: wrap; gap: .45rem; }}
.stages li {{ background: #e8efeb; border-radius: .4rem; padding: .35rem .6rem; }}
.stages span {{ color: #4a6065; padding-left: .3rem; }}
.table-wrap {{ overflow: auto; }}
table {{ border-collapse: collapse; width: 100%; text-align: left; font-size: .92rem; }}
th,td {{ padding: .5rem; border-bottom: 1px solid #d9ded6; }}
summary:focus-visible {{ outline: 3px solid #13695f; outline-offset: 3px; }}
</style>
</head>
<body><main>
<p class="muted">Lawyer Policymaker · Boardroom Report</p>
<h1>{escape(session['title'])}</h1>
<p class="muted">Updated {escape(session['updated_at'])} · {escape(session['id'])}</p>
{turns or "<p>No turns were recorded.</p>"}
</main></body>
</html>
"""
