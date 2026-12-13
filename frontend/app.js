const thread = document.getElementById("thread");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const statusEl = document.getElementById("status");
const statusText = document.getElementById("status-text");
const clearButton = document.getElementById("clear");
const settingsButton = document.getElementById("settings");
const sheet = document.getElementById("sheet");
const sheetClose = document.getElementById("sheet-close");
const saveButton = document.getElementById("save");
const reindexButton = document.getElementById("reindex");
const sheetNote = document.getElementById("sheet-note");
const indexInfo = document.getElementById("index-info");

const fields = {
  corpusDir: document.getElementById("corpus-dir"),
  corpusExclude: document.getElementById("corpus-exclude"),
  chatBase: document.getElementById("chat-base"),
  chatModel: document.getElementById("chat-model"),
  chatKey: document.getElementById("chat-key"),
  allowInference: document.getElementById("allow-inference"),
  embedBase: document.getElementById("embed-base"),
  embedModel: document.getElementById("embed-model"),
  embedKey: document.getElementById("embed-key"),
  embedDim: document.getElementById("embed-dim"),
  droplets: document.getElementById("droplets-toggle"),
};

const EXAMPLE_ICONS = [
  '<svg viewBox="0 0 24 24"><path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Z"/><path d="M9 4v14M15 6v14"/></svg>',
  '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="3.2"/><path d="M5 20c0-3.6 3.1-5.5 7-5.5s7 1.9 7 5.5"/></svg>',
  '<svg viewBox="0 0 24 24"><path d="M12 3c3.3 3.6 5.5 6.3 5.5 9a5.5 5.5 0 1 1-11 0c0-2.7 2.2-5.4 5.5-9Z"/></svg>',
];

function reportClientError(message, detail) {
  try {
    fetch("/api/client-log", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: String(message), detail: String(detail || "") }),
    });
  } catch {
    // reporting must never throw
  }
}

window.addEventListener("error", (event) => {
  reportClientError(event.message, event.filename + ":" + event.lineno + ":" + event.colno);
});
window.addEventListener("unhandledrejection", (event) => {
  reportClientError("unhandledrejection", String(event.reason));
});

let copy = null;
let pending = false;

let sessionId = makeSessionId();
const totals = { rounds: 0, steps: 0, tokens: 0, prompt: 0, cache: 0, speed: 0, context: 0, cacheRate: "0" };
const statsBar = document.getElementById("stats");
const statRounds = document.getElementById("stat-rounds");
const statTokens = document.getElementById("stat-tokens");
const statContext = document.getElementById("stat-context");

function makeSessionId() {
  if (window.crypto && window.crypto.randomUUID) {
    return window.crypto.randomUUID();
  }
  return "s" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
}

function formatTokens(value) {
  if (value >= 1000000) return (value / 1000000).toFixed(1) + "M";
  if (value >= 1000) return (value / 1000).toFixed(1) + "k";
  return String(value);
}

function renderStats() {
  statsBar.hidden = false;
  statRounds.textContent =
    t("stats.rounds", { rounds: totals.rounds, steps: totals.steps }) +
    " · " +
    t("stats.speed", { speed: totals.speed });
  statTokens.textContent =
    t("stats.tokens", { tokens: formatTokens(totals.tokens) }) +
    " · " +
    t("stats.cache", { rate: totals.cacheRate });
  statContext.textContent = t("stats.context", {
    percent: Math.round(totals.context * 100),
  });
}

function applyStats(stats) {
  if (!stats) return;
  totals.rounds += stats.rounds || 0;
  totals.steps += stats.steps || 0;
  totals.tokens += stats.total_tokens || 0;
  totals.prompt += stats.prompt_tokens || 0;
  totals.cache += stats.cache_hit_tokens || 0;
  totals.speed = stats.tokens_per_second || 0;
  totals.context = stats.context_used || 0;
  totals.cacheRate = totals.prompt ? ((totals.cache / totals.prompt) * 100).toFixed(1) : "0";
  renderStats();
}

