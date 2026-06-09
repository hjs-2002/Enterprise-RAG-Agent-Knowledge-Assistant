const state = {
  token: localStorage.getItem("rag_token") || "",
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

function setAuthState() {
  $("authState").textContent = state.token ? "Logged in" : "Guest";
}

function addMessage(role, text) {
  const node = document.createElement("div");
  node.className = `message ${role}`;
  node.textContent = text;
  $("chatWindow").appendChild(node);
  $("chatWindow").scrollTop = $("chatWindow").scrollHeight;
}

function renderSources(sources = []) {
  $("sourceList").innerHTML = "";
  for (const source of sources) {
    const node = document.createElement("div");
    node.className = "source";
    node.innerHTML = `<strong>${source.file_name}${source.page ? ` · page ${source.page}` : ""}</strong>
      <div>score ${source.score}</div>
      <p>${escapeHtml(source.text || "")}</p>`;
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

async function register() {
  const payload = { username: $("username").value, password: $("password").value };
  await api("/auth/register", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  setStatus("Registered");
}

async function login() {
  const payload = { username: $("username").value, password: $("password").value };
  const result = await api("/auth/login", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  state.token = result.access_token;
  localStorage.setItem("rag_token", state.token);
  setAuthState();
  setStatus(`Logged in as ${result.user.username}`);
  await Promise.all([refreshConversations(), refreshMemories()]);
}

async function logout() {
  if (state.token) {
    await api("/auth/logout", { method: "POST", headers: headers(false) }).catch(() => {});
  }
  state.token = "";
  state.conversationId = null;
  localStorage.removeItem("rag_token");
  setAuthState();
  $("conversationList").innerHTML = "";
  $("memoryList").innerHTML = "";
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
  $("chatWindow").innerHTML = "";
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
  for (const memory of memories) {
    const item = document.createElement("div");
    item.className = "list-item";
    item.textContent = memory.content;
    $("memoryList").appendChild(item);
  }
}

async function addMemory() {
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
refreshHealth().catch(() => {});
if (state.token) Promise.all([refreshConversations(), refreshMemories()]).catch(() => {});
