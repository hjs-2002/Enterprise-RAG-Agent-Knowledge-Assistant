from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.rag.schemas import SearchResult


@dataclass
class LLMResult:
    answer: str
    status: str
    error: str | None = None


class OpenAICompatibleLLM:
    def chat(
        self,
        messages: list[dict[str, str]],
        contexts: list[SearchResult] | None = None,
    ) -> LLMResult:
        if settings.disable_remote_llm:
            return LLMResult(
                answer=self._offline_mock_answer(contexts or []),
                status="mock_answer",
                error=None,
            )
        if not settings.openai_api_key:
            return LLMResult(answer="", status="llm_error", error="OPENAI_API_KEY is empty")
        try:
            import requests

            url = settings.openai_base_url.rstrip("/") + "/chat/completions"
            response = requests.post(
                url,
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={"model": settings.llm_model, "messages": messages, "temperature": 0.2},
                timeout=settings.llm_timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
            return LLMResult(answer=content, status="answered")
        except Exception as exc:
            return LLMResult(answer="", status="llm_error", error=str(exc)[:300])

    def test(self) -> dict:
        if settings.disable_remote_llm:
            return {"ok": True, "status": "disabled", "message": "Remote LLM is disabled"}
        result = self.chat([{"role": "user", "content": "ping"}], contexts=[])
        return {"ok": result.status != "llm_error", "status": result.status, "error": result.error}

    def _offline_mock_answer(self, contexts: list[SearchResult]) -> str:
        if not contexts:
            return "知识库中没有足够依据回答该问题。"
        bullets = []
        for idx, context in enumerate(contexts[:3], start=1):
            snippet = context.text.replace("\n", " ")[:220]
            page = f" page {context.page}" if context.page is not None else ""
            bullets.append(f"{idx}. {snippet}（来源：{context.file_name}{page}）")
        return "【离线演示模式】根据已检索到的知识库片段，可以参考以下依据：\n" + "\n".join(
            bullets
        )