function lookup(key) {
  return key.split(".").reduce((node, part) => (node == null ? undefined : node[part]), copy);
}

function t(key, values) {
  const template = lookup(key);
  if (typeof template !== "string") {
    return key;
  }
  if (!values) {
    return template;
  }
  return template.replace(/\{(\w+)\}/g, (match, name) =>
    Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match
  );
}

function items(key) {
  const value = lookup(key);
  return Array.isArray(value) ? value.map(String) : [];
}

function applyCopy(root) {
  const scope = root || document;
  scope.querySelectorAll("[data-copy]").forEach((element) => {
    element.textContent = t(element.dataset.copy);
  });
  scope.querySelectorAll("[data-copy-placeholder]").forEach((element) => {
    element.placeholder = t(element.dataset.copyPlaceholder);
  });
  scope.querySelectorAll("[data-copy-title]").forEach((element) => {
    element.title = t(element.dataset.copyTitle);
  });
  scope.querySelectorAll("[data-copy-aria]").forEach((element) => {
    element.setAttribute("aria-label", t(element.dataset.copyAria));
  });
}

async function loadCopy() {
  const response = await fetch("/copy/zh-CN.json", { cache: "no-store" });
  copy = await response.json();
  applyCopy();
  document.title = t("app.title");
}

function setStatus(state, text) {
  statusEl.dataset.state = state;
  statusText.textContent = text;
}

async function checkHealth() {
  try {
    const response = await fetch("/api/health");
    if (!response.ok) {
      throw new Error(String(response.status));
    }
    const data = await response.json();
    const offline = data.mode === "offline";
    setStatus(offline ? "demo" : "online", t(offline ? "status.demo" : "status.connected"));
  } catch {
    setStatus("offline", t("status.offline"));
  }
}

function scrollToBottom() {
  thread.scrollTop = thread.scrollHeight;
}

function sanitize(html) {
  const template = document.createElement("template");
  template.innerHTML = html;
  template.content
    .querySelectorAll("script,style,iframe,object,embed,link,meta")
    .forEach((node) => node.remove());
  template.content.querySelectorAll("*").forEach((element) => {
    [...element.attributes].forEach((attribute) => {
      if (/^on/i.test(attribute.name)) {
        element.removeAttribute(attribute.name);
      }
      if (/^(href|src)$/i.test(attribute.name) && /^\s*javascript:/i.test(attribute.value)) {
        element.removeAttribute(attribute.name);
      }
    });
  });
  return template.innerHTML;
}

function renderMarkdown(text) {
  if (typeof marked === "undefined") {
    return null;
  }
  return sanitize(marked.parse(text, { breaks: true, gfm: true }));
}

function renderEmpty() {
  const section = document.createElement("section");
  section.className = "empty";
  section.id = "empty";

  const heading = document.createElement("h1");
  heading.textContent = t("empty.heading");

  const body = document.createElement("p");
  body.textContent = t("empty.body");

  const examples = document.createElement("div");
  examples.className = "examples";
  examples.id = "examples";
  items("empty.examples").forEach((text, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "example-card";

    const icon = document.createElement("span");
    icon.className = "example-icon";
    icon.innerHTML = EXAMPLE_ICONS[index % EXAMPLE_ICONS.length];

    const body = document.createElement("span");
    body.className = "example-body";
    const title = document.createElement("span");
    title.className = "example-title";
    title.textContent = text;
    body.append(title);

    const arrow = document.createElement("span");
    arrow.className = "example-arrow";
    arrow.textContent = "→";

    button.append(icon, body, arrow);
    examples.append(button);
  });

  section.append(heading, body, examples);
  thread.replaceChildren(section);
  bindExamples();
}

