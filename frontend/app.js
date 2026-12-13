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
};

let copy = null;
let pending = false;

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

  const glyph = document.createElement("div");
  glyph.className = "empty-glyph";
  glyph.textContent = "Y";

  const heading = document.createElement("h1");
  heading.textContent = t("empty.heading");

  const body = document.createElement("p");
  body.textContent = t("empty.body");

  const examples = document.createElement("div");
  examples.className = "examples";
  examples.id = "examples";
  items("empty.examples").forEach((text) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    examples.append(button);
  });

  section.append(glyph, heading, body, examples);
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

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "bot" ? "Y" : "我";

  const main = document.createElement("div");
  main.className = "msg-main";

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
  if (role === "bot") {
    wrap.append(avatar, main);
  } else {
    wrap.append(main, avatar);
  }

  thread.append(wrap);
  scrollToBottom();
  return wrap;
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

  const box = document.createElement("div");
  box.className = "sources";

  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "sources-trigger";
  trigger.setAttribute("aria-expanded", "false");

  const label = document.createElement("span");
  label.textContent = t("sources.trigger", { count: sources.length });
  const chevron = document.createElement("span");
  chevron.className = "chevron";
  chevron.textContent = "⌄";
  trigger.append(label, chevron);

  const panel = document.createElement("div");
  panel.className = "sources-panel";
  panel.hidden = true;

  sources.forEach((source) => {
    const row = document.createElement("div");
    row.className = "source-row";

    const icon = document.createElement("span");
    icon.className = "source-icon";
    icon.textContent = "▤";

    const body = document.createElement("div");
    body.className = "source-body";

    const title = document.createElement("div");
    title.className = "source-title";
    title.textContent = source.title;

    const meta = document.createElement("div");
    meta.className = "source-meta";
    meta.textContent = `${source.heading} · ${source.source} · ${source.score}`;

    const text = document.createElement("div");
    text.className = "source-text";
    text.textContent = source.snippet;

    body.append(title, meta, text);
    row.append(icon, body);
    panel.append(row);
  });

  trigger.addEventListener("click", () => {
    const willOpen = panel.hidden;
    panel.hidden = !willOpen;
    trigger.setAttribute("aria-expanded", String(willOpen));
    box.dataset.open = willOpen ? "true" : "false";
  });

  box.append(trigger, panel);
  wrap.querySelector(".msg-main").append(box);
}

function showTyping() {
  const wrap = document.createElement("div");
  wrap.className = "msg bot";

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = "Y";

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
  wrap.append(avatar, main);
  thread.append(wrap);
  scrollToBottom();
  return wrap;
}

function autoSize() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
}

function clearThread() {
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

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = "Y";

  const main = document.createElement("div");
  main.className = "msg-main";

  const bubble = document.createElement("div");
  bubble.className = "bubble streaming";

  const textNode = document.createElement("div");
  textNode.className = "stream-text";
  bubble.append(textNode);

  main.append(bubble);
  wrap.append(avatar, main);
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
  let stream = null;
  let buffer = "";
  let toolRow = null;
  let lastRender = 0;
  let renderTimer = null;

  const scheduleRender = () => {
    const now = performance.now();
    if (now - lastRender > 90) {
      lastRender = now;
      renderStreamText(stream.textNode, buffer);
      scrollToBottom();
      return;
    }
    if (renderTimer) {
      return;
    }
    renderTimer = window.setTimeout(() => {
      renderTimer = null;
      lastRender = performance.now();
      renderStreamText(stream.textNode, buffer);
      scrollToBottom();
    }, 90);
  };

  try {
    const response = await fetch("/api/ask/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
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

        if (event.type === "tool_call") {
          if (!stream) {
            typing.remove();
            stream = createStreamBubble();
          }
          toolRow = createToolRow(stream.wrap, event.name, event.arguments);
        } else if (event.type === "tool_result") {
          finishToolRow(toolRow, event.ok, event.summary);
          toolRow = null;
        } else if (event.type === "delta") {
          if (!stream) {
            typing.remove();
            stream = createStreamBubble();
          }
          buffer += event.text;
          scheduleRender();
        } else if (event.type === "sources") {
          if (stream) {
            addSources(stream.wrap, event.sources, "model");
          }
        } else if (event.type === "error") {
          if (!stream) {
            typing.remove();
            addMessage("bot", t("tools.streamFailed", { detail: event.message }));
          } else {
            buffer += "\n\n" + t("tools.streamFailed", { detail: event.message });
            renderStreamText(stream.textNode, buffer);
          }
        }
      }
    }

    if (typing.parentNode) {
      typing.remove();
    }
    if (!stream) {
      addMessage("bot", t("messages.error", { detail: "empty stream" }));
    } else {
      renderStreamText(stream.textNode, buffer);
      stream.bubble.classList.remove("streaming");
    }
  } catch (error) {
    typing.remove();
    addMessage("bot", t("messages.offline", { detail: error.message }));
  } finally {
    if (renderTimer) {
      window.clearTimeout(renderTimer);
    }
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
reindexButton.addEventListener("click", reindex);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !sheet.hidden) {
    closeSheet();
  }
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
