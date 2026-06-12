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
  Emb --> VS["Vector Store: Local / Milvus"]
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

GraphRAG 增强分支：

```mermaid
flowchart LR
  Splitter --> GraphExtract["LLM / Rule-based Triple Extractor"]
  GraphExtract --> Neo4j["Neo4j Knowledge Graph"]
  Neo4j --> GraphSearch["GraphRAG Search"]
  GraphSearch --> Retriever
  Neo4j --> Community["Leiden / Fallback Community Detection"]
  Community --> Summary["Community Summary"]
  Summary --> GraphSearch
```

## 核心功能

- 文档上传、解析、切分、元数据保留，支持 `txt/md/csv/json/pdf/docx`
- 本地 hashing embedding 默认可运行，sentence-transformers/OpenAI-compatible embedding 可选
- Vector Store 支持 `local` 和 `milvus`：本地模式适合离线演示，Milvus 模式适合企业级向量检索存储
- BM25、Semantic、Hybrid、Hybrid + Rerank、GraphRAG、Hybrid Graph 等多种检索策略
- GraphRAG 检索增强：支持实体关系三元组抽取、Neo4j 知识图谱、Local Search、Global Search、社区发现与社区摘要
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
- RAG: Local hashing embedding, LocalVectorStore / Milvus, BM25, hybrid retrieval, local rerank
- GraphRAG: Neo4j, Cypher, NetworkX, optional Leiden/Louvain community detection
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
VECTOR_BACKEND=milvus
MILVUS_HOST=127.0.0.1
MILVUS_PORT=19530
MILVUS_COLLECTION=enterprise_rag_chunks
SEARCH_STRATEGY=hybrid_rerank
MIN_RETRIEVAL_SCORE=0.18
DATABASE_URL=sqlite:///./data/app.db
```

如果你只是想完全离线、不启动 Milvus，可以临时改回：

```env
VECTOR_BACKEND=local
```

使用阿里云百炼 `text-embedding-v3` 时，建议配置为：

```env
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-v3
EMBEDDING_DIM=1024
EMBEDDING_BATCH_SIZE=10
EMBEDDING_SEND_DIMENSIONS=true
```

百炼的字符串列表请求单批最多发送 10 条文本，因此项目会自动分批请求。修改
`EMBEDDING_MODEL` 或 `EMBEDDING_DIM` 后，需要重新运行
`python scripts/build_index.py`，使 Milvus collection 的向量维度与模型输出一致。

接入远程 LLM 时：

```env
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen-plus
DISABLE_REMOTE_LLM=false
```

远程 LLM 调用失败时，系统返回 `llm_error`，不会伪装成本地抽取式回答，也不会写入长期记忆。

GraphRAG 默认关闭，不影响原有离线 RAG。需要图检索时再开启：

```env
# GraphRAG
ENABLE_GRAPHRAG=false

# Neo4j
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password
NEO4J_DATABASE=neo4j

# Graph extraction
GRAPH_EXTRACTOR_PROVIDER=llm
GRAPH_MAX_TRIPLES_PER_CHUNK=8
GRAPH_ENTITY_MIN_LEN=2
GRAPH_RELATION_CONFIDENCE_THRESHOLD=0.5

# Graph community
ENABLE_GRAPH_COMMUNITY=true
GRAPH_COMMUNITY_ALGO=leiden
GRAPH_COMMUNITY_FALLBACK=connected_components
GRAPH_SUMMARY_MAX_CHUNKS=20

# Graph search
GRAPH_LOCAL_DEPTH=2
GRAPH_LOCAL_TOP_K=10
GRAPH_GLOBAL_TOP_K=5
GRAPH_RRF_WEIGHT_VECTOR=0.45
GRAPH_RRF_WEIGHT_BM25=0.30
GRAPH_RRF_WEIGHT_GRAPH=0.25
```

说明：

- `ENABLE_GRAPHRAG=false` 时不会连接 Neo4j，原有 RAG、Agent、评估都可以正常运行。
- Neo4j 不可用时，`hybrid_graph` 会自动回退到普通 hybrid / hybrid_rerank，并记录 fallback 原因。
- 三元组抽取优先使用远程 LLM；LLM 不可用或 JSON 解析失败时，会自动使用规则抽取器，保证离线演示可运行。
- 社区发现优先尝试 Leiden；如果 `leidenalg/igraph` 不存在，会回退到 Louvain 或 NetworkX connected components。

## 构建索引

项目已内置 demo 文档和 50 条评估问题：

```bash
python scripts/seed_demo_docs.py
python scripts/build_index.py
```

构建 GraphRAG 知识图谱前，需要先生成 `data/processed/chunks.json`，然后启动 Neo4j 并开启 `ENABLE_GRAPHRAG=true`：

```bash
docker compose up -d neo4j
python scripts/build_graph.py
```

`scripts/build_graph.py` 会抽取实体关系三元组，写入 Neo4j，执行社区发现和社区摘要，并输出 chunks、entities、relations、communities、failed_chunks 和 latency 统计。

索引产物位于：

- `data/processed/chunks.json`
- Milvus collection: `enterprise_rag_chunks`（当 `VECTOR_BACKEND=milvus`）
- `data/vector_store/vectors.npy`（当 `VECTOR_BACKEND=local`）
- `data/vector_store/chunks.json`（当 `VECTOR_BACKEND=local`）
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
docker compose up -d etcd minio milvus
docker compose run --rm rag-agent python scripts/build_index.py
docker compose up --build rag-agent
```

