const state = {
  token: localStorage.getItem("rag_token") || "",
  username: localStorage.getItem("rag_username") || "",
  conversationId: null,
  mode: localStorage.getItem("rag_mode") || "rag",
  strategy: localStorage.getItem("rag_strategy") || "hybrid_rerank",
  uploadedFiles: [],
  health: null,
  currentPanel: "chat",
};

const $ = (id) => document.getElementById(id);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function initApp() {
  applyTheme(localStorage.getItem("rag_theme") || "pink");
  bindEvents();
  setAuthState();
  setMode(state.mode);
  setStrategy(state.strategy);
  renderEmptyState();
  refreshHealth({ silent: true });
  loadMe().then(() => {
    if (state.token) {
      Promise.allSettled([loadConversations(), loadMemories()]);
    }
  });
}

function authHeaders(json = true) {
  const headers = {};
  if (json) headers["Content-Type"] = "application/json";
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  return headers;
}

async function apiRequest(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let payload = {};
  try {
    payload = text ? JSON.parse(text) : {};
  } catch {
    payload = { raw: text };
  }
  if (!response.ok) {
    throw new Error(payload.detail || payload.error || response.statusText || "请求失败");
  }
  if (payload && payload.ok === false) {
    throw new Error(payload.error || "操作未成功");
  }
  return payload;
}

function bindEvents() {
  safeOn("authOpenBtn", "click", openAuthModal);
  safeOn("authCloseBtn", "click", closeAuthModal);
  safeOn("authCloseLayer", "click", closeAuthModal);
  safeOn("registerBtn", "click", () => wrap(register, "正在注册...")());
  safeOn("loginBtn", "click", () => wrap(login, "正在登录...")());
  safeOn("logoutBtn", "click", () => wrap(logout, "正在登出...")());
  safeOn("chatForm", "submit", sendMessage);
  safeOn("clearChatBtn", "click", clearCurrentChat);
  safeOn("createConversationBtn", "click", createConversation);
  safeOn("refreshConversationsBtn", "click", () => wrap(loadConversations, "正在刷新历史记录...")());
  safeOn("refreshMemoriesBtn", "click", () => wrap(loadMemories, "正在刷新长期记忆...")());
  safeOn("addMemoryBtn", "click", () => wrap(addMemory, "正在新增记忆...")());
  safeOn("uploadBtn", "click", () => wrap(uploadFile, "正在上传...")());
  safeOn("buildBtn", "click", () => wrap(buildIndex, "正在构建知识库...")());
  safeOn("buildShortcutBtn", "click", () => wrap(buildIndex, "正在构建知识库...")());
  safeOn("uploadShortcutBtn", "click", () => openDrawer("knowledge"));
  safeOn("attachBtn", "click", () => openDrawer("knowledge"));
  safeOn("healthBtn", "click", () => wrap(refreshHealth, "正在检测服务状态...")());
  safeOn("llmTestBtn", "click", () => wrap(testLLM, "正在检测 LLM...")());
  refreshGraphHealth().catch(() => {});
  safeOn("evaluateBtn", "click", () => wrap(runEvaluation, "正在评估检索策略...")("hybrid_rerank"));
  safeOn("compareBtn", "click", () => wrap(compareStrategies, "正在对比检索策略...")());
  safeOn("reportBtn", "click", () => wrap(loadReport, "正在生成评估报告...")());
  safeOn("drawerCloseBtn", "click", () => openDrawer("chat"));
  safeOn("moreBtn", "click", () => openDrawer("settings"));

  const strategy = $("strategySelect");
  if (strategy) {
    strategy.addEventListener("change", (event) => setStrategy(event.target.value));
  }

  $$('input[name="mode"]').forEach((input) => {
    input.checked = input.value === state.mode;
    input.addEventListener("change", () => setMode(input.value));
  });

  $$('[data-panel]').forEach((button) => {
    button.addEventListener("click", () => {
      const panel = button.dataset.panel;
      if (button.id === "newConversationBtn") {
        newConversation();
        openDrawer("chat");
        return;
      }
      openDrawer(panel);
    });
  });

  $$(".theme-option").forEach((button) => {
    button.addEventListener("click", () => applyTheme(button.dataset.theme));
  });

  $$(".prompt-card").forEach((card) => {
    card.addEventListener("click", () => fillAndSend(card.dataset.prompt || card.textContent.trim()));
  });

  const input = $("messageInput");
  if (input) {
    input.addEventListener("input", autoGrowTextarea);
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        $("chatForm")?.requestSubmit();
      }
    });
  }

  setupDropzone();
}