function addMessage(role, text) {
  const empty = document.getElementById("empty");
  if (empty) {
    empty.remove();
  }

  const wrap = document.createElement("div");
  wrap.className = `msg ${role}`;

  const main = document.createElement("div");
  main.className = "msg-main";

  if (role === "user") {
    const label = document.createElement("div");
    label.className = "ask-label";
    label.textContent = t("messages.askLabel");
    main.append(label);
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const html = role === "bot" ? renderMarkdown(text) : null;
  if (html) {
    bubble.innerHTML = html;
  } else {
    bubble.textContent = text;
    bubble.classList.add("plain");
  }

  main.append(bubble);
  wrap.append(main);

  thread.append(wrap);
  scrollToBottom();
  updateScrollButton();
  return wrap;
}

function metaRow(wrap) {
  const main = wrap.querySelector(".msg-main");
  let row = main.querySelector(".answer-meta");
  if (!row) {
    row = document.createElement("div");
    row.className = "answer-meta";
    main.append(row);
  }
  return row;
}

function addCallButton(wrap, count) {
  if (!count) {
    return;
  }
  const button = document.createElement("button");
  button.type = "button";
  button.className = "sources-trigger call-trigger";
  button.textContent = t("calls.open", { count });
  button.addEventListener("click", () => openCallPanel(count));
  metaRow(wrap).append(button);
}

async function openSourcePanel(sources) {
  const panel = document.getElementById("source-panel");
  const body = document.getElementById("source-panel-body");
  const counter = document.getElementById("source-panel-count");
  body.replaceChildren();
  counter.textContent = t("sources.panelCount", { count: sources.length });

  sources.forEach((source) => {
    const item = document.createElement("div");
    item.className = "source-item";

    const index = document.createElement("span");
    index.className = "source-index";
    index.textContent = String(source.n);

    const content = document.createElement("div");
    content.className = "source-body";

    const title = document.createElement("div");
    title.className = "source-title";
    title.textContent = source.title;

    const meta = document.createElement("div");
    meta.className = "source-meta";
    meta.textContent = source.heading + " · " + source.source + " · " + source.score;

    const text = document.createElement("div");
    text.className = "source-text";
    text.textContent = source.snippet;

    content.append(title, meta, text);
    item.append(index, content);
    body.append(item);
  });

  panel.hidden = false;
}

async function openCallPanel(count) {
  const panel = document.getElementById("call-panel");
  const body = document.getElementById("call-panel-body");
  const counter = document.getElementById("call-panel-count");
  body.replaceChildren();
  counter.textContent = t("calls.count", { count });
  panel.hidden = false;

  for (let index = 0; index < count; index += 1) {
    const url =
      "/api/calls?session=" + encodeURIComponent(sessionId) + "&index=" + index;
    let data = null;
    try {
      data = await (await fetch(url)).json();
    } catch {
      continue;
    }
    if (!data || !data.call) {
      continue;
    }

    const call = data.call;
    const block = document.createElement("section");
    block.className = "call-block";

    const head = document.createElement("div");
    head.className = "call-head";

    const title = document.createElement("span");
    title.className = "call-title";
    title.textContent = "#" + index + " " + call.kind;

    const meta = document.createElement("span");
    meta.className = "call-meta";
    meta.textContent =
      call.messages.length + " 条 · " + call.chars + " 字符" +
      (call.tools ? " · tools " + call.tools : "");

    head.append(title, meta);

    const roles = document.createElement("div");
    roles.className = "call-roles";
    (call.summary || []).forEach((item) => {
      const chip = document.createElement("span");
      chip.className = "role-chip";
      chip.dataset.role = item.role;
      chip.textContent = item.role + " " + item.chars;
      roles.append(chip);
    });

    const details = document.createElement("details");
    details.className = "call-details";
    const summary = document.createElement("summary");
    summary.textContent = t("calls.expand");
    const pre = document.createElement("pre");
    pre.className = "call-pre";
    pre.textContent = JSON.stringify(call.messages, null, 2);
    details.append(summary, pre);

    block.append(head, roles, details);
    body.append(block);
  }
}

function closeSourcePanel() {
  document.getElementById("source-panel").hidden = true;
}

function addSources(wrap, sources, mode) {
  const bubble = wrap.querySelector(".bubble");

  if (mode === "refused" || mode === "retrieval") {
    const badge = document.createElement("div");
    badge.className = "badge";
    badge.textContent = t(mode === "refused" ? "badges.refused" : "badges.retrieval");
    bubble.prepend(badge);
  }

  if (!sources || sources.length === 0) {
    return;
  }

  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "sources-trigger";
  trigger.innerHTML =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16M4 12h16M4 19h10" /></svg>';

  const label = document.createElement("span");
  label.textContent = t("sources.trigger", { count: sources.length });
  trigger.append(label);
  trigger.addEventListener("click", () => openSourcePanel(sources));

  metaRow(wrap).append(trigger);
}

function showTyping() {
  const wrap = document.createElement("div");
  wrap.className = "msg bot";

  const main = document.createElement("div");
  main.className = "msg-main";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const dots = document.createElement("span");
  dots.className = "typing";
  for (let index = 0; index < 3; index += 1) {
    dots.append(document.createElement("i"));
  }

  bubble.append(dots);
  main.append(bubble);
  wrap.append(main);
  thread.append(wrap);
  scrollToBottom();
  return wrap;
}

function autoSize() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
}

