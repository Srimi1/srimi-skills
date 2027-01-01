"use strict";

const elements = Object.fromEntries(
  ["mode", "new", "history", "title", "exports", "html-export", "markdown-export",
    "notice", "composer", "question", "context", "paid", "consent", "submit", "turns"]
    .map((name) => [name, document.getElementById(name)]),
);
const stageNames = {
  proposals: "Judge proposals",
  reviews: "Rubric review",
  customer: "Customer Seat veto",
  chair: "Chair synthesis",
};
const modeNames = {
  history: "Saved sessions",
  mock: "Mock boardroom",
  live: "Live OpenRouter",
};
const applicabilityNames = {
  applicable: "APPLICABLE — CUSTOMER APPROVED",
  amend_required: "AMENDMENTS REQUIRED — NOT YET APPLICABLE",
  not_applicable: "NOT APPLICABLE — VETOED",
};
const activeStatuses = new Set(["pending", "running"]);
const selectedTabs = new Map();
let sessionMode;
let sessions = [];
let activeId;
let activeSession;
let renderedSession;
let pollTimer;
let selection = 0;
let posting = false;
let nextTabId = 0;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function setNotice(message, error = false) {
  elements.notice.textContent = message;
  elements.notice.hidden = !message;
  elements.notice.classList.toggle("error", error);
}

async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) {
    const message = typeof payload.error === "string" ? payload.error : payload.message;
    throw new Error(message || `Request failed (${response.status}).`);
  }
  return payload;
}

function sessionPath(id) {
  return `/api/sessions/${encodeURIComponent(id)}`;
}

function shortDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function hasActiveTurn() {
  return Boolean(activeSession?.active_turn_ids?.length);
}

function updateFormControls() {
  elements.submit.disabled = posting || hasActiveTurn() || (sessionMode === "live" && !elements.paid.checked);
  elements.submit.textContent = hasActiveTurn() ? "Boardroom running" : "Convene Boardroom";
}

function renderHistory() {
  const oldFocus = elements.history.contains(document.activeElement) ? document.activeElement.dataset.session : null;
  const items = sessions.map((session) => {
    const button = node("button", session.title);
    button.type = "button";
    button.dataset.session = session.id;
    if (session.id === activeId) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => loadSession(session.id));
    return button;
  });
  elements.history.replaceChildren(...items);
  items.find((button) => button.dataset.session === oldFocus)?.focus();
}

function rememberSession(session) {
  const previous = sessions.find((item) => item.id === session.id);
  if (previous?.title === session.title && previous?.updated_at === session.updated_at) return;
  sessions = [
    { id: session.id, title: session.title, updated_at: session.updated_at },
    ...sessions.filter((item) => item.id !== session.id),
  ].sort((first, second) => (second.updated_at || "").localeCompare(first.updated_at || ""));
  renderHistory();
}

function modelCaption(result) {
  const requested = result.requested_model;
  const returned = result.model;
  let label = requested;
  if (!returned) {
    label = `${requested} (returned model unavailable)`;
  } else if (returned !== requested) {
    label = `${returned} (requested ${requested})`;
  }
  return node("p", label, "configured-model");
}

function textBlock(text) {
  return node("pre", text, "model-text");
}

function details(title, content) {
  const disclosure = node("details");
  disclosure.append(node("summary", title), content);
  return disclosure;
}