function safeOn(id, event, handler) {
  const node = $(id);
  if (node) node.addEventListener(event, handler);
}

function wrap(fn, loadingText) {
  return async (...args) => {
    setStatus(loadingText);
    try {
      return await fn(...args);
    } catch (error) {
      showToast(error.message || "操作失败", "error");
      setStatus("操作遇到一点问题");
      throw error;
    }
  };
}

function setStatus(text, subline = "") {
  if ($("statusLine")) $("statusLine").textContent = text;
  if ($("systemSubline") && subline) $("systemSubline").textContent = subline;
}

function setMode(mode) {
  state.mode = mode || "rag";
  localStorage.setItem("rag_mode", state.mode);
  $$('input[name="mode"]').forEach((input) => {
    input.checked = input.value === state.mode;
  });
  if ($("modeBadge")) $("modeBadge").textContent = state.mode === "agent" ? "Agent 模式" : "RAG 模式";
}

function setStrategy(strategy) {
  state.strategy = strategy || "hybrid_rerank";
  localStorage.setItem("rag_strategy", state.strategy);
  if ($("strategySelect")) $("strategySelect").value = state.strategy;
  if ($("strategyStatus")) $("strategyStatus").textContent = state.strategy;
}

function applyTheme(theme = "pink") {
  document.documentElement.dataset.theme = theme === "pink" ? "" : theme;
  localStorage.setItem("rag_theme", theme);
  $$(".theme-option").forEach((button) => button.classList.toggle("active", button.dataset.theme === theme));
}

function openDrawer(panel = "chat") {
  state.currentPanel = panel;
  const titleMap = {
    chat: ["Assistant Panel", "对话详情"],
    history: ["Conversation", "历史记录"],
    knowledge: ["Knowledge Base", "知识库管理"],
    memory: ["Long-term Memory", "长期记忆"],
    evaluate: ["Evaluation", "检索评估"],
    settings: ["Settings", "设置"],
  };
  const [eyebrow, title] = titleMap[panel] || titleMap.chat;
  if ($("drawerEyebrow")) $("drawerEyebrow").textContent = eyebrow;
  if ($("drawerTitle")) $("drawerTitle").textContent = title;
  $$(".drawer-panel").forEach((node) => node.classList.toggle("active", node.id === `panel-${panel}`));
  $$(".nav-item").forEach((node) => node.classList.toggle("active", node.dataset.panel === panel));
}

