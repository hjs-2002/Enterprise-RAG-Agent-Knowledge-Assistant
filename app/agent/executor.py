from __future__ import annotations

import time

from app.agent.logs import record_tool_call
from app.agent.planner import plan_tools
from app.agent.reflection import reflect
from app.agent.tools import KnowledgeBaseSearchTool, calculator, web_search
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import Retriever


class AgentExecutor:
    def __init__(
        self,
        retriever: Retriever | None = None,
        pipeline: RAGPipeline | None = None,
    ):
        self.retriever = retriever or Retriever()
        self.pipeline = pipeline or RAGPipeline(retriever=self.retriever)
        self.kb_tool = KnowledgeBaseSearchTool(self.retriever)

    def run(
        self,
        question: str,
        user_id: str | None = None,
        conversation_id: str | None = None,
        search_strategy: str | None = None,
    ) -> dict:
        tool_calls: list[dict] = []
        for step in plan_tools(question):
            started = time.perf_counter()
            tool_name = step["tool"]
            tool_input = step["input"]
            if tool_name == "kb_search":
                output = self.kb_tool.run(tool_input, strategy=search_strategy)
            elif tool_name == "calculator":
                output = calculator(tool_input)
            elif tool_name == "web_search":
                output = web_search(tool_input)
            else:
                output = {"ok": False, "error": f"Unknown tool: {tool_name}"}
            latency_ms = int((time.perf_counter() - started) * 1000)
            status = "success" if output.get("ok") else "failed"
            call = {
                "tool_name": tool_name,
                "input": tool_input,
                "output": output,
                "status": status,
                "latency_ms": latency_ms,
            }
            tool_calls.append(call)
            record_tool_call(
                user_id, conversation_id, tool_name, tool_input, output, status, latency_ms
            )

        reflection = reflect(tool_calls)
        calc_calls = [call for call in tool_calls if call["tool_name"] == "calculator"]
        kb_calls = [call for call in tool_calls if call["tool_name"] == "kb_search"]

        if kb_calls:
            rag_result = self.pipeline.answer(
                question,
                user_id=user_id,
                conversation_id=conversation_id,
                search_strategy=search_strategy,
            )
            final_answer = rag_result["answer"]
            if calc_calls and calc_calls[-1]["output"].get("ok"):
                final_answer += f"\n\n计算结果：{calc_calls[-1]['output']['result']}"
            return {
                "final_answer": final_answer,
                "tool_calls": tool_calls,
                "reflection": reflection,
                "answer_status": rag_result["answer_status"],
                "sources": rag_result.get("sources", []),
                "retrieval_confidence": rag_result.get("retrieval_confidence", 0.0),
                "latency_ms": rag_result.get("latency_ms", 0),
            }

        if calc_calls and calc_calls[-1]["output"].get("ok"):
            return {
                "final_answer": f"计算结果：{calc_calls[-1]['output']['result']}",
                "tool_calls": tool_calls,
                "reflection": reflection,
                "answer_status": "answered",
                "sources": [],
                "retrieval_confidence": 1.0,
                "latency_ms": sum(call["latency_ms"] for call in tool_calls),
            }

        return {
            "final_answer": "Agent 未获得足够工具结果，无法可靠回答。",
            "tool_calls": tool_calls,
            "reflection": reflection,
            "answer_status": "insufficient_context",
            "sources": [],
            "retrieval_confidence": 0.0,
            "latency_ms": sum(call["latency_ms"] for call in tool_calls),
        }