function renderTabs(results, key, label, renderPanel, labelFn) {
  const tabs = node("div", undefined, "tabs");
  tabs.setAttribute("role", "tablist");
  tabs.setAttribute("aria-label", label);
  const container = node("div");
  container.append(tabs);
  const controls = [];
  const panels = [];
  const remembered = selectedTabs.get(key);
  const initial = remembered < results.length ? remembered : 0;

  function select(index, focus = false) {
    selectedTabs.set(key, index);
    controls.forEach((button, position) => {
      const selected = index === position;
      button.tabIndex = selected ? 0 : -1;
      button.setAttribute("aria-selected", String(selected));
      panels[position].hidden = !selected;
    });
    if (focus) controls[index].focus();
  }

  results.forEach((result, index) => {
    const button = node("button", labelFn ? labelFn(result) : (result.requested_model || result.model));
    const panel = renderPanel(result);
    const prefix = `result-${++nextTabId}`;
    button.type = "button";
    button.id = `${prefix}-tab`;
    button.dataset.focusKey = `${key}-${index}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-controls", prefix);
    panel.id = prefix;
    panel.tabIndex = 0;
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", button.id);
    button.addEventListener("click", () => select(index));
    button.addEventListener("keydown", (event) => {
      const next = {
        ArrowLeft: (index - 1 + results.length) % results.length,
        ArrowRight: (index + 1) % results.length,
        Home: 0,
        End: results.length - 1,
      }[event.key];
      if (next !== undefined) {
        event.preventDefault();
        select(next, true);
      }
    });
    controls.push(button);
    panels.push(panel);
    tabs.append(button);
    container.append(panel);
  });
  select(initial);
  return container;
}

function namedReview(text, labels) {
  return text.replace(/\bProposal [A-Z]+\b/g, (label) => labels[label] ? `${label} (${labels[label]})` : label);
}

function renderGate(turn) {
  const app = turn.applicability || {};
  const status = app.status || "not_applicable";
  const box = node("div", undefined, `gate ${status}`);
  box.append(node("strong", applicabilityNames[status] || status.toUpperCase()));
  const score = app.comfort_score !== null && app.comfort_score !== undefined
    ? `${app.comfort_score}/10 (threshold ${app.threshold ?? turn.comfort_threshold}/10)`
    : "unavailable";
  box.append(node("p", `Comfort score: ${score} · ${app.summary || "No Customer Seat evaluation recorded."}`));
  if (app.dealbreakers?.length) {
    const list = node("ul");
    for (const item of app.dealbreakers) list.append(node("li", item));
    box.append(list);
  }
  return box;
}

function renderStandings(turn) {
  const wrapper = node("div", undefined, "table-wrap");
  wrapper.append(node("h3", "Judge rubric standings"));
  if (!turn.standings.length) {
    wrapper.append(node("p", turn.standings_note || "No comparative standings available.", "quiet"));
    return wrapper;
  }
  const table = node("table");
  const header = table.createTHead().insertRow();
  for (const label of ["Proposal", "Model", "Rank", "Avg", "Legal", "Accuracy", "Growth", "Clarity", "Comfort", "Votes"]) {
    const col = node("th", label);
    col.scope = "col";
    header.append(col);
  }
  const body = table.createTBody();
  for (const standing of turn.standings) {
    const avg = standing.criteria_averages || {};
    const row = body.insertRow();
    const model = node("th", standing.model);
    model.scope = "row";
    row.append(
      node("td", standing.label || ""),
      model,
      node("td", Number(standing.average_rank).toFixed(2)),
      node("td", Number(standing.average_score).toFixed(2)),
      node("td", Number(avg.legal || 0).toFixed(1)),
      node("td", Number(avg.accuracy || 0).toFixed(1)),
      node("td", Number(avg.growth || 0).toFixed(1)),
      node("td", Number(avg.clarity || 0).toFixed(1)),
      node("td", Number(avg.comfort || 0).toFixed(1)),
      node("td", String(standing.votes)),
    );
  }
  wrapper.append(table);
  return wrapper;
}

function renderStages(turn) {
  const stages = node("ul", undefined, "stages");
  stages.setAttribute("aria-label", "Boardroom stage progress");
  for (const [key, label] of Object.entries(stageNames)) {
    const status = turn.stages[key]?.status || "pending";
    stages.append(node("li", `${label} · ${status}`, status));
  }
  return stages;
}

function renderTurn(turn, index) {
  const article = node("article", undefined, "turn");
  const header = node("div", undefined, "turn-head");
  const savedOnly = activeStatuses.has(turn.status) && !activeSession.active_turn_ids?.includes(turn.id);
  const statusLabel = savedOnly ? `Last saved · ${turn.status}` : turn.status;
  header.append(
    node("p", `Turn ${index + 1} · ${shortDate(turn.created_at)}`, "quiet"),
    node("span", statusLabel, `turn-status ${savedOnly ? "" : turn.status}`),
  );
  article.append(header, renderGate(turn), node("h2", "Policy brief"), textBlock(turn.question));
  if (turn.context) article.append(details("Verified context & sources", textBlock(turn.context)));
  article.append(renderStages(turn));

  const proposals = node("section", undefined, "round");
  proposals.append(node("h2", stageNames.proposals));
  proposals.append(turn.proposals.length
    ? renderTabs(
        turn.proposals,
        `${turn.id}-proposals`,
        stageNames.proposals,
        (proposal) => {
          const panel = node("div");
          panel.append(node("p", `${proposal.angle_label || "Judge"} · ${proposal.model || proposal.requested_model}`, "configured-model"), textBlock(proposal.text));
          return panel;
        },
        (proposal) => proposal.angle_label || proposal.requested_model,
      )
    : node("p", "No judge proposals recorded.", "quiet"));
  article.append(proposals);

  const reviews = node("section", undefined, "round");
  reviews.append(node("h2", stageNames.reviews));
  const labels = Object.entries(turn.label_to_model);
  if (labels.length) {
    const entries = node("ul");
    for (const [label, model] of labels) entries.append(node("li", `${label} · ${model}`));
    reviews.append(details("Proposal labels", entries));
  }
  reviews.append(turn.reviews.length
    ? renderTabs(turn.reviews, `${turn.id}-reviews`, stageNames.reviews, (review) => {
        const panel = node("div");
        panel.append(modelCaption(review), node("p", review.valid ? "Accepted rubric ballot" : "Excluded ballot", review.valid ? "quiet" : "issues"));
        if (review.error) panel.append(node("p", review.error, "issues"));
        panel.append(textBlock(namedReview(review.text, turn.label_to_model)));
        return panel;
      })
    : node("p", "No reviews recorded.", "quiet"));
  reviews.append(renderStandings(turn));
  article.append(reviews);

  const customer = node("section", undefined, "round");
  customer.append(node("h2", stageNames.customer));
  if (turn.customer_audit) {
    customer.append(modelCaption(turn.customer_audit), textBlock(turn.customer_audit.text));
  } else {
    customer.append(node("p", `Configured customer seat · ${turn.customer_model}`, "quiet"));
  }
  article.append(customer);

  const synthesis = node("section", undefined, "round");
  synthesis.append(node("h2", stageNames.chair));
  if (turn.chair) {
    synthesis.append(modelCaption(turn.chair), textBlock(turn.chair.text));
  } else {
    synthesis.append(node("p", `Configured chair · ${turn.chair_model}`, "quiet"));
  }
  article.append(synthesis);

  if (turn.errors.length) {
    const issues = node("ul", undefined, "issues");
    for (const issue of turn.errors) {
      const stage = stageNames[issue.stage] || issue.stage;
      issues.append(node("li", `${stage} · ${issue.model || "Boardroom"} · ${issue.message}`));
    }
    article.append(details("Run issues", issues));
  }
  return article;
}

function renderSession() {
  const snapshot = JSON.stringify(activeSession);
  if (snapshot === renderedSession) return;
  renderedSession = snapshot;
  elements.title.textContent = activeSession?.title || "Policy Boardroom";
  elements.exports.hidden = !activeSession?.turns.length;
  if (activeSession) {
    const path = sessionPath(activeSession.id);
    elements["html-export"].href = `${path}/report.html`;
    elements["markdown-export"].href = `${path}/transcript.md`;
  }
  const focusKey = elements.turns.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
  elements.turns.replaceChildren(...(activeSession?.turns.map(renderTurn) || []));
  if (focusKey) {
    const button = [...elements.turns.querySelectorAll("[data-focus-key]")]
      .find((control) => control.dataset.focusKey === focusKey);
    button?.focus();
  }
  updateFormControls();
}

function schedulePoll(id, currentSelection) {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(() => refreshSession(id, currentSelection), 650);
}

async function refreshSession(id, currentSelection) {
  try {
    const session = await request(sessionPath(id));
    if (currentSelection !== selection) return;
    activeSession = session;
    rememberSession(session);
    renderSession();
    if (hasActiveTurn()) schedulePoll(id, currentSelection);
  } catch (error) {
    if (currentSelection !== selection) return;
    setNotice(error.message, true);
    if (hasActiveTurn()) schedulePoll(id, currentSelection);
  }
}

function openSession(id) {
  clearTimeout(pollTimer);
  selection += 1;
  activeId = id;
  activeSession = undefined;
  renderHistory();
  renderSession();
  return selection;
}

async function loadSession(id) {
  setNotice("");
  const currentSelection = openSession(id);
  await refreshSession(id, currentSelection);
}

async function newSession() {
  elements.new.disabled = true;
  setNotice("");
  try {
    const session = await request("/api/sessions", {});
    openSession(session.id);
    activeSession = session;
    rememberSession(session);
    renderSession();
    if (!elements.composer.hidden) elements.question.focus();
  } catch (error) {
    setNotice(error.message, true);
  } finally {
    elements.new.disabled = false;
  }
}

async function sendBrief(event) {
  event.preventDefault();
  const question = elements.question.value.trim();
  if (!question || elements.submit.disabled) return;
  setNotice("");
  posting = true;
  updateFormControls();
  try {
    if (!activeId) {
      const session = await request("/api/sessions", {});
      openSession(session.id);
      activeSession = session;
      rememberSession(session);
      renderSession();
    }
    const id = activeId;
    const currentSelection = selection;
    await request(`${sessionPath(id)}/turns`, {
      question,
      context: elements.context.value.trim(),
      allow_paid: sessionMode === "live" && elements.paid.checked,
    });
    elements.question.value = "";
    elements.context.value = "";
    elements.paid.checked = false;
    await refreshSession(id, currentSelection);
  } catch (error) {
    setNotice(error.message, true);
  } finally {
    posting = false;
    updateFormControls();
  }
}

async function start() {
  try {
    const settings = await request("/api/settings");
    sessionMode = settings.mode;
    elements.mode.textContent = modeNames[sessionMode] || "Local viewer";
    elements.composer.hidden = !["mock", "live"].includes(sessionMode);
    elements.consent.hidden = sessionMode !== "live";
    elements.new.disabled = false;
    updateFormControls();
    sessions = await request("/api/sessions");
    if (sessions.length) await loadSession(sessions[0].id);
  } catch (error) {
    setNotice(error.message, true);
  }
}

elements.new.addEventListener("click", newSession);
elements.composer.addEventListener("submit", sendBrief);
elements.paid.addEventListener("change", updateFormControls);
start();
