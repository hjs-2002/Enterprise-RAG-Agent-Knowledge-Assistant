from __future__ import annotations

import re


def plan_tools(question: str) -> list[dict]:
    plan: list[dict] = []
    stripped = question.strip()
    expression = _extract_expression(stripped)
    if expression:
        plan.append({"tool": "calculator", "input": expression})

    web_keywords = ["最新", "今天", "昨日", "新闻", "网页", "互联网", "实时"]
    if any(keyword in stripped for keyword in web_keywords):
        plan.append({"tool": "web_search", "input": stripped})

    if not expression or len(stripped) > len(expression) + 4:
        plan.insert(0, {"tool": "kb_search", "input": stripped})
    return plan or [{"tool": "kb_search", "input": stripped}]


def _extract_expression(text: str) -> str | None:
    if any(word in text for word in ["计算", "算一下", "等于"]):
        candidates = re.findall(r"[-+*/().%\d\s]+", text)
        candidates = [c.strip() for c in candidates if re.search(r"\d", c)]
        return max(candidates, key=len) if candidates else None
    if re.fullmatch(r"[-+*/().%\d\s]+", text) and re.search(r"\d", text):
        return text
    return None