如需启用 GraphRAG，再启动 Neo4j：

```bash
docker compose up -d neo4j
```

服务启动后访问 `http://127.0.0.1:8000`。`data/` 和 `logs/` 会挂载到本地目录，便于保留索引和运行状态。

Milvus 相关容器：

- `milvus`: 向量数据库服务，默认端口 `19530`
- `etcd`: Milvus 元数据服务
- `minio`: Milvus 对象存储服务，控制台端口 `9001`
- `neo4j`: GraphRAG 知识图谱服务，浏览器端口 `7474`，Bolt 端口 `7687`

本地不用 Docker 时，请先单独启动 Milvus，然后在 `.env` 中保持：

```env
VECTOR_BACKEND=milvus
MILVUS_HOST=127.0.0.1
MILVUS_PORT=19530
```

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
| GET | `/graph/health` | GraphRAG / Neo4j 状态 |
| POST | `/graph/build` | 触发知识图谱构建，需要登录 |
| POST | `/graph/search` | Graph Local / Global Search |

`/chat` 请求示例：

```json
{
  "message": "How often are core databases backed up?",
  "conversation_id": null,
  "mode": "rag",
  "search_strategy": "hybrid_rerank"
}
```

GraphRAG 策略也可以直接用于 `/chat`：

```json
{
  "message": "数据库备份策略和哪些系统有关？",
  "conversation_id": null,
  "mode": "rag",
  "search_strategy": "hybrid_graph_rerank"
}
```

独立图检索接口：

```bash
curl -X POST "http://127.0.0.1:8000/graph/search" \
  -H "Content-Type: application/json" \
  -d "{\"query\":\"公司 AI 平台整体建设情况如何？\",\"search_type\":\"auto\",\"top_k\":5}"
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
4. Vector Store 保存向量和 chunk metadata；`VECTOR_BACKEND=milvus` 时写入 Milvus，`local` 时写入本地 numpy 文件
5. BM25Store 建立关键词倒排索引
6. Retriever 根据策略执行 semantic / bm25 / hybrid / hybrid_rerank
7. Guardrail 判断 top1 score 是否低于 `MIN_RETRIEVAL_SCORE`
8. Prompt Builder 合并上下文、短期记忆、长期记忆和问题
9. OpenAI-compatible LLM 生成回答
10. API 返回 answer、sources、answer_status、retrieval_confidence、latency

## GraphRAG 流程

1. 文档 chunk 生成后，Graph Extractor 从 chunk 中抽取实体和关系三元组
2. Graph Store 将 `Entity`、`Relation`、`Chunk`、`Community` 写入 Neo4j
3. Community Builder 对实体图做社区发现，并生成社区摘要
4. Local Search 用于具体实体关系问题，例如“数据库备份策略和哪些系统有关？”
5. Global Search 用于全局总结类问题，例如“这个知识库主要有哪些主题？”
6. Hybrid Graph Retrieval 将图检索结果与 BM25、向量检索结果用 RRF 融合

Neo4j schema：

- `(:Entity)`: `name`、`normalized_name`、`entity_type`、`source_count`、`created_at`、`updated_at`
- `(:Chunk)`: `chunk_id`、`text`、`file_name`、`source`、`page`、`chunk_index`、`user_id`、`created_at`
- `(:Community)`: `community_id`、`title`、`summary`、`size`、`level`、`created_at`
- `(:Entity)-[:RELATION]->(:Entity)`: `relation_type`、`confidence`、`source_chunk_id`、`file_name`、`page`、`evidence_text`
- `(:Chunk)-[:MENTIONS]->(:Entity)`
- `(:Entity)-[:IN_COMMUNITY]->(:Community)`
- `(:Chunk)-[:SUPPORTS]->(:Community)`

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
- `graph_local`: 只使用 Neo4j Local Search，适合实体关系、多跳路径类问题
- `graph_global`: 只使用 Community Summary Global Search，适合总体概览和主题总结
- `graphrag`: 按问题自动选择 graph local 或 graph global
- `hybrid_graph`: 融合 semantic、BM25 和 GraphRAG 结果
- `hybrid_graph_rerank`: 先融合 semantic、BM25 和 GraphRAG，再执行 rerank

默认权重：

```env
BM25_WEIGHT=0.4
VECTOR_WEIGHT=0.6
GRAPH_RRF_WEIGHT_VECTOR=0.45
GRAPH_RRF_WEIGHT_BM25=0.30
GRAPH_RRF_WEIGHT_GRAPH=0.25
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
- Graph Entity Hit: 可选增强指标，统计图检索是否命中期望实体
- Graph Relation Hit: 可选增强指标，统计图检索是否命中期望关系

