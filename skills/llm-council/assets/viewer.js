"use strict";

const elements = Object.fromEntries(
  ["mode", "new", "history", "title", "exports", "html-export", "markdown-export",
    "notice", "composer", "question", "context", "paid", "consent", "submit", "turns"]
    .map((name) => [name, document.getElementById(name)]),
);
const stageNames = {
  answers: "Independent answers",
  reviews: "Peer review",
  chairman: "Chairman synthesis",
};
const modeNames = {
  history: "Saved conversations",
  mock: "Mock council",
  live: "Live OpenRouter",
};
const activeStatuses = new Set(["pending", "running"]);
const selectedTabs = new Map();
let sessionMode;
let sessions = [];
let activeId;
let activeConversation;
let renderedConversation;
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

function conversationPath(id) {
  return `/api/conversations/${encodeURIComponent(id)}`;
}

function shortDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function hasActiveTurn() {
  return Boolean(activeConversation?.active_turn_ids?.length);
}

function updateFormControls() {
  elements.submit.disabled = posting || hasActiveTurn() || (sessionMode === "live" && !elements.paid.checked);
  elements.submit.textContent = hasActiveTurn() ? "Council running" : "Run council";
}

function renderHistory() {
  const oldFocus = elements.history.contains(document.activeElement) ? document.activeElement.dataset.session : null;
  const items = sessions.map((session) => {
    const button = node("button", session.title);
    button.type = "button";
    button.dataset.session = session.id;
    if (session.id === activeId) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => loadConversation(session.id));
    return button;
  });
  elements.history.replaceChildren(...items);
  items.find((button) => button.dataset.session === oldFocus)?.focus();
}