function openAuthModal() {
  const modal = $("authModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  modal.setAttribute("aria-hidden", "false");
  $("username")?.focus();
}

function closeAuthModal() {
  const modal = $("authModal");
  if (!modal) return;
  modal.classList.add("hidden");
  modal.setAttribute("aria-hidden", "true");
  if ($("username")) $("username").value = "";
  if ($("password")) $("password").value = "";
}

function setAuthState() {
  const loggedIn = Boolean(state.token);
  if ($("accountName")) $("accountName").textContent = loggedIn ? state.username || "已登录用户" : "Guest";
  if ($("authState")) $("authState").textContent = loggedIn ? "已同步工作区" : "访客模式";
  $("authOpenBtn")?.classList.toggle("hidden", loggedIn);
  $("logoutBtn")?.classList.toggle("hidden", !loggedIn);
}

async function register() {
  const payload = readAuthPayload();
  await apiRequest("/auth/register", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
  showToast("注册成功，现在可以登录啦", "success");
  setStatus("账号已注册");
}

async function login() {
  const payload = readAuthPayload();
  const result = await apiRequest("/auth/login", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
  state.token = result.access_token;
  state.username = result.user?.username || payload.username;
  localStorage.setItem("rag_token", state.token);
  localStorage.setItem("rag_username", state.username);
  setAuthState();
  closeAuthModal();
  showToast(`欢迎回来，${state.username}`, "success");
  setStatus("RAG助手在线中...", "历史记录和长期记忆已同步");
  await Promise.allSettled([loadConversations(), loadMemories()]);
}

function readAuthPayload() {
  const username = $("username")?.value.trim() || "";
  const password = $("password")?.value || "";
  if (!username || !password) throw new Error("请输入用户名和密码");
  return { username, password };
}

async function logout() {
  if (state.token) {
    await apiRequest("/auth/logout", { method: "POST", headers: authHeaders(false) }).catch(() => {});
  }
  state.token = "";
  state.username = "";
  state.conversationId = null;
  localStorage.removeItem("rag_token");
  localStorage.removeItem("rag_username");
  setAuthState();
  renderListMessage("conversationList", "登录后同步历史记录。");
  renderListMessage("memoryList", "登录后可管理长期记忆。");
  showToast("已退出登录", "success");
  setStatus("访客模式", "仍然可以体验基础问答");
}

async function loadMe() {
  if (!state.token) return;
  try {
    const user = await apiRequest("/auth/me", { headers: authHeaders(false) });
    state.username = user.username || state.username;
    localStorage.setItem("rag_username", state.username);
  } catch {
    state.token = "";
    state.username = "";
    localStorage.removeItem("rag_token");
    localStorage.removeItem("rag_username");
  } finally {
    setAuthState();
  }
}

function renderEmptyState() {
  const chat = $("chatWindow");
  if (!chat) return;
  chat.innerHTML = `
    <div class="empty-state">
      <div class="empty-mascot">🤖</div>
      <h2>你好呀，我是 RAG 知识库助手</h2>
      <p>我可以帮你查询文档、总结资料、调用工具，并给出可靠的引用来源。</p>
      <div class="prompt-cards">
        <button class="prompt-card" type="button" data-prompt="帮我总结知识库里的主要制度">帮我总结知识库里的主要制度</button>
        <button class="prompt-card" type="button" data-prompt="数据库多久备份一次？">数据库多久备份一次？</button>
        <button class="prompt-card" type="button" data-prompt="对比不同检索策略的效果">对比不同检索策略的效果</button>
      </div>
    </div>`;
  $$(".prompt-card", chat).forEach((card) => {
    card.addEventListener("click", () => fillAndSend(card.dataset.prompt || card.textContent.trim()));
  });
}

function clearCurrentChat() {
  state.conversationId = null;
  renderEmptyState();
  renderSources([]);
  renderToolCalls([], {});
  updateAnswerMeta({ answer_status: "idle", retrieval_confidence: 0 });
  setStatus("当前对话已清空", "可以开始新的知识库问题");
}

function newConversation() {
  clearCurrentChat();
  showToast("已开启新会话", "success");
}

async function createConversation() {
  if (!state.token) return openAuthModal();
  const conversation = await apiRequest("/conversations", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ title: "New conversation" }),
  });
  state.conversationId = conversation.id;
  renderEmptyState();
  await loadConversations();
  showToast("新会话已创建", "success");
}

async function fillAndSend(text) {
  if ($("messageInput")) {
    $("messageInput").value = text;
    autoGrowTextarea({ target: $("messageInput") });
  }
  $("chatForm")?.requestSubmit();
}

