from __future__ import annotations

from app.config import settings


def reflect(tool_calls: list[dict]) -> dict:
    kb_calls = [call for call in tool_calls if call.get("tool_name") == "kb_search"]
    if kb_calls:
        top_score = kb_calls[-1].get("output", {}).get("top_score", 0.0)
        if top_score < settings.min_retrieval_score:
            return {
                "need_more_evidence": True,
                "comment": "知识库检索置信度偏低，最终回答应触发拒答或提示补充资料。",
            }
    failed = [call for call in tool_calls if call.get("status") != "success"]
    if failed:
        return {
            "need_more_evidence": False,
            "comment": "部分工具不可用，最终回答需要说明工具限制。",
        }
    return {"need_more_evidence": False, "comment": "工具结果可用于生成最终回答。"}
