from __future__ import annotations

import ast
import operator
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.rag.retriever import Retriever


class UnsafeExpression(ValueError):
    pass


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10:
            raise UnsafeExpression("Exponent is too large")
        return _OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_eval_node(node.operand))
    raise UnsafeExpression("Only basic numeric expressions are allowed")


def calculator(expression: str) -> dict[str, Any]:
    try:
        tree = ast.parse(expression, mode="eval")
        value = _eval_node(tree)
        return {"ok": True, "result": value}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@dataclass
class KnowledgeBaseSearchTool:
    retriever: Retriever

    def run(self, query: str, strategy: str | None = None) -> dict[str, Any]:
        results = self.retriever.search(query, strategy=strategy, top_k=settings.top_k)
        return {
            "ok": bool(results),
            "results": [result.source_payload() for result in results],
            "top_score": round(results[0].score, 4) if results else 0.0,
        }


def web_search(query: str) -> dict[str, Any]:
    return {
        "ok": False,
        "message": "当前未配置真实搜索 API。可在生产环境接入 SerpAPI、Bing Search 或企业内网搜索。",
        "query": query,
    }