async function sendMessage(event) {
  event.preventDefault();
  const input = $("messageInput");
  const message = input?.value.trim() || "";
  if (!message) return;
  input.value = "";
  autoGrowTextarea({ target: input });
  renderMessage("user", message);
  const thinkingId = renderThinking();
  setStatus("RAG助手思考中...", `${state.mode === "agent" ? "Agent" : "RAG"} · ${state.strategy}`);

  const payload = {
    message,
    conversation_id: state.conversationId,
    mode: state.mode,
    search_strategy: state.strategy,
  };

  try {
    const result = await apiRequest("/chat", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
    removeNode(thinkingId);
    state.conversationId = result.conversation_id || state.conversationId;
    await streamAssistantMessage(normalizeAnswer(result), result);
    renderSources(result.sources || []);
    renderToolCalls(result.tool_calls || [], result.reflection || {});
    updateAnswerMeta(result);
    setStatus(`回答完成 · ${result.latency_ms || 0}ms`, renderStatusLine(result));
    if (state.token) loadConversations().catch(() => {});
  } catch (error) {
    removeNode(thinkingId);
    showToast(error.message || "聊天请求失败", "error");
    renderMessage("assistant", "刚才请求没有成功，可以稍后再试，或检查后端服务状态。", { answer_status: "error" });
    setStatus("聊天请求失败");
  }
}

function normalizeAnswer(result) {
  if (result.answer_status === "insufficient_context") {
    return result.answer || "知识库中暂时没有足够依据回答这个问题。你可以尝试上传更多文档，或换一种问法。";
  }
  return result.answer || result.final_answer || "我没有拿到可展示的回答。";
}

function renderStatusLine(result) {
  const status = result.answer_status || "unknown";
  const confidence = formatPercent(result.retrieval_confidence);
  return `${status} · 置信度 ${confidence}`;
}

function renderMessage(role, content, meta = null) {
  const chat = $("chatWindow");
  if (!chat) return null;
  const empty = chat.querySelector(".empty-state");
  if (empty) empty.remove();

  const row = document.createElement("div");
  row.className = `message-row ${role}`;
  const insufficient = meta?.answer_status === "insufficient_context";
  const avatar = role === "assistant" ? `<div class="message-avatar">🤖</div>` : "";
  const userAvatar = role === "user" ? `<div class="message-avatar">你</div>` : "";
  const metaHtml = role === "assistant" && meta ? renderMessageMeta(meta) : "";
  row.innerHTML = `${avatar}<div><div class="message-bubble ${insufficient ? "insufficient" : ""}">${escapeHtml(content)}</div>${metaHtml}</div>${userAvatar}`;
  chat.appendChild(row);
  chat.scrollTop = chat.scrollHeight;
  return row;
}

function renderMessageMeta(meta) {
  return `<div class="message-meta">
    ${renderStatusBadge(meta.answer_status)}
    <span class="status-badge">置信度 ${formatPercent(meta.retrieval_confidence)}</span>
    <span class="status-badge">延迟 ${meta.latency_ms || 0}ms</span>
  </div>`;
}

function renderThinking() {
  const id = `thinking-${Date.now()}`;
  const chat = $("chatWindow");
  if (!chat) return id;
  const row = document.createElement("div");
  row.id = id;
  row.className = "message-row assistant thinking";
  row.innerHTML = `<div class="message-avatar">🤖</div><div class="message-bubble">RAG助手思考中...</div>`;
  chat.appendChild(row);
  chat.scrollTop = chat.scrollHeight;
  return id;
}

function removeNode(id) {
  const node = $(id);
  if (node) node.remove();
}


async function streamAssistantMessage(content, meta = {}) {
  const node = renderMessage("assistant", "", meta);
  const bubble = node?.querySelector(".message-bubble");
  const chat = $("chatWindow");
  if (!bubble || !chat) return renderMessage("assistant", content, meta);
  bubble.classList.add("streaming");
  const text = String(content || "");
  const step = text.length > 900 ? 8 : text.length > 420 ? 5 : 3;
  for (let index = 0; index < text.length; index += step) {
    bubble.textContent = text.slice(0, index + step);
    chat.scrollTop = chat.scrollHeight;
    await sleep(14);
  }
  bubble.textContent = text;
  bubble.classList.remove("streaming");
  chat.scrollTop = chat.scrollHeight;
}

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}
function renderStatusBadge(status = "idle") {
  const labelMap = {
    answered: "已回答",
    insufficient_context: "依据不足",
    llm_error: "模型异常",
    error: "请求失败",
    idle: "待开始",
  };
  return `<span class="status-badge">${labelMap[status] || status}</span>`;
}