function clearThread() {
  fetch("/api/session/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session: sessionId }),
  }).catch(() => {});
  sessionId = makeSessionId();
  totals.rounds = 0;
  totals.steps = 0;
  totals.tokens = 0;
  totals.prompt = 0;
  totals.cache = 0;
  totals.speed = 0;
  totals.context = 0;
  totals.cacheRate = "0";
  statsBar.hidden = true;
  renderEmpty();
  input.focus();
}

function describeArgs(argumentsText) {
  try {
    const parsed = JSON.parse(argumentsText || "{}");
    return parsed.query || parsed.keyword || parsed.doc_id || "";
  } catch {
    return "";
  }
}

function createToolRow(wrap, name, argumentsText) {
  let tools = wrap.querySelector(".tools");
  if (!tools) {
    tools = document.createElement("div");
    tools.className = "tools";
    wrap.querySelector(".msg-main").prepend(tools);
  }
  const row = document.createElement("div");
  row.className = "tool-row";
  row.dataset.state = "running";

  const dot = document.createElement("span");
  dot.className = "tool-dot";
  const label = document.createElement("span");
  label.className = "tool-name";
  label.textContent = name;
  const argument = document.createElement("span");
  argument.className = "tool-arg";
  argument.textContent = describeArgs(argumentsText);
  const output = document.createElement("span");
  output.className = "tool-out";
  output.textContent = t("tools.running");

  row.append(dot, label, argument, output);
  tools.append(row);
  return row;
}

function finishToolRow(row, ok, summary) {
  if (!row) {
    return;
  }
  row.dataset.state = ok ? "done" : "error";
  const output = row.querySelector(".tool-out");
  if (output) {
    output.textContent = summary || "";
  }
}

function createStreamBubble() {
  const wrap = document.createElement("div");
  wrap.className = "msg bot";

  const main = document.createElement("div");
  main.className = "msg-main";

  const bubble = document.createElement("div");
  bubble.className = "bubble streaming";

  const textNode = document.createElement("div");
  textNode.className = "stream-text";
  bubble.append(textNode);

  main.append(bubble);
  wrap.append(main);
  thread.append(wrap);
  scrollToBottom();

  return { wrap, bubble, textNode };
}

function renderStreamText(node, source) {
  const html = renderMarkdown(source);
  if (html) {
    node.innerHTML = html;
  } else {
    node.textContent = source;
  }
}

