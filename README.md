# Enterprise RAG Agent Knowledge Assistant

面向企业知识库场景的 RAG + Agent 问答系统。项目支持企业制度、技术文档、运维手册、项目资料等文档入库，并通过 Semantic、BM25、Hybrid、Hybrid + Rerank 多策略检索提供“有依据回答”。默认使用本地 hashing embedding 和离线 mock LLM，确保没有 API Key 也能完整演示。

## 项目架构

```mermaid
flowchart LR
  U["User / Web UI"] --> API["FastAPI API Layer"]
  API --> Auth["Auth & Session Isolation"]
  API --> Ingest["Upload / Ingest"]
  Ingest --> Loader["Document Loader"]
  Loader --> Splitter["Text Splitter"]
  Splitter --> Emb["Embedding Provider"]
  Splitter --> BM25["BM25 Index"]
  Emb --> VS["Local Vector Store"]
  API --> Chat["RAG Pipeline"]
  Chat --> STM["Short-term Memory"]
  Chat --> LTM["Long-term Memory"]
  Chat --> Retriever["Retriever"]
  Retriever --> VS
  Retriever --> BM25
  Retriever --> Rerank["Local Reranker"]
  Rerank --> Guard["Low-confidence Guardrail"]
  Guard --> Prompt["Prompt Builder"]
  Prompt --> LLM["OpenAI-compatible LLM"]
  API --> Agent["Agent Executor"]
  Agent --> Tools["kb_search / calculator / web_search"]
  Agent --> Logs["Agent Logs"]
  API --> Eval["Retrieval Evaluation"]
```

## 核心功能

- 文档上传、解析、切分、元数据保留，支持 `txt/md/csv/json/pdf/docx`
- 本地 hashing embedding 默认可运行，sentence-transformers/OpenAI-compatible embedding 可选
- LocalVectorStore 本地向量库，支持保存、加载、清空和 cosine similarity 搜索
- BM25、Semantic、Hybrid、Hybrid + Rerank 四种检索策略
- sources 引用来源展示，包含文件名、页码、score 和引用片段
- 低置信拒答：检索分数低于阈值时明确返回“知识库中没有足够依据”
- OpenAI-compatible Chat API：可接阿里云百炼 Qwen、OpenAI、DeepSeek、智谱等
- 用户注册、登录、登出、Bearer token、密码 hash
- 登录用户的 conversations、messages、memories、agent_logs 按 `user_id` 隔离
- 当前会话短期记忆和跨会话长期记忆
- Agent 模式：任务规划、知识库检索工具、受限计算工具、网页搜索占位工具、Reflection、工具日志
- 检索评估：Hit@5、MRR、Keyword Recall、Avg Latency
- 原生 HTML/CSS/JS 前端和 Docker 部署
- pytest 自动化测试

## 技术栈

- Backend: Python 3.10+, FastAPI, Uvicorn, SQLite, Pydantic, python-dotenv
- RAG: Local hashing embedding, numpy vector store, BM25, hybrid retrieval, local rerank
- Document parsing: txt, md, csv, json, PyPDF2, python-docx
- Frontend: Vanilla HTML / CSS / JavaScript
- Test: pytest, FastAPI TestClient
- Deploy: Dockerfile, docker-compose

## 环境安装

```bash
python --version
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

要求 Python 3.10+。如果 Windows 默认 `python` 指向旧版，请显式选择 Python 3.10/3.11/3.12。

## .env 配置

```bash
cp .env.example .env
```

默认配置可离线运行：

```env
DISABLE_REMOTE_LLM=true
EMBEDDING_PROVIDER=local
VECTOR_BACKEND=local
SEARCH_STRATEGY=hybrid_rerank
MIN_RETRIEVAL_SCORE=0.18
DATABASE_URL=sqlite:///./data/app.db
```

接入远程 LLM 时：

```env
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen-plus
DISABLE_REMOTE_LLM=false
```

远程 LLM 调用失败时，系统返回 `llm_error`，不会伪装成本地抽取式回答，也不会写入长期记忆。

## 构建索引

项目已内置 demo 文档和 50 条评估问题：

```bash
python scripts/seed_demo_docs.py
python scripts/build_index.py
```

索引产物位于：

- `data/processed/chunks.json`
- `data/vector_store/vectors.npy`
- `data/vector_store/chunks.json`
- `data/vector_store/bm25_chunks.json`

## 启动服务

```bash
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问：