function updateAnswerMeta(result = {}) {
  if ($("answerStatus")) $("answerStatus").textContent = result.answer_status || "idle";
  if ($("confidenceBadge")) $("confidenceBadge").textContent = formatPercent(result.retrieval_confidence || 0);
}

function renderSources(sources = []) {
  const list = $("sourceList");
  if (!list) return;
  list.innerHTML = "";
  if (!sources.length) {
    list.className = "source-list empty-list";
    list.textContent = "还没有引用来源。";
    return;
  }
  list.className = "source-list";
  sources.slice(0, 5).forEach((source, index) => {
    const score = Number(source.score || 0);
    const card = document.createElement("article");
    card.className = "source-card";
    card.innerHTML = `
      <strong>${index + 1}. ${escapeHtml(source.file_name || source.source || "知识库片段")}</strong>
      <div class="source-meta">${source.source_type === "graph" ? "Graph · " : ""}${source.page ? `page ${source.page} · ` : ""}score ${round(score)} · ${escapeHtml(source.file_type || "doc")}</div>
      <p>${escapeHtml(cleanEvidenceText(source.text || source.content || ""))}</p>
      <div class="confidence-bar"><span style="width:${Math.max(5, Math.min(100, score * 100))}%"></span></div>`;
    list.appendChild(card);
  });
}

function renderToolCalls(toolCalls = [], reflection = {}) {
  const log = $("toolLog");
  if (!log) return;
  log.innerHTML = "";
  if (!toolCalls.length && !Object.keys(reflection || {}).length) {
    log.className = "tool-log empty-list";
    log.textContent = "Agent 模式下会显示工具调用轨迹。";
    return;
  }
  log.className = "tool-log";
  toolCalls.forEach((call, index) => {
    const detail = document.createElement("details");
    detail.className = "tool-call";
    detail.open = index === 0;
    detail.innerHTML = `<summary>${escapeHtml(call.tool || call.name || `Tool ${index + 1}`)}</summary><pre>${escapeHtml(JSON.stringify(call, null, 2))}</pre>`;
    log.appendChild(detail);
  });
  if (Object.keys(reflection || {}).length) {
    const detail = document.createElement("details");
    detail.className = "tool-call";
    detail.innerHTML = `<summary>Reflection</summary><pre>${escapeHtml(JSON.stringify(reflection, null, 2))}</pre>`;
    log.appendChild(detail);
  }
}

