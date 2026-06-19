const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const statusEl = document.getElementById("status");
const welcome = document.getElementById("welcome");

let busy = false;

// --- helpers ---
function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

// minimal markdown: **bold**, numbered/bulleted lists, paragraphs
function renderMarkdown(text) {
  const lines = escapeHtml(text).split("\n");
  let html = "";
  let list = null; // 'ol' | 'ul'
  const flush = () => { if (list) { html += `</${list}>`; list = null; } };
  for (let raw of lines) {
    let line = raw.trim();
    line = line.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    const ol = line.match(/^\d+[.)]\s+(.*)$/);
    const ul = line.match(/^[-•*]\s+(.*)$/);
    if (ol) {
      if (list !== "ol") { flush(); html += "<ol>"; list = "ol"; }
      html += `<li>${ol[1]}</li>`;
    } else if (ul) {
      if (list !== "ul") { flush(); html += "<ul>"; list = "ul"; }
      html += `<li>${ul[1]}</li>`;
    } else if (line === "") {
      flush();
    } else {
      flush();
      html += `<p>${line}</p>`;
    }
  }
  flush();
  return html;
}

function addMessage(role, contentHtml, sources) {
  if (welcome && welcome.parentNode) welcome.remove();
  const msg = document.createElement("div");
  msg.className = `msg ${role}`;
  const avatar = role === "user" ? "🧑" : "⚖️";
  let sourcesHtml = "";
  if (sources && sources.length) {
    sourcesHtml = `<div class="sources">${sources
      .map((s) => `<span class="source-chip">${escapeHtml(s)}</span>`)
      .join("")}</div>`;
  }
  msg.innerHTML = `
    <div class="avatar">${avatar}</div>
    <div class="bubble">${contentHtml}${sourcesHtml}</div>`;
  chat.appendChild(msg);
  chat.scrollTop = chat.scrollHeight;
  return msg;
}

function addTyping() {
  return addMessage("bot", `<div class="typing"><span></span><span></span><span></span></div>`);
}

async function ask(question) {
  if (busy || !question.trim()) return;
  busy = true;
  sendBtn.disabled = true;
  addMessage("user", `<p>${escapeHtml(question)}</p>`);
  const typing = addTyping();
  try {
    const resp = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const raw = await resp.text();
    typing.remove();
    let data;
    try {
      data = JSON.parse(raw);
    } catch {
      // не JSON (напр. голий 500) — показуємо сирий текст відповіді сервера
      data = { answer: `Сервер повернув не-JSON (HTTP ${resp.status}): ${raw.slice(0, 300)}`, sources: [] };
    }
    addMessage("bot", renderMarkdown(data.answer || ""), data.sources);
  } catch (e) {
    typing.remove();
    addMessage("bot", `<p>Помилка зʼєднання з сервером: ${escapeHtml(String(e))}</p>`);
  } finally {
    busy = false;
    sendBtn.disabled = false;
    input.focus();
  }
}

// --- events ---
form.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = input.value;
  input.value = "";
  input.style.height = "auto";
  ask(q);
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    form.requestSubmit();
  }
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 160) + "px";
});

document.getElementById("examples")?.addEventListener("click", (e) => {
  if (e.target.classList.contains("example")) {
    input.value = e.target.textContent;
    form.requestSubmit();
  }
});

// --- health ---
(async () => {
  try {
    const r = await fetch("/api/health");
    const d = await r.json();
    if (d.ok) {
      statusEl.textContent = `${d.indexed.toLocaleString("uk")} статей · ${d.model} · build ${d.build || "?"}`;
      statusEl.classList.add("ok");
    } else {
      statusEl.textContent = "помилка індексу";
      statusEl.classList.add("err");
    }
  } catch {
    statusEl.textContent = "офлайн";
    statusEl.classList.add("err");
  }
})();

input.focus();