- 前端：[http://127.0.0.1:8000](http://127.0.0.1:8000)
- API 文档：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 健康检查：[http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

## Docker 部署

```bash
cp .env.example .env
docker compose up --build
```

服务启动后访问 `http://127.0.0.1:8000`。`data/` 和 `logs/` 会挂载到本地目录，便于保留索引和运行状态。

## API 接口

| Method | Path | 说明 |
|---|---|---|
| GET | `/` | Web 前端 |
| GET | `/health` | 服务和索引状态 |
| GET | `/llm/test` | LLM 可用性测试 |
| POST | `/auth/register` | 注册 |
| POST | `/auth/login` | 登录并返回 token |
| POST | `/auth/logout` | 登出并撤销 token |
| GET | `/auth/me` | 当前用户 |
| POST | `/upload` | 上传文档 |
| POST | `/ingest` | 构建知识库索引 |
| POST | `/chat` | RAG/Agent 问答 |
| GET | `/conversations` | 当前用户会话 |
| POST | `/conversations` | 创建会话 |
| GET | `/conversations/{id}/messages` | 会话消息 |
| GET | `/memories` | 当前用户长期记忆 |
| POST | `/memories` | 新增长期记忆 |
| DELETE | `/memories/{memory_id}` | 删除长期记忆 |
| POST | `/evaluate` | 单策略评估 |
| POST | `/evaluate/compare` | 多策略对比 |
| POST | `/evaluate/report` | Markdown 评估报告 |

`/chat` 请求示例：

```json
{
  "message": "How often are core databases backed up?",
  "conversation_id": null,
  "mode": "rag",
  "search_strategy": "hybrid_rerank"
}
```

响应包含：

```json
{
  "answer": "...",
  "sources": [
    {
      "file_name": "it_operations.md",
      "page": null,
      "score": 0.82,
      "text": "Core databases are backed up every six hours..."
    }
  ],
  "answer_status": "answered_offline",
  "retrieval_confidence": 0.82,
  "latency_ms": 12
}
```

## RAG 流程

1. Document Loader 解析文档并生成统一 `Document`
2. Text Splitter 按段落、句子和 overlap 切成可检索 chunk
3. Embedding Provider 生成向量
4. LocalVectorStore 保存向量和 chunk metadata
5. BM25Store 建立关键词倒排索引
6. Retriever 根据策略执行 semantic / bm25 / hybrid / hybrid_rerank
7. Guardrail 判断 top1 score 是否低于 `MIN_RETRIEVAL_SCORE`
8. Prompt Builder 合并上下文、短期记忆、长期记忆和问题
9. OpenAI-compatible LLM 生成回答
10. API 返回 answer、sources、answer_status、retrieval_confidence、latency

## Agent 流程

1. Planner 根据用户问题生成工具计划
2. Executor 执行工具：
   - `kb_search`: 知识库检索
   - `calculator`: 只允许基础数学表达式
   - `web_search`: 占位工具，默认提示未配置真实搜索 API
3. Logs 将工具输入、输出、状态和耗时写入 `agent_logs`
4. Reflection 根据工具结果判断证据是否充分
5. 对知识库类问题复用 RAG Pipeline 生成最终回答

## 检索策略

- `semantic`: 使用 embedding 向量做 cosine similarity
- `bm25`: 使用关键词匹配和词频逆文档频率，更适合精确术语
- `hybrid`: 对 semantic 和 BM25 分数归一化后按权重融合
- `hybrid_rerank`: 先 hybrid 召回，再用 LocalReranker 根据 query/chunk overlap 调整排序

默认权重：

```env
BM25_WEIGHT=0.4
VECTOR_WEIGHT=0.6
```

## 低置信拒答

如果没有检索结果，或 top1 retrieval score 低于：

```env
MIN_RETRIEVAL_SCORE=0.18
```

系统返回：

```json
{
  "answer_status": "insufficient_context",
  "answer": "知识库中没有足够依据回答该问题。请补充相关文档后再尝试。"
}
```

这个机制用于降低企业知识库问答中的幻觉风险。

## 评估指标

- Hit@5: 前 5 个检索结果是否命中期望文档
- MRR: 期望文档排名越靠前分数越高
- Keyword Recall: 检索片段覆盖期望关键词的比例
- Avg Latency: 平均检索延迟

运行：

```bash
python scripts/compare_strategies.py
```

示例输出会对比：

- semantic
- bm25
- hybrid
- hybrid_rerank

## 测试

```bash
pytest -q
```

测试覆盖：

- 文本切分 chunk_size 和 metadata
- 安全计算工具与恶意表达式拒绝
- 注册、登录、token、未登录保护
- RAG 低置信拒答
- semantic / bm25 / hybrid 检索
- 长期记忆用户隔离

## 常见问题

### 没有 API Key 能跑吗？

可以。默认 `DISABLE_REMOTE_LLM=true`，系统使用离线 mock answer 展示检索依据和引用来源。

### 为什么回答状态是 `answered_offline`？

表示远程 LLM 被禁用，系统没有调用外部模型，只用检索到的上下文生成可解释的离线演示回答。

### 为什么问题被拒答？

检索 top1 分数低于 `MIN_RETRIEVAL_SCORE`，说明知识库证据不足。可以上传更多文档、降低阈值或检查切分/检索策略。

### Chroma、CrossEncoder、sentence-transformers 怎么接？

当前默认实现保持轻量离线可运行；代码中已预留 sentence-transformers embedding 和 CrossEncoder reranker 的回退逻辑。生产环境可以增加 Chroma backend、GPU reranker 和 embedding cache。

## 简历项目描述

项目名称：企业级 RAG + Agent 知识库问答系统

项目描述：

基于 FastAPI + SQLite + Hybrid Retrieval + Rerank + OpenAI-compatible LLM 构建企业知识库问答系统，实现文档解析、文本切分、向量化、BM25 与语义混合检索、低置信拒答、引用来源展示、多轮对话记忆、用户隔离、Agent 工具调用和检索质量评估等功能。系统支持 txt/md/pdf/docx/csv/json 文档入库，提供 Hit@5、MRR、Keyword Recall 等指标评估不同检索策略，并支持 Docker 一键部署。

技术亮点：

- 实现完整 RAG 链路：Document Loader → Splitter → Embedding → Vector Store → Hybrid Retrieval → Rerank → Guardrail → Prompt → LLM
- 设计 BM25 + Vector 的混合检索策略，并通过 rerank 提升上下文相关性
- 引入低置信拒答机制，降低知识库问答中的幻觉风险
- 实现用户级短期记忆和长期记忆，支持多用户数据隔离
- 实现 Agent 工具调用框架，支持知识库检索、计算工具、工具日志和 Reflection
- 构建检索评估模块，对比 semantic、BM25、hybrid、hybrid_rerank 的 Hit@5、MRR 和 Keyword Recall
- 使用 FastAPI 提供完整 API 和 Web 前端，并通过 Docker 完成部署

## 面试讲解点

1. RAG 为什么需要切分？
   文档通常超过模型上下文窗口，且整篇检索噪声大。切分可以把知识变成粒度稳定的 chunk，提高召回精度，并保留 source/page metadata 用于引用。

2. BM25 和向量检索有什么区别？
   BM25 基于关键词、词频和逆文档频率，适合精确术语和编号；向量检索基于语义相似度，适合同义表达和自然语言问题。

3. 为什么做 hybrid retrieval？
   企业文档既有精确术语，也有语义化问法。Hybrid 将 BM25 的精确命中和向量检索的语义召回融合，通常比单策略更稳。

4. rerank 的作用是什么？
   初召回追求广度，rerank 对候选结果重新排序，让更贴近 query 的 chunk 排在前面，减少无关上下文进入 prompt。

5. 为什么设置低置信拒答？
   当检索证据不足时，LLM 容易补全或编造。通过 top1 score 阈值直接拒答，可以降低幻觉风险。

6. 如何减少幻觉？
   使用高质量切分、Hybrid 检索、rerank、低置信拒答、只基于上下文回答的 prompt、sources 引用和 LLM 错误不回退策略。

7. sources 引用怎么做？
   每个 chunk 保留 file_name、source、page、chunk_index。检索返回时把这些 metadata 和片段一起输出给前端。

8. 短期记忆和长期记忆有什么区别？
   短期记忆只取当前 conversation 最近 N 轮消息；长期记忆跨会话保存摘要或用户手工记忆，并按 user_id 隔离召回。

9. 多用户隔离怎么实现？
   users、tokens、conversations、messages、memories、agent_logs 都带 user_id；API 查询和删除时强制按当前 token 的 user_id 过滤。

10. Agent 和普通 RAG 的区别是什么？
    普通 RAG 是固定检索问答链路；Agent 会先规划是否调用工具，例如 kb_search、calculator、web_search，再基于工具结果反思和生成回答。

11. 如何评估 RAG 检索质量？
    使用带 expected_doc 和 expected_keywords 的评估集，分别跑不同检索策略，统计 Hit@5、MRR、Keyword Recall 和延迟。

12. Hit@5、MRR、Keyword Recall 是什么？
    Hit@5 看前 5 个结果是否命中文档；MRR 衡量第一个正确结果排名；Keyword Recall 衡量检索片段覆盖答案关键词的比例。

13. 上线还能怎么优化？
    接入企业 SSO、权限型知识库、Chroma/Milvus、embedding cache、CrossEncoder rerank、异步任务队列、文档增量索引、审计日志、真实网页搜索和可观测性。