function cleanEvidenceText(value = "") {
  let text = String(value);
  const answerMatch = text.match(/(?:答案|answer)\s*[:：]\s*([^]+?)(?:\n(?:负责人|owner)\s*[:：]|$)/i);
  if (answerMatch) text = answerMatch[1];
  text = text.replace(/(?:问题|question)\s*[:：].*?(?=(答案|answer)\s*[:：]|$)/gi, "");
  text = text.replace(/(?:负责人|owner)\s*[:：].*/gi, "");
  text = text.replace(/^#+\s*/gm, "").replace(/`([^`]+)`/g, "$1");
  text = text.replace(/\s+/g, " ").trim();
  return text.length > 230 ? `${text.slice(0, 227).trim()}...` : text;
}

async function uploadFile() {
  const input = $("fileInput");
  const files = input?.files || [];
  if (!files.length) {
    input?.click();
    return;
  }
  const form = new FormData();
  Array.from(files).forEach((file) => form.append("files", file));
  form.append("build_after_upload", "false");
  const result = await apiRequest("/upload", { method: "POST", headers: authHeaders(false), body: form });
  state.uploadedFiles = (result.saved || []).concat(state.uploadedFiles).slice(0, 12);
  renderUploadedFiles();
  showToast(`上传成功：${result.saved?.length || 0} 个文件`, "success");
  setStatus("上传成功", "可以立即构建知识库索引");
  if (input) input.value = "";
}

async function buildIndex() {
  const button = $("buildBtn");
  setButtonLoading(button, "正在构建...");
  try {
    const result = await apiRequest("/ingest", { method: "POST", headers: authHeaders(), body: JSON.stringify({ clear: true }) });
    if ($("chunkCount")) $("chunkCount").textContent = String(result.chunks || 0);
    if ($("kbStatus")) $("kbStatus").innerHTML = `<strong>索引构建完成</strong><p>${result.documents || 0} 个文档 · ${result.chunks || 0} 个知识块</p>`;
    showToast("知识库索引构建完成", "success");
    setStatus("知识库已更新", `${result.documents || 0} docs · ${result.chunks || 0} chunks`);
    await refreshHealth({ silent: true });
  } finally {
    clearButtonLoading(button);
  }
}

function renderUploadedFiles() {
  const list = $("uploadedList");
  if (!list) return;
  list.innerHTML = "";
  if (!state.uploadedFiles.length) {
    list.className = "uploaded-list empty-list";
    list.textContent = "还没有本次上传记录。";
    return;
  }
  list.className = "uploaded-list";
  state.uploadedFiles.forEach((file) => {
    const item = document.createElement("div");
    item.className = "uploaded-item";
    item.textContent = file.split(/[\\/]/).pop();
    list.appendChild(item);
  });
}

function setupDropzone() {
  const dropzone = $("uploadDropzone");
  const input = $("fileInput");
  if (!dropzone || !input) return;

  dropzone.addEventListener("click", () => input.click());
  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") input.click();
  });
  input.addEventListener("change", renderSelectedFiles);

  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    if (event.dataTransfer?.files?.length) {
      input.files = event.dataTransfer.files;
      renderSelectedFiles();
    }
  });
}

function renderSelectedFiles() {
  const files = $("fileInput")?.files || [];
  const list = $("uploadedList");
  if (!list) return;
  if (!files.length) return renderUploadedFiles();
  list.className = "uploaded-list";
  list.innerHTML = "";
  Array.from(files).forEach((file) => {
    const item = document.createElement("div");
    item.className = "uploaded-item";
    item.textContent = `${file.name} · ${formatBytes(file.size)}`;
    list.appendChild(item);
  });
}

async function loadConversations() {
  if (!state.token) return renderListMessage("conversationList", "登录后同步历史记录。");
  const conversations = await apiRequest("/conversations", { headers: authHeaders(false) });
  const list = $("conversationList");
  if (!list) return;
  list.innerHTML = "";
  if (!conversations.length) return renderListMessage("conversationList", "还没有历史会话。");
  list.className = "conversation-list";
  conversations.forEach((conversation) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = `conversation-card ${conversation.id === state.conversationId ? "active" : ""}`;
    card.innerHTML = `<strong>${escapeHtml(conversation.title || "未命名会话")}</strong><p>${formatDate(conversation.updated_at || conversation.created_at)}</p>`;
    card.addEventListener("click", () => loadMessages(conversation.id));
    list.appendChild(card);
  });
}

async function loadMessages(conversationId) {
  const messages = await apiRequest(`/conversations/${conversationId}/messages`, { headers: authHeaders(false) });
  state.conversationId = conversationId;
  const chat = $("chatWindow");
  if (chat) chat.innerHTML = "";
  if (!messages.length) renderEmptyState();
  messages.forEach((message) => renderMessage(message.role, message.content, message.metadata || { answer_status: message.answer_status }));
  const lastAssistant = [...messages].reverse().find((msg) => msg.role === "assistant" && msg.metadata);
  if (lastAssistant) {
    renderSources(lastAssistant.metadata.sources || []);
    renderToolCalls(lastAssistant.metadata.tool_calls || [], lastAssistant.metadata.reflection || {});
    updateAnswerMeta(lastAssistant.metadata);
  }
  await loadConversations();
  openDrawer("chat");
  setStatus("历史会话已加载");
}

