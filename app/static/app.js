const state = {
  token: localStorage.getItem("rag_token") || "",
  username: localStorage.getItem("rag_username") || "",
  conversationId: null,
};

const $ = (id) => document.getElementById(id);

function headers(json = true) {
  const value = {};
  if (json) value["Content-Type"] = "application/json";
  if (state.token) value.Authorization = `Bearer ${state.token}`;
  return value;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let payload = {};
  try {
    payload = text ? JSON.parse(text) : {};
  } catch {
    payload = { raw: text };
  }
  if (!response.ok) {
    throw new Error(payload.detail || payload.error || response.statusText);
  }
  return payload;
}

function setStatus(text) {
  $("statusLine").textContent = text;
}

function openAuthModal() {
  $("authModal").classList.remove("hidden");
  $("authModal").setAttribute("aria-hidden", "false");
  $("username").focus();
}

function closeAuthModal() {
  $("authModal").classList.add("hidden");
  $("authModal").setAttribute("aria-hidden", "true");
  $("username").value = "";
  $("password").value = "";
}

function setAuthState() {
  const loggedIn = Boolean(state.token);
  $("accountName").textContent = loggedIn ? state.username || "Signed in" : "Guest";
  $("authState").textContent = loggedIn ? "Authenticated workspace" : "Guest mode";
  $("authOpenBtn").classList.toggle("hidden", loggedIn);
  $("logoutBtn").classList.toggle("hidden", !loggedIn);
}

function clearChatEmptyState() {
  const empty = $("chatWindow").querySelector(".empty-state");
  if (empty) empty.remove();
}

function addMessage(role, text) {
  clearChatEmptyState();
  const node = document.createElement("div");
  node.className = `message ${role}`;
  node.textContent = text;
  $("chatWindow").appendChild(node);
  $("chatWindow").scrollTop = $("chatWindow").scrollHeight;
}