function createStreamView(typing) {
  let stream = null;
  let buffer = "";
  let toolRow = null;
  let lastRender = 0;
  let renderTimer = null;

  function ensureBubble() {
    if (!stream) {
      typing.remove();
      stream = createStreamBubble();
    }
  }

  function handleEvent(event) {
    switch (event.type) {
      case "tool_call":
        ensureBubble();
        toolRow = createToolRow(stream.wrap, event.name, event.arguments);
        return;
      case "tool_result":
        finishToolRow(toolRow, event.ok, event.summary);
        toolRow = null;
        return;
      case "delta":
        ensureBubble();
        buffer += event.text;
        scheduleRender();
        return;
      case "sources":
        if (stream) {
          addSources(stream.wrap, event.sources, "model");
        }
        return;
      case "stats":
        applyStats(event.stats);
        return;
      case "calls":
        if (stream) {
          addCallButton(stream.wrap, event.count);
        }
        return;
      case "error":
        if (!stream) {
          typing.remove();
          addMessage("bot", t("tools.streamFailed", { detail: event.message }));
          return;
        }
        buffer += "\n\n" + t("tools.streamFailed", { detail: event.message });
        renderStreamText(stream.textNode, buffer);
    }
  }

  function renderAt(timestamp) {
    lastRender = timestamp;
    renderStreamText(stream.textNode, buffer);
    scrollToBottom();
  }

  function scheduleRender() {
    const now = performance.now();
    if (now - lastRender > 90) {
      renderAt(now);
      return;
    }
    if (renderTimer) {
      return;
    }
    renderTimer = window.setTimeout(() => {
      renderTimer = null;
      renderAt(performance.now());
    }, 90);
  }

  function finish() {
    if (typing.parentNode) {
      typing.remove();
    }
    if (!stream) {
      addMessage("bot", t("messages.error", { detail: "empty stream" }));
      return;
    }
    renderStreamText(stream.textNode, buffer);
    stream.bubble.classList.remove("streaming");
  }

  function cancelRender() {
    if (renderTimer) {
      window.clearTimeout(renderTimer);
    }
  }

  return { handleEvent, finish, cancelRender };
}

async function send(question) {
  const text = (question !== undefined ? question : input.value).trim();
  if (!text || pending) {
    return;
  }

  input.value = "";
  autoSize();
  addMessage("user", text);
  pending = true;
  sendButton.disabled = true;
  const typing = showTyping();
  const view = createStreamView(typing);
  try {
    const response = await fetch("/api/ask/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text, session: sessionId }),
    });

    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}));
      typing.remove();
      addMessage("bot", t("messages.error", { detail: data.error || `HTTP ${response.status}` }));
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pendingText = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      pendingText += decoder.decode(value, { stream: true });
      const parts = pendingText.split("\n\n");
      pendingText = parts.pop() || "";

      for (const part of parts) {
        const line = part.trim();
        if (!line.startsWith("data:")) {
          continue;
        }
        let event;
        try {
          event = JSON.parse(line.slice(5).trim());
        } catch {
          continue;
        }
        view.handleEvent(event);
      }
    }

    view.finish();
  } catch (error) {
    typing.remove();
    addMessage("bot", t("messages.offline", { detail: error.message }));
  } finally {
    view.cancelRender();
    pending = false;
    sendButton.disabled = false;
    input.focus();
  }
}

async function loadSettings() {
  try {
    const response = await fetch("/api/settings");
    const data = await response.json();
    fields.corpusDir.value = data.corpus.dir || "";
    fields.corpusExclude.value = data.corpus.exclude || "";
    fields.chatBase.value = data.chat.base_url || "";
    fields.chatModel.value = data.chat.model || "";
    fields.chatKey.placeholder = data.chat.key
      ? t("settings.keySaved", { mask: data.chat.key })
      : t("settings.keyPlaceholder");
    fields.embedBase.value = data.embedding.base_url || "";
    fields.embedModel.value = data.embedding.model || "";
    fields.embedKey.placeholder = data.embedding.key
      ? t("settings.keySaved", { mask: data.embedding.key })
      : t("settings.embeddingKeyPlaceholder");
    fields.embedDim.value = data.embedding.dimension || "";
    fields.allowInference.checked = Boolean(data.inference && data.inference.allow);
    if (window.droplets) {
      fields.droplets.checked = window.droplets.isEnabled();
    }

    const mode = t(data.embedding.configured ? "settings.modeApi" : "settings.modeLocal");
    indexInfo.textContent = t("settings.indexInfo", {
      chunks: data.index.chunks,
      width: data.index.width,
      mode,
    });
    return data;
  } catch (error) {
    sheetNote.textContent = t("settings.loadFailed", { detail: error.message });
    return null;
  }
}