async function loadMemories() {
  if (!state.token) return renderListMessage("memoryList", "登录后可管理长期记忆。");
  const memories = await apiRequest("/memories", { headers: authHeaders(false) });
  const list = $("memoryList");
  if (!list) return;
  list.innerHTML = "";
  if (!memories.length) return renderListMessage("memoryList", "还没有长期记忆。");
  list.className = "memory-list";
  memories.forEach((memory) => {
    const card = document.createElement("article");
    card.className = "memory-card";
    card.innerHTML = `<strong>${escapeHtml(sourceLabel(memory.source))}</strong><p>${escapeHtml(memory.content || "")}</p><div class="memory-actions"><span class="meta-line">${formatDate(memory.created_at)}</span><button class="delete-btn" type="button">删除</button></div>`;
    card.querySelector("button")?.addEventListener("click", () => deleteMemory(memory.id));
    list.appendChild(card);
  });
}

async function addMemory() {
  if (!state.token) return openAuthModal();
  const content = $("memoryInput")?.value.trim() || "";
  if (!content) throw new Error("请先输入长期记忆内容");
  await apiRequest("/memories", { method: "POST", headers: authHeaders(), body: JSON.stringify({ content }) });
  $("memoryInput").value = "";
  showToast("长期记忆已保存", "success");
  await loadMemories();
}

async function deleteMemory(memoryId) {
  if (!memoryId) return;
  await apiRequest(`/memories/${memoryId}`, { method: "DELETE", headers: authHeaders(false) });
  showToast("记忆已删除", "success");
  await loadMemories();
}