function cleanEvidenceText(value = "") {
  let text = value;
  const answerMatch = text.match(/(?:答案|answer)\s*[：:]\s*([^]+?)(?:\n(?:负责人|owner)\s*[：:]|$)/i);
  if (answerMatch) text = answerMatch[1];
  text = text.replace(/(?:问题|question)\s*[：:].*?(?=(答案|answer)\s*[：:]|$)/gi, "");
  text = text.replace(/(?:负责人|owner)\s*[：:].*/gi, "");
  text = text.replace(/^#+\s*/gm, "");
  text = text.replace(/`([^`]+)`/g, "$1");
  text = text.replace(/\s+/g, " ").trim();
  return text.length > 220 ? `${text.slice(0, 217).trim()}...` : text;
}

function renderSources(sources = []) {
  $("sourceList").innerHTML = "";
  const visibleSources = sources.filter((source, index) => index === 0 || Number(source.score) >= 0.3).slice(0, 3);
  if (!visibleSources.length) {
    $("sourceList").className = "source-list empty-list";
    $("sourceList").textContent = "No sources yet.";
    return;
  }
  $("sourceList").className = "source-list";
  for (const source of visibleSources) {
    const node = document.createElement("div");
    node.className = "source";
    const page = source.page ? ` · page ${source.page}` : "";
    node.innerHTML = `<strong>${escapeHtml(source.file_name)}${page}</strong>
      <div class="source-meta">score ${source.score} · ${escapeHtml(source.file_type || "doc")}</div>
      <p>${escapeHtml(cleanEvidenceText(source.text || ""))}</p>`;
    $("sourceList").appendChild(node);
  }
}

function renderToolLog(result) {
  $("toolLog").textContent = JSON.stringify(
    { tool_calls: result.tool_calls || [], reflection: result.reflection || {} },
    null,
    2,
  );
}

function escapeHtml(value) {
  return value.replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  })[char]);
}

async function refreshHealth() {
  const health = await api("/health");
  $("chunkCount").textContent = `${health.chunks} chunks`;
}

async function loadMe() {
  if (!state.token) return;
  try {
    const user = await api("/auth/me", { headers: headers(false) });
    state.username = user.username;
    localStorage.setItem("rag_username", state.username);
  } catch {
    state.token = "";
    state.username = "";
    localStorage.removeItem("rag_token");
    localStorage.removeItem("rag_username");
  }
  setAuthState();
}

async function register() {
  const payload = { username: $("username").value.trim(), password: $("password").value };
  await api("/auth/register", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  setStatus("Account registered. You can login now.");
}

async function login() {
  const payload = { username: $("username").value.trim(), password: $("password").value };
  const result = await api("/auth/login", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  state.token = result.access_token;
  state.username = result.user.username;
  localStorage.setItem("rag_token", state.token);
  localStorage.setItem("rag_username", state.username);
  setAuthState();
  closeAuthModal();
  setStatus(`Logged in as ${result.user.username}`);
  await Promise.all([refreshConversations(), refreshMemories()]);
}

async function logout() {
  if (state.token) {
    await api("/auth/logout", { method: "POST", headers: headers(false) }).catch(() => {});
  }
  state.token = "";
  state.username = "";
  state.conversationId = null;
  localStorage.removeItem("rag_token");
  localStorage.removeItem("rag_username");
  setAuthState();
  $("conversationList").className = "list empty-list";
  $("conversationList").textContent = "Login to sync conversations.";
  $("memoryList").className = "list empty-list";
  $("memoryList").textContent = "Login to use memories.";
  setStatus("Guest mode");
}

async function uploadDocs() {
  const files = $("fileInput").files;
  if (!files.length) return setStatus("No file selected");
  const form = new FormData();
  for (const file of files) form.append("files", file);
  form.append("build_after_upload", "false");
  const result = await api("/upload", { method: "POST", headers: headers(false), body: form });
  setStatus(`Uploaded ${result.saved.length} file(s)`);
}

async function buildIndex() {
  setStatus("Building index...");
  const result = await api("/ingest", { method: "POST", headers: headers(), body: JSON.stringify({ clear: true }) });
  $("chunkCount").textContent = `${result.chunks} chunks`;
  setStatus(`Indexed ${result.documents} docs / ${result.chunks} chunks`);
}

async function sendChat(event) {
  event.preventDefault();
  const message = $("messageInput").value.trim();
  if (!message) return;
  $("messageInput").value = "";
  addMessage("user", message);
  setStatus("Thinking...");
  const payload = {
    message,
    conversation_id: state.conversationId,
    mode: $("modeSelect").value,
    search_strategy: $("strategySelect").value,
  };
  const result = await api("/chat", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  state.conversationId = result.conversation_id;
  addMessage("assistant", result.answer);
  $("answerStatus").textContent = result.answer_status;
  $("confidenceBadge").textContent = `confidence ${result.retrieval_confidence}`;
  renderSources(result.sources || []);
  renderToolLog(result);
  setStatus(`Done in ${result.latency_ms}ms`);
  if (state.token) refreshConversations();
}

async function refreshConversations() {
  if (!state.token) return;
  const conversations = await api("/conversations", { headers: headers(false) });
  $("conversationList").innerHTML = "";
  $("conversationList").className = conversations.length ? "list" : "list empty-list";
  if (!conversations.length) {
    $("conversationList").textContent = "No conversations yet.";
    return;
  }
  for (const conversation of conversations) {
    const item = document.createElement("div");
    item.className = `list-item ${conversation.id === state.conversationId ? "active" : ""}`;
    item.textContent = conversation.title;
    item.onclick = async () => {
      state.conversationId = conversation.id;
      await loadMessages(conversation.id);
      refreshConversations();
    };
    $("conversationList").appendChild(item);
  }
}

async function loadMessages(conversationId) {
  const messages = await api(`/conversations/${conversationId}/messages`, { headers: headers(false) });
  $("chatWindow").innerHTML = "";
  for (const message of messages) addMessage(message.role, message.content);
}

function newConversation() {
  state.conversationId = null;
  $("chatWindow").innerHTML = `<div class="empty-state"><h3>Start a knowledge-base question</h3><p>Try: 核心数据库多久备份一次？</p></div>`;
  renderSources([]);
  renderToolLog({});
  $("answerStatus").textContent = "idle";
  $("confidenceBadge").textContent = "confidence 0";
  setStatus("New conversation");
}

async function refreshMemories() {
  if (!state.token) return;
  const memories = await api("/memories", { headers: headers(false) });
  $("memoryList").innerHTML = "";
  $("memoryList").className = memories.length ? "list" : "list empty-list";
  if (!memories.length) {
    $("memoryList").textContent = "No memories yet.";
    return;
  }
  for (const memory of memories) {
    const item = document.createElement("div");
    item.className = "list-item";
    item.textContent = memory.content;
    $("memoryList").appendChild(item);
  }
}

async function addMemory() {
  if (!state.token) return openAuthModal();
  const content = $("memoryInput").value.trim();
  if (!content) return;
  await api("/memories", { method: "POST", headers: headers(), body: JSON.stringify({ content }) });
  $("memoryInput").value = "";
  refreshMemories();
}

async function runEvaluation() {
  setStatus("Running evaluation...");
  const result = await api("/evaluate/compare", { method: "POST", headers: headers(), body: JSON.stringify({}) });
  $("evalResult").innerHTML = "";
  for (const item of result.results) {
    const row = document.createElement("div");
    row.className = "metric";
    row.innerHTML = `<strong>${item.strategy}</strong><span>H ${item.hit_at_5}</span><span>M ${item.mrr}</span><span>K ${item.keyword_recall}</span><span>${item.avg_latency_ms}ms</span>`;
    $("evalResult").appendChild(row);
  }
  setStatus(`Best strategy: ${result.best_strategy}`);
}

$("authOpenBtn").onclick = openAuthModal;
$("authCloseBtn").onclick = closeAuthModal;
$("authCloseLayer").onclick = closeAuthModal;
$("registerBtn").onclick = () => register().catch((error) => setStatus(error.message));
$("loginBtn").onclick = () => login().catch((error) => setStatus(error.message));
$("logoutBtn").onclick = () => logout().catch((error) => setStatus(error.message));
$("uploadBtn").onclick = () => uploadDocs().catch((error) => setStatus(error.message));
$("buildBtn").onclick = () => buildIndex().catch((error) => setStatus(error.message));
$("chatForm").onsubmit = (event) => sendChat(event).catch((error) => setStatus(error.message));
$("refreshConversationsBtn").onclick = () => refreshConversations().catch((error) => setStatus(error.message));
$("refreshMemoriesBtn").onclick = () => refreshMemories().catch((error) => setStatus(error.message));
$("newConversationBtn").onclick = newConversation;
$("addMemoryBtn").onclick = () => addMemory().catch((error) => setStatus(error.message));
$("evaluateBtn").onclick = () => runEvaluation().catch((error) => setStatus(error.message));

setAuthState();
loadMe().then(() => {
  refreshHealth().catch(() => {});
  if (state.token) Promise.all([refreshConversations(), refreshMemories()]).catch(() => {});
});
