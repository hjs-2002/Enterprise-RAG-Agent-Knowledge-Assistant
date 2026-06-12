# GraphRAG 小白快速理解与运行指南

本文档用于快速理解本项目新增的 GraphRAG 能力：它是什么、和传统 RAG 有什么区别、Neo4j 在里面做什么、整个流程怎么跑起来，以及最后如何提交到 GitHub。

## 1. 先用一句话理解 GraphRAG

传统 RAG 更像是“从文档片段里找相似内容，再让大模型回答”。

GraphRAG 更进一步：它会先从文档片段里抽取“实体”和“关系”，把知识整理成一张图谱，再结合图谱关系和原始文档一起回答问题。

举个简单例子：

```text
文档原文：
核心数据库每 6 小时备份一次，备份任务由运维平台调度。

传统 RAG 看到的是一个文本片段：
“核心数据库每 6 小时备份一次，备份任务由运维平台调度。”

GraphRAG 额外抽出结构化关系：
核心数据库 --备份频率--> 每 6 小时
备份任务 --调度方--> 运维平台
```

这样系统不仅能回答“数据库多久备份一次”，还更容易回答“数据库备份策略和哪些系统有关”这种关系型问题。

## 2. 传统 RAG 的流程

本项目原来的 RAG 流程大致是：

```text
上传文档
  ↓
解析文档 txt / md / pdf / docx / csv / json
  ↓
文本切分成 chunks
  ↓
生成 embedding 向量
  ↓
写入向量库 LocalVectorStore / Milvus
  ↓
建立 BM25 关键词索引
  ↓
用户提问
  ↓
Semantic / BM25 / Hybrid / Rerank 检索相关 chunks
  ↓
把 chunks 放进 Prompt
  ↓
LLM 生成答案
  ↓
返回 answer + sources + confidence + status
```

传统 RAG 的优点是简单、稳定、容易实现，适合“这个制度怎么规定的”“某个配置是多少”这类基于片段的问答。

它的不足是：知识关系没有被显式保存。比如 A 系统依赖 B，B 又由 C 部门维护，如果这些信息分散在不同文档里，普通 RAG 可能只能召回一两个局部片段，不一定能稳定串起来。

## 3. 新增 GraphRAG 的流程

GraphRAG 在原来的 RAG 后面增加了一条“知识图谱分支”：

```text
上传文档
  ↓
解析与切分 chunks
  ↓
Graph Extractor 从 chunk 中抽取实体关系三元组
  ↓
写入 Neo4j 知识图谱
  ↓
社区发现 Community Detection
  ↓
生成社区摘要 Community Summary
  ↓
用户提问
  ↓
Graph Local Search / Graph Global Search
  ↓
和 Semantic / BM25 结果融合
  ↓
Prompt Builder 组合文档上下文 + 图谱上下文
  ↓
LLM 生成答案
```

本项目新增的 GraphRAG 模块主要位于：

```text
app/graphrag/
  schemas.py       数据结构：实体、关系、社区、图检索结果
  extractor.py     三元组抽取：LLM 抽取 + 规则 fallback
  graph_store.py   Neo4j 读写封装
  community.py     社区发现与社区摘要
  search.py        Graph Local Search / Global Search
  pipeline.py      构建图谱总流程

app/api/graph.py   GraphRAG API：health / build / search
scripts/build_graph.py  命令行构建图谱脚本
tests/test_graphrag.py  GraphRAG 单元测试
```

## 4. 什么是实体、关系、三元组

GraphRAG 的核心是“三元组”：

```text
主体 entity --关系 relation--> 客体 entity
```

例子：

```text
核心数据库 --备份频率--> 每 6 小时
运维平台 --调度--> 备份任务
RAG 系统 --包含--> 向量检索
Agent --调用--> kb_search 工具
```

本项目会保存这些信息：

- `subject`: 主体实体
- `relation`: 关系名称
- `object`: 客体实体
- `confidence`: 抽取置信度
- `evidence_text`: 支撑这条关系的原文证据
- `source_chunk_id`: 来源 chunk
- `file_name`: 来源文件
- `page`: 页码

这样回答时不仅能用图谱关系，还能追溯证据来源。

## 5. Neo4j 是什么

Neo4j 是一个图数据库。

普通数据库更像表格：

```text
用户表、文档表、消息表
```

Neo4j 更像一张关系网：

```text
(核心数据库)-[:备份频率]->(每 6 小时)
(备份任务)-[:由...调度]->(运维平台)
(运维平台)-[:属于]->(运维部门)
```

图数据库适合保存“谁和谁有什么关系”。GraphRAG 正好需要这种能力。

## 6. 本项目的 Neo4j 图谱结构

本项目设计了三类节点：

```text
Entity      实体节点，例如 核心数据库、运维平台、Agent、RAG
Chunk       文档片段节点，保存原始文本和 metadata
Community   社区节点，表示一组关系紧密的实体主题
```

主要关系：