async function saveSettings() {
  const payload = {
    corpus_dir: fields.corpusDir.value.trim(),
    corpus_exclude: fields.corpusExclude.value.trim(),
    chat_base_url: fields.chatBase.value.trim(),
    chat_model: fields.chatModel.value.trim(),
    embed_base_url: fields.embedBase.value.trim(),
    embed_model: fields.embedModel.value.trim(),
    embed_dimension: fields.embedDim.value.trim(),
    allow_inference: fields.allowInference.checked,
  };
  if (fields.chatKey.value.trim()) {
    payload.chat_api_key = fields.chatKey.value.trim();
  }
  if (fields.embedKey.value.trim()) {
    payload.embed_api_key = fields.embedKey.value.trim();
  }

  saveButton.disabled = true;
  try {
    const response = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      sheetNote.textContent = t("settings.saveFailed", {
        detail: data.error || response.status,
      });
      return;
    }
    fields.chatKey.value = "";
    fields.embedKey.value = "";
    await loadSettings();
    sheetNote.textContent = t("settings.saved");
    checkHealth();
  } catch (error) {
    sheetNote.textContent = t("settings.saveFailed", { detail: error.message });
  } finally {
    saveButton.disabled = false;
  }
}

async function reindex() {
  reindexButton.disabled = true;
  sheetNote.textContent = t("settings.rebuilding");
  try {
    const response = await fetch("/api/reindex", { method: "POST" });
    const data = await response.json();
    if (!response.ok) {
      sheetNote.textContent = t("settings.reindexFailed", {
        detail: data.error || response.status,
      });
      return;
    }
    sheetNote.textContent = t("settings.rebuilt", {
      chunks: data.chunks,
      dimension: data.dimension,
    });
    await loadSettings();
  } catch (error) {
    sheetNote.textContent = t("settings.reindexFailed", { detail: error.message });
  } finally {
    reindexButton.disabled = false;
  }
}

function openSheet() {
  sheet.hidden = false;
  sheetNote.textContent = "";
  loadSettings();
}

function closeSheet() {
  sheet.hidden = true;
}

function bindExamples() {
  const list = document.getElementById("examples");
  if (!list) {
    return;
  }
  list.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button) {
      send(button.textContent);
    }
  });
}

sendButton.addEventListener("click", () => send());
input.addEventListener("input", autoSize);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    send();
  }
});
settingsButton.addEventListener("click", openSheet);
sheetClose.addEventListener("click", closeSheet);
sheet.addEventListener("click", (event) => {
  if (event.target === sheet) {
    closeSheet();
  }
});
clearButton.addEventListener("click", () => {
  if (thread.querySelector(".msg") && !window.confirm(t("messages.clearConfirm"))) {
    return;
  }
  clearThread();
});
saveButton.addEventListener("click", saveSettings);
fields.droplets.addEventListener("change", () => {
  if (window.droplets) {
    window.droplets.setEnabled(fields.droplets.checked);
  }
});
reindexButton.addEventListener("click", reindex);
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") {
    return;
  }
  if (!sheet.hidden) {
    closeSheet();
    return;
  }
  closeSourcePanel();
});

document.getElementById("source-panel-close").addEventListener("click", closeSourcePanel);
document.getElementById("call-panel-close").addEventListener("click", () => {
  document.getElementById("call-panel").hidden = true;
});

const scrollButton = document.getElementById("scroll-bottom");

function updateScrollButton() {
  const distance = thread.scrollHeight - thread.scrollTop - thread.clientHeight;
  scrollButton.hidden = distance < 160;
}

thread.addEventListener("scroll", updateScrollButton, { passive: true });
scrollButton.addEventListener("click", () => {
  thread.scrollTo({ top: thread.scrollHeight, behavior: "smooth" });
});

async function init() {
  try {
    await loadCopy();
  } catch (error) {
    sheetNote.textContent = String(error.message);
  }
  renderEmpty();
  checkHealth();
  input.focus();
}

init();
