from __future__ import annotations

from app.rag.schemas import SearchResult


def build_prompt_messages(
    question: str,
    contexts: list[SearchResult],
    short_term_memory: list[dict],
    long_term_memory: list[dict],
) -> list[dict[str, str]]:
    context_lines = []
    for idx, item in enumerate(contexts, start=1):
        page = f", page={item.page}" if item.page is not None else ""
        context_lines.append(
            f"[source:{idx} file={item.file_name}{page} score={item.score:.3f}]\n{item.text}"
        )
    short_lines = [
        f"{message['role']}: {message['content']}" for message in short_term_memory[-12:]
    ]
    long_lines = [f"- {memory['content']}" for memory in long_term_memory[:8]]
    system = (
        "你是企业知识库问答助手。必须只根据提供的知识库上下文回答问题；"
        "如果上下文不足，明确拒答并说明知识库没有足够依据。"
        "回答必须包含引用来源，格式如“来源：文件名 page 2”。"
        "不要编造制度、数字、日期、负责人或流程。优先使用中文回答。"
    )
    user = f"""
【当前会话短期记忆】
{chr(10).join(short_lines) if short_lines else "无"}

【用户长期记忆】
{chr(10).join(long_lines) if long_lines else "无"}

【知识库上下文】
{chr(10).join(context_lines) if context_lines else "无"}

【用户问题】
{question}

请给出有依据的回答，并在结尾列出引用来源。
""".strip()
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