```text
(Entity)-[:RELATION]->(Entity)
(Chunk)-[:MENTIONS]->(Entity)
(Entity)-[:IN_COMMUNITY]->(Community)
(Chunk)-[:SUPPORTS]->(Community)
```

可以理解成：

- `Entity` 负责保存“知识点”
- `RELATION` 负责保存“知识点之间的关系”
- `Chunk` 负责保存“这些知识来自哪段原文”
- `Community` 负责保存“一组相关知识的主题摘要”

## 7. Local Search 和 Global Search 的区别

GraphRAG 里常见两种搜索方式。

### 7.1 Graph Local Search

适合具体实体关系问题。

例如：

```text
数据库备份策略和哪些系统有关？
A 系统依赖哪些服务？
张三负责哪个项目？
```

流程：

```text
用户问题
  ↓
找到问题里的实体关键词
  ↓
去 Neo4j 找相关 Entity
  ↓
扩展周围 1-2 跳关系
  ↓
拿到关系路径、证据文本、来源 chunk
  ↓
组成 graph context
```

### 7.2 Graph Global Search

适合总结类、概览类问题。

例如：

```text
这个知识库主要有哪些主题？
公司 AI 平台整体建设情况如何？
企业运维制度主要覆盖哪些方面？
```

流程：

```text
用户问题
  ↓
匹配相关 Community Summary
  ↓
拿到多个社区摘要
  ↓
组成全局图谱上下文
```

简单说：

- Local Search 看“某个点附近的关系”
- Global Search 看“整个知识库的大主题”

## 8. GraphRAG 和传统 RAG 的区别

| 对比项 | 传统 RAG | GraphRAG |
|---|---|---|
| 核心数据 | 文档 chunk | 文档 chunk + 实体关系图谱 |
| 检索方式 | 关键词 / 向量相似度 | 图谱关系 / 社区摘要 / 向量 / BM25 融合 |
| 擅长问题 | 文档片段问答 | 跨文档关系、多跳推理、全局总结 |
| 证据形式 | sources 文档片段 | sources + relation path + community summary |
| 数据库 | 向量库 / BM25 文件 | 向量库 + Neo4j |
| 成本 | 较低 | 构图成本更高，需要抽取三元组 |
| 稳定性 | 简单稳定 | 依赖三元组质量和图谱质量 |

项目中不是用 GraphRAG 替代传统 RAG，而是把它作为增强能力：

```text
传统 RAG 负责语义召回和关键词召回
GraphRAG 负责实体关系召回和全局主题召回
Hybrid Graph 把两者融合
```

## 9. 新增检索策略

本项目现在支持这些 GraphRAG 策略：

```text
graph_local
graph_global
graphrag
hybrid_graph
hybrid_graph_rerank
```

含义：

- `graph_local`: 只走 Neo4j Local Search
- `graph_global`: 只走 Community Summary Global Search
- `graphrag`: 自动判断 local 或 global
- `hybrid_graph`: 融合 Semantic + BM25 + Graph
- `hybrid_graph_rerank`: 先融合 Semantic + BM25 + Graph，再走 rerank

推荐演示优先用：

```text
hybrid_graph_rerank
```

因为它保留了原来 Hybrid RAG 的稳定性，同时加入了 GraphRAG 的关系召回。

## 10. 配置说明

`.env.example` 中新增了这些配置：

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

最重要的是：

```env
ENABLE_GRAPHRAG=false
```

默认关闭，是为了保证没有 Neo4j、没有 API Key 时，原来的 RAG 仍然能跑。

要启用 GraphRAG，需要改成：

```env
ENABLE_GRAPHRAG=true
```

## 11. 如何运行起来

### 11.1 安装依赖

```bash
pip install -r requirements.txt
```

### 11.2 准备普通 RAG 索引

```bash
python scripts/seed_demo_docs.py
python scripts/build_index.py
```

这一步会生成：

```text
data/processed/chunks.json
data/vector_store/bm25_chunks.json
```

GraphRAG 构图也依赖 `chunks.json`。

### 11.3 启动 Neo4j

使用 Docker：

```bash
docker compose up -d neo4j
```

Neo4j 浏览器地址：

```text
http://127.0.0.1:7474
```

默认账号密码：

```text
username: neo4j
password: password
```

Bolt 连接地址：

```text
bolt://127.0.0.1:7687
```

### 11.4 开启 GraphRAG

修改 `.env`：

```env
ENABLE_GRAPHRAG=true
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password
NEO4J_DATABASE=neo4j
```

### 11.5 构建知识图谱

```bash
python scripts/build_graph.py
```

成功后会输出类似：

```text
chunks_processed: 100
entities_count: 80
relations_count: 120
communities_count: 8
failed_chunks: 0
latency_ms: 12345
```

### 11.6 启动 FastAPI 服务