运行：

```bash
python scripts/compare_strategies.py
```

示例输出会对比：

- semantic
- bm25
- hybrid
- hybrid_rerank
- graphrag
- hybrid_graph
- hybrid_graph_rerank

如果评估集暂时没有实体关系标注，GraphRAG 策略会继续基于 `sources` 计算 Hit@5、MRR、Keyword Recall 和 Avg Latency；实体/关系命中指标作为后续增强项。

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
- GraphRAG 结构、规则抽取、不可用 fallback、graph strategy 参数解析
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

项目名称：企业级 RAG + Agent + GraphRAG 知识库问答系统

项目描述：

基于 FastAPI + SQLite + Milvus + Neo4j + Hybrid Retrieval + GraphRAG + OpenAI-compatible LLM 构建企业知识库问答系统，实现多格式文档解析、文本切分、向量化入库、BM25 与语义混合检索、实体关系三元组抽取、Neo4j 知识图谱构建、Local / Global Graph Search、低置信拒答、引用来源展示、多轮对话记忆、用户隔离、Agent 工具调用和检索质量评估等功能，并支持 Docker 部署。

技术亮点：

- 实现完整 RAG 链路：Document Loader → Splitter → Embedding → Vector Store → Hybrid Retrieval → Rerank → Guardrail → Prompt → LLM
- 新增 GraphRAG 链路：Chunk → Triple Extraction → Neo4j Knowledge Graph → Community Detection → Local / Global Graph Search → Graph Context
- 设计 BM25 + Vector + Graph Retrieval 的混合检索策略，提升跨文档关联问题的召回能力
- 基于 Neo4j 存储实体、关系、文档 chunk 和社区摘要，支持实体关系查询与多跳知识推理
- 引入低置信拒答、sources 引用和工具日志，降低知识库问答中的幻觉风险
- 实现用户级短期记忆和长期记忆，支持多用户数据隔离
- 实现 Agent 工具调用框架，支持知识库检索、计算工具、工具日志和 Reflection
- 构建检索评估模块，对比 semantic、BM25、hybrid、hybrid_rerank、graphrag、hybrid_graph 等策略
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

13. 为什么普通 RAG 不擅长跨文档关系推理？
    普通 RAG 主要按 chunk 相似度召回，容易拿到局部片段，但不会显式保存“实体 A 依赖系统 B、系统 B 由部门 C 维护”这类结构化关系。GraphRAG 把关系写成图，可以沿实体关系做多跳检索。

14. GraphRAG 中三元组是什么？
    三元组是 `subject - relation - object`，例如“核心数据库 - 备份频率 - 每六小时”。项目会保留 `confidence`、`evidence_text`、`source_chunk_id`、`file_name` 和 `page`，方便回答时追溯证据。

15. Neo4j 在项目中负责什么？
    Neo4j 负责存储 `Entity`、`Chunk`、`Community` 节点，以及 `RELATION`、`MENTIONS`、`IN_COMMUNITY` 等关系，用于实体搜索、邻居扩展、社区摘要召回和 Graph context 构造。

16. Local Search 和 Global Search 的区别是什么？
    Local Search 面向具体实体关系问题，先找相关实体，再扩展邻居关系和证据 chunk；Global Search 面向总结类问题，召回社区摘要，用于回答“整体情况、主要主题、覆盖哪些方面”等问题。

17. 社区发现和社区摘要有什么作用？
    社区发现把关系紧密的实体聚成主题簇，社区摘要把大量实体关系压缩成高层上下文。这样全局总结类问题不需要遍历所有 chunk，也能获得结构化概览。

18. GraphRAG 如何与 Hybrid Retrieval 融合？
    `hybrid_graph` 会分别取 semantic、BM25 和 graph 结果，然后用 RRF 按 `GRAPH_RRF_WEIGHT_VECTOR`、`GRAPH_RRF_WEIGHT_BM25`、`GRAPH_RRF_WEIGHT_GRAPH` 融合；`hybrid_graph_rerank` 会在融合后继续复用现有 rerank。

19. 没有 Neo4j 或 LLM 不可用时如何 fallback？
    `ENABLE_GRAPHRAG=false` 时不连接 Neo4j；Neo4j 不可用时 graph 策略返回空结果，hybrid graph 自动回退到普通 hybrid。LLM 三元组抽取失败时，会使用规则抽取器，保证离线 demo 不被外部服务阻塞。

20. 上线还能怎么优化？
    接入企业 SSO、权限型知识库、Chroma/Milvus、embedding cache、CrossEncoder rerank、异步任务队列、文档增量索引、审计日志、真实网页搜索和可观测性。
