const thread = document.getElementById("thread");
const empty = document.getElementById("empty");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const statusEl = document.getElementById("status");
const statusText = document.getElementById("status-text");
const examples = document.getElementById("examples");

let pending = false;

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
    if (data.mode === "offline") {
      setStatus("demo", "演示模式");
    } else {
      setStatus("online", "已连接");
    }
  } catch {
    setStatus("offline", "未连接");
  }
}

function scrollToBottom() {
  thread.scrollTop = thread.scrollHeight;
}

function addMessage(role, text) {
  if (empty && empty.parentNode) {
    empty.remove();
  }

  const wrap = document.createElement("div");
  wrap.className = `msg ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "bot" ? "Y" : "我";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const body = document.createElement("div");
  body.textContent = text;
  bubble.append(body);

  if (role === "bot") {
    wrap.append(avatar, bubble);
  } else {
    wrap.append(bubble, avatar);
  }

  thread.append(wrap);
  scrollToBottom();
  return bubble;
}

function addSources(bubble, sources, mode) {
  if (mode === "refused") {
    const badge = document.createElement("div");
    badge.className = "badge";
    badge.textContent = "没有证据，未作答";
    bubble.prepend(badge);
  } else if (mode === "retrieval") {
    const badge = document.createElement("div");
    badge.className = "badge";
    badge.textContent = "未接模型 · 只给原文";
    bubble.prepend(badge);
  }

  if (!sources || sources.length === 0) {
    return;
  }

  const list = document.createElement("div");
  list.className = "sources";

  const detail = document.createElement("div");
  detail.className = "snippet";
  detail.hidden = true;

  sources.forEach((source) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "source";
    button.textContent = `${source.n}. ${source.title} · ${source.heading}`;
    button.addEventListener("click", () => {
      const text = `${source.source}（相关度 ${source.score}）\n${source.snippet}`;
      if (!detail.hidden && detail.textContent === text) {
        detail.hidden = true;
        return;
      }
      detail.textContent = text;
      detail.hidden = false;
    });
    list.append(button);
  });

  bubble.append(list, detail);
}

function showTyping() {
  const wrap = document.createElement("div");
  wrap.className = "msg bot";

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = "Y";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const dots = document.createElement("span");
  dots.className = "typing";
  for (let index = 0; index < 3; index += 1) {
    dots.append(document.createElement("i"));
  }

  bubble.append(dots);
  wrap.append(avatar, bubble);
  thread.append(wrap);
  scrollToBottom();
  return wrap;
}

function autoSize() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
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

  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    });
    const data = await response.json();
    typing.remove();

    if (!response.ok) {
      addMessage("bot", `出错了：${data.error || `HTTP ${response.status}`}`);
      return;
    }

    const bubble = addMessage("bot", data.answer);
    addSources(bubble, data.sources, data.mode);
  } catch (error) {
    typing.remove();
    addMessage("bot", `连不上后端：${error.message}\n确认 python -m app.server 正在运行。`);
  } finally {
    pending = false;
    sendButton.disabled = false;
    input.focus();
  }
}

sendButton.addEventListener("click", () => send());

input.addEventListener("input", autoSize);

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    send();
  }
});

if (examples) {
  examples.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button) {
      send(button.textContent);
    }
  });
}

checkHealth();
input.focus();