```bash
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问：

```text
http://127.0.0.1:8000
```

API 文档：

```text
http://127.0.0.1:8000/docs
```

### 11.7 检查 GraphRAG 状态

```bash
curl http://127.0.0.1:8000/graph/health
```

正常启用并连接成功时，大致会看到：

```json
{
  "enabled": true,
  "connected": true,
  "uri": "bolt://127.0.0.1:7687",
  "database": "neo4j",
  "error": null
}
```

### 11.8 测试 Graph Search

```bash
curl -X POST "http://127.0.0.1:8000/graph/search" \
  -H "Content-Type: application/json" \
  -d "{\"query\":\"公司 AI 平台整体建设情况如何？\",\"search_type\":\"auto\",\"top_k\":5}"
```

### 11.9 测试 chat 中的 GraphRAG 策略

请求体示例：

```json
{
  "message": "数据库备份策略和哪些系统有关？",
  "conversation_id": null,
  "mode": "rag",
  "search_strategy": "hybrid_graph_rerank"
}
```

## 12. 没有 Neo4j 会怎么样

不会影响原系统。

如果：

```env
ENABLE_GRAPHRAG=false
```

那么：

- 不会连接 Neo4j
- 原来的 semantic / bm25 / hybrid / hybrid_rerank 仍然正常
- `/graph/health` 会显示 GraphRAG disabled
- `hybrid_graph` 会 fallback 到普通 hybrid

这是为了保证项目可以离线演示。

## 13. 没有 LLM API Key 会怎么样

Graph Extractor 有两种模式：

```text
LLMTripleExtractor
RuleBasedTripleExtractor
```

优先使用 LLM 抽取更高质量的三元组。

如果 LLM 不可用、API Key 没配、JSON 解析失败，就会 fallback 到规则抽取：

```text
根据“负责 / 属于 / 依赖 / 包含 / 用于 / 支持 / 要求 / 管理 / 部署 / 备份”等关键词抽取弱关系
```

规则抽取的效果不如 LLM，但可以保证离线 demo 能跑。

## 14. 面试时怎么讲

可以按这个顺序讲：

1. 我原来实现了完整 RAG 链路：文档解析、切分、embedding、向量库、BM25、Hybrid、Rerank、低置信拒答和 sources。
2. 普通 RAG 对局部问答很好，但对跨文档实体关系和全局总结不够稳定。
3. 所以我新增了 GraphRAG 分支，从 chunk 中抽取实体关系三元组。
4. 抽取出的实体、关系、原文证据会写入 Neo4j。
5. 对具体实体问题，用 Graph Local Search 沿实体关系找邻居和证据。
6. 对总结类问题，用社区发现和社区摘要做 Graph Global Search。
7. 最后把 GraphRAG 结果和 BM25、向量检索结果融合，形成 `hybrid_graph_rerank`。
8. 为了保证可演示性，我把 GraphRAG 做成可选能力；Neo4j 不可用会 fallback，LLM 不可用会走规则抽取。

一句话总结：

```text
这个项目不是只做了普通 RAG，而是把非结构化文档进一步结构化成 Neo4j 知识图谱，再用图检索增强普通检索，提升跨文档关系问答和全局总结能力。
```

## 15. GitHub 提交前检查

先查看当前修改：

```bash
git status
```

建议不要把下面这些内容提交到 GitHub：

```text
.env
data/
logs/
.pytest_cache/
.pytest-tmp*/
__pycache__/
```

`.env` 里可能有 API Key 或本地密码，不能传。

如果 `.gitignore` 还没忽略这些，可以确认里面有类似配置：

```gitignore
.env
data/
logs/
.pytest_cache/
.pytest-tmp*/
__pycache__/
```

## 16. 提交到本地 Git

推荐先只看文件列表：

```bash
git status --short
```

添加代码和文档：

```bash
git add README.md .env.example requirements.txt docker-compose.yml
git add app scripts tests docs
```

如果你不想提交本地上传的原始文档或临时文件，不要使用 `git add .`。

提交：

```bash
git commit -m "feat: add optional GraphRAG retrieval with Neo4j"
```

## 17. 推送到 GitHub

如果你已经绑定了远程仓库：

```bash
git remote -v
git push origin main
```

如果你的分支叫 `master`：

```bash
git push origin master
```

如果还没有绑定远程仓库：

```bash
git remote add origin https://github.com/你的用户名/你的仓库名.git
git branch -M main
git push -u origin main
```

## 18. GitHub README 展示建议

建议在 README 里突出这些点：

- Enterprise RAG + Agent + GraphRAG
- FastAPI + SQLite + Milvus + Neo4j
- BM25 / Semantic / Hybrid / Rerank / GraphRAG
- Local Search / Global Search
- sources 引用与低置信拒答
- Agent 工具调用与工具日志
- 检索评估 Hit@5 / MRR / Keyword Recall

项目演示时优先展示：

1. 上传文档
2. 构建普通索引
3. 启动 Neo4j
4. 构建 GraphRAG 图谱
5. 用 `hybrid_graph_rerank` 问一个关系型问题
6. 展示 sources 中的 Graph 标记和引用来源