function rememberConversation(conversation) {
  const previous = sessions.find((item) => item.id === conversation.id);
  if (previous?.title === conversation.title && previous?.updated_at === conversation.updated_at) return;
  sessions = [
    { id: conversation.id, title: conversation.title, updated_at: conversation.updated_at },
    ...sessions.filter((item) => item.id !== conversation.id),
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

function renderTabs(results, key, label, renderPanel) {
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
    const button = node("button", result.requested_model || result.model);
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

function answerPanel(answer) {
  const panel = node("div");
  panel.append(modelCaption(answer), textBlock(answer.text));
  return panel;
}

function namedReview(text, labels) {
  return text.replace(/\bResponse [A-Z]+\b/g, (label) => labels[label] ? `${label} (${labels[label]})` : label);
}

function reviewPanel(review, labels) {
  const panel = node("div");
  const note = review.valid ? "Accepted ballot" : "Excluded ballot";
  panel.append(modelCaption(review), node("p", note, review.valid ? "quiet" : "issues"));
  if (review.error) panel.append(node("p", review.error, "issues"));
  if (review.ballot.length) {
    const ballot = node("ol");
    for (const label of review.ballot) {
      ballot.append(node("li", labels[label] ? `${label} · ${labels[label]}` : label));
    }
    panel.append(ballot);
  } else {
    panel.append(node("p", "No parsed ballot.", "quiet"));
  }
  panel.append(textBlock(namedReview(review.text, labels)), details("Original review", textBlock(review.text)));
  return panel;
}

function renderStandings(turn) {
  const wrapper = node("div", undefined, "table-wrap");
  wrapper.append(node("h3", "Aggregate rankings"));
  if (!turn.standings.length) {
    wrapper.append(node("p", turn.standings_note || "No comparative standings available.", "quiet"));
    return wrapper;
  }
  const table = node("table");
  const header = table.createTHead().insertRow();
  for (const label of ["Answer", "Model", "Mean rank", "Votes"]) {
    const column = node("th", label);
    column.scope = "col";
    header.append(column);
  }
  const body = table.createTBody();
  for (const standing of turn.standings) {
    const row = body.insertRow();
    const model = node("th", standing.model);
    model.scope = "row";
    row.append(node("td", standing.label || ""), model,
      node("td", Number(standing.average_rank).toFixed(2)), node("td", String(standing.votes)));
  }
  wrapper.append(table);
  return wrapper;
}

function renderStages(turn) {
  const stages = node("ul", undefined, "stages");
  stages.setAttribute("aria-label", "Council stage progress");
  for (const [key, label] of Object.entries(stageNames)) {
    const status = turn.stages[key]?.status || "pending";
    stages.append(node("li", `${label} · ${status}`, status));
  }
  return stages;
}

function renderTurn(turn, index) {
  const article = node("article", undefined, "turn");
  const header = node("div", undefined, "turn-head");
  const savedOnly = activeStatuses.has(turn.status) && !activeConversation.active_turn_ids?.includes(turn.id);
  const statusLabel = savedOnly ? `Last saved · ${turn.status}` : turn.status;
  header.append(node("p", `Turn ${index + 1} · ${shortDate(turn.created_at)}`, "quiet"),
    node("span", statusLabel, `turn-status ${savedOnly ? "" : turn.status}`));
  article.append(header, node("h2", "Question"), textBlock(turn.question));
  if (turn.context) article.append(details("Selected context", textBlock(turn.context)));
  article.append(renderStages(turn));

  const answers = node("section", undefined, "round");
  answers.append(node("h2", stageNames.answers));
  answers.append(turn.answers.length
    ? renderTabs(turn.answers, `${turn.id}-answers`, stageNames.answers, answerPanel)
    : node("p", "No answers recorded.", "quiet"));
  article.append(answers);

  const reviews = node("section", undefined, "round");
  reviews.append(node("h2", stageNames.reviews));
  const labels = Object.entries(turn.label_to_model);
  if (labels.length) {
    const entries = node("ul");
    for (const [label, model] of labels) entries.append(node("li", `${label} · ${model}`));
    reviews.append(details("Answer labels", entries));
  }
  reviews.append(turn.reviews.length
    ? renderTabs(turn.reviews, `${turn.id}-reviews`, stageNames.reviews, (review) => reviewPanel(review, turn.label_to_model))
    : node("p", "No reviews recorded.", "quiet"));
  reviews.append(renderStandings(turn));
  article.append(reviews);

  const synthesis = node("section", undefined, "round");
  synthesis.append(node("h2", stageNames.chairman));
  if (turn.chairman) {
    synthesis.append(modelCaption(turn.chairman), textBlock(turn.chairman.text));
  } else {
    synthesis.append(node("p", `Configured chairman · ${turn.chairman_model}`, "quiet"));
  }
  article.append(synthesis);
  if (turn.errors.length) {
    const issues = node("ul", undefined, "issues");
    for (const issue of turn.errors) {
      const stage = stageNames[issue.stage] || issue.stage;
      issues.append(node("li", `${stage} · ${issue.model || "Council"} · ${issue.message}`));
    }
    article.append(details("Run issues", issues));
  }
  return article;
}

function renderConversation() {
  const snapshot = JSON.stringify(activeConversation);
  if (snapshot === renderedConversation) return;
  renderedConversation = snapshot;
  elements.title.textContent = activeConversation?.title || "Conversations";
  elements.exports.hidden = !activeConversation?.turns.length;
  if (activeConversation) {
    const path = conversationPath(activeConversation.id);
    elements["html-export"].href = `${path}/report.html`;
    elements["markdown-export"].href = `${path}/transcript.md`;
  }
  const focusKey = elements.turns.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
  elements.turns.replaceChildren(...(activeConversation?.turns.map(renderTurn) || []));
  if (focusKey) {
    const button = [...elements.turns.querySelectorAll("[data-focus-key]")]
      .find((control) => control.dataset.focusKey === focusKey);
    button?.focus();
  }
  updateFormControls();
}

function schedulePoll(id, currentSelection) {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(() => refreshConversation(id, currentSelection), 650);
}

async function refreshConversation(id, currentSelection) {
  try {
    const conversation = await request(conversationPath(id));
    if (currentSelection !== selection) return;
    activeConversation = conversation;
    rememberConversation(conversation);
    renderConversation();
    if (hasActiveTurn()) schedulePoll(id, currentSelection);
  } catch (error) {
    if (currentSelection !== selection) return;
    setNotice(error.message, true);
    if (hasActiveTurn()) schedulePoll(id, currentSelection);
  }
}

function openConversation(id) {
  clearTimeout(pollTimer);
  selection += 1;
  activeId = id;
  activeConversation = undefined;
  renderHistory();
  renderConversation();
  return selection;
}

async function loadConversation(id) {
  setNotice("");
  const currentSelection = openConversation(id);
  await refreshConversation(id, currentSelection);
}

async function newConversation() {
  elements.new.disabled = true;
  setNotice("");
  try {
    const conversation = await request("/api/conversations", {});
    openConversation(conversation.id);
    activeConversation = conversation;
    rememberConversation(conversation);
    renderConversation();
    if (!elements.composer.hidden) elements.question.focus();
  } catch (error) {
    setNotice(error.message, true);
  } finally {
    elements.new.disabled = false;
  }
}

async function sendQuestion(event) {
  event.preventDefault();
  const question = elements.question.value.trim();
  if (!question || elements.submit.disabled) return;
  setNotice("");
  posting = true;
  updateFormControls();
  try {
    if (!activeId) {
      const conversation = await request("/api/conversations", {});
      openConversation(conversation.id);
      activeConversation = conversation;
      rememberConversation(conversation);
      renderConversation();
    }
    const id = activeId;
    const currentSelection = selection;
    await request(`${conversationPath(id)}/turns`, {
      question,
      context: elements.context.value.trim(),
      allow_paid: sessionMode === "live" && elements.paid.checked,
    });
    elements.question.value = "";
    elements.context.value = "";
    elements.paid.checked = false;
    await refreshConversation(id, currentSelection);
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
    sessions = await request("/api/conversations");
    if (sessions.length) await loadConversation(sessions[0].id);
  } catch (error) {
    setNotice(error.message, true);
  }
}

elements.new.addEventListener("click", newConversation);
elements.composer.addEventListener("submit", sendQuestion);
elements.paid.addEventListener("change", updateFormControls);
start();