async function runEvaluation(strategy = "hybrid_rerank") {
  const result = await apiRequest("/evaluate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ strategy }) });
  renderEvalMetrics(result);
  renderEvalRows({ results: [result], best_strategy: result.strategy });
  showToast("单策略评估完成", "success");
  setStatus("检索评估完成", `${result.strategy} · Hit@5 ${result.hit_at_5}`);
}

async function compareStrategies() {
  const result = await apiRequest("/evaluate/compare", { method: "POST", headers: authHeaders(), body: JSON.stringify({}) });
  const best = result.results?.find((item) => item.strategy === result.best_strategy) || result.results?.[0] || {};
  renderEvalMetrics(best);
  renderEvalRows(result);
  showToast(`最佳策略：${result.best_strategy || "未知"}`, "success");
  setStatus("策略对比完成", `Best · ${result.best_strategy || "unknown"}`);
}

async function loadReport() {
  const result = await apiRequest("/evaluate/report", { method: "POST", headers: authHeaders(), body: JSON.stringify({}) });
  const box = $("reportBox");
  if (box) box.classList.remove("hidden");
  if ($("reportContent")) $("reportContent").textContent = result.markdown || "暂无报告内容";
  showToast("评估报告已生成", "success");
}

function renderEvalMetrics(item = {}) {
  const metrics = $("evalMetrics");
  if (!metrics) return;
  const cards = [
    ["Hit@5", item.hit_at_5],
    ["MRR", item.mrr],
    ["Keyword Recall", item.keyword_recall],
    ["Avg Latency", `${item.avg_latency_ms || 0}ms`],
  ];
  metrics.innerHTML = cards.map(([label, value]) => `<div class="metric-card"><span>${label}</span><strong>${value ?? 0}</strong></div>`).join("");
}

function renderEvalRows(result = {}) {
  const table = $("evalResult");
  if (!table) return;
  const rows = result.results || [];
  if (!rows.length) return renderListMessage("evalResult", "还没有评估结果。");
  table.className = "eval-table";
  table.innerHTML = `<div class="eval-row"><strong>策略</strong><strong>Hit@5</strong><strong>MRR</strong><strong>Recall</strong><strong>Latency</strong></div>`;
  rows.forEach((item) => {
    const row = document.createElement("div");
    row.className = `eval-row ${item.strategy === result.best_strategy ? "best" : ""}`;
    row.innerHTML = `<strong>${item.strategy}</strong><span>${item.hit_at_5}</span><span>${item.mrr}</span><span>${item.keyword_recall}</span><span>${item.avg_latency_ms}ms</span>`;
    table.appendChild(row);
  });
}

async function refreshHealth(options = {}) {
  const health = await apiRequest("/health");
  state.health = health;
  if ($("chunkCount")) $("chunkCount").textContent = String(health.chunks || 0);
  if ($("vectorBackend")) $("vectorBackend").textContent = health.vector_backend || "local";
  if ($("llmStatus")) $("llmStatus").textContent = health.remote_llm_disabled ? "offline mock" : "remote LLM";
  if ($("kbStatus")) $("kbStatus").innerHTML = `<strong>索引状态</strong><p>${health.chunks || 0} 个知识块 · ${health.vector_backend || "local"} 向量后端</p>`;
  if (!options.silent) showToast("服务健康状态已刷新", "success");
  setStatus("RAG助手在线中...", `${health.chunks || 0} chunks · ${health.vector_backend || "local"}`);
}

async function refreshGraphHealth() {
  const result = await apiRequest("/graph/health", { headers: authHeaders(false) });
  const label = result.enabled ? (result.connected ? "GraphRAG enabled · Neo4j connected" : "GraphRAG enabled · Neo4j disconnected") : "GraphRAG disabled";
  if ($("apiBaseStatus")) $("apiBaseStatus").textContent = label;
}

async function testLLM() {
  const result = await apiRequest("/llm/test", { headers: authHeaders(false) });
  const status = result.ok ? "remote LLM 可用" : (result.disabled ? "offline mock" : "LLM 不可用");
  if ($("llmStatus")) $("llmStatus").textContent = status;
  showToast(status, result.ok || result.disabled ? "success" : "warning");
}

function renderListMessage(id, text) {
  const node = $(id);
  if (!node) return;
  node.className = node.className.split(" ")[0] + " empty-list";
  node.innerHTML = "";
  node.textContent = text;
}

function showToast(message, type = "success") {
  const root = $("toastRoot");
  if (!root) return;
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  root.appendChild(toast);
  window.setTimeout(() => toast.remove(), 3600);
}

function setButtonLoading(button, text) {
  if (!button) return;
  button.dataset.originalText = button.textContent;
  button.textContent = text;
  button.disabled = true;
}

function clearButtonLoading(button) {
  if (!button) return;
  button.textContent = button.dataset.originalText || button.textContent;
  button.disabled = false;
}

function autoGrowTextarea(event) {
  const textarea = event?.target;
  if (!textarea) return;
  textarea.style.height = "auto";
  textarea.style.height = `${Math.min(textarea.scrollHeight, 150)}px`;
}

function sourceLabel(source = "") {
  const map = {
    manual: "user_manual",
    user_manual: "user_manual",
    rule_based_summary: "rule_based_summary",
    conversation_summary: "conversation_summary",
  };
  return map[source] || source || "memory";
}

function formatPercent(value = 0) {
  const number = Number(value || 0);
  if (number <= 1) return `${Math.round(number * 100)}%`;
  return `${Math.round(number)}%`;
}

function round(value = 0) {
  return Number(value || 0).toFixed(3).replace(/\.0+$/, "");
}

function formatDate(value) {
  if (!value) return "时间未知";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

function formatBytes(bytes = 0) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function escapeHtml(value = "") {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  })[char]);
}

window.addEventListener("DOMContentLoaded", initApp);
