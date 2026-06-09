from __future__ import annotations


def summarize_messages(messages: list[dict], max_chars: int = 500) -> tuple[str, dict]:
    """Rule-based fallback summary used when no remote LLM is available."""
    if not messages:
        return "", {"summary_type": "rule_based_summary"}
    user_parts = [m["content"] for m in messages if m.get("role") == "user"]
    assistant_parts = [m["content"] for m in messages if m.get("role") == "assistant"]
    question = user_parts[-1] if user_parts else ""
    answer = assistant_parts[-1] if assistant_parts else ""
    summary = f"用户最近问题：{question}\n助手回答要点：{answer}"
    if len(summary) > max_chars:
        summary = summary[: max_chars - 3] + "..."
    return summary, {"summary_type": "rule_based_summary"}
