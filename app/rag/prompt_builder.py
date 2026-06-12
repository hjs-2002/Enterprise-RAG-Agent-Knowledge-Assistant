from __future__ import annotations

from app.rag.schemas import SearchResult


def build_prompt_messages(
    question: str,
    contexts: list[SearchResult],
    short_term_memory: list[dict],
    long_term_memory: list[dict],
) -> list[dict[str, str]]:
    document_lines = []
    graph_lines = []
    for idx, item in enumerate(contexts, start=1):
        page = f", page={item.page}" if item.page is not None else ""
        source_type = item.metadata.get("source_type", "vector")
        line = f"[source:{idx} type={source_type} file={item.file_name}{page} score={item.score:.3f}]\n{item.text}"
        if source_type == "graph":
            graph_context = item.metadata.get("graph_context") or item.text
            graph_lines.append(f"[graph:{idx} search={item.metadata.get('graph_search_type', 'auto')}]\n{graph_context}")
        else:
            document_lines.append(line)

    short_lines = [
        f"{message['role']}: {message['content']}" for message in short_term_memory[-12:]
    ]
    long_lines = [f"- {memory['content']}" for memory in long_term_memory[:8]]
    system = (
        "你是企业知识库问答助手。请严格基于给定上下文回答问题。"
        "上下文分为文档检索上下文和知识图谱上下文。"
        "如果知识图谱中存在实体关系路径，请简要说明关系路径。"
        "不要编造上下文中没有的信息；证据不足时必须回答：知识库中没有足够依据回答该问题。"
        "回答后请列出引用来源，优先使用中文。"
    )
    user = f"""
【当前会话短期记忆】
{chr(10).join(short_lines) if short_lines else "无"}

【用户长期记忆】
{chr(10).join(long_lines) if long_lines else "无"}

【文档检索上下文】
{chr(10).join(document_lines) if document_lines else "无"}

【知识图谱上下文】
{chr(10).join(graph_lines) if graph_lines else "无"}

【用户问题】
{question}

【回答要求】
1. 优先依据上下文回答。
2. 如果知识图谱中存在实体关系路径，请简要说明。
3. 不要编造上下文中没有的信息。
4. 如果证据不足，请回答“知识库中没有足够依据回答该问题”。
5. 回答末尾列出引用来源。
""".strip()
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
