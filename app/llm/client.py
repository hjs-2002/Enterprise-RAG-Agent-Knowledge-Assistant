from __future__ import annotations

import re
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
        direct_answer = self._extract_answer(contexts[0].text)
        if direct_answer:
            page = f" page {contexts[0].page}" if contexts[0].page is not None else ""
            return f"【离线演示模式】{direct_answer}\n\n来源：{contexts[0].file_name}{page}"

        bullets: list[str] = []
        for idx, context in enumerate(contexts[:2], start=1):
            snippet = self._clean_evidence_text(context.text)
            page = f" page {context.page}" if context.page is not None else ""
            bullets.append(f"{idx}. {snippet}（来源：{context.file_name}{page}）")
        return "【离线演示模式】根据知识库检索结果，建议参考：\n" + "\n".join(bullets)

    def _extract_answer(self, text: str) -> str | None:
        match = re.search(r"(?:答案|answer)\s*[：:]\s*(.+)", text, flags=re.IGNORECASE)
        if not match:
            return None
        answer = re.sub(r"(?:负责人|owner)\s*[：:].*", "", match.group(1), flags=re.IGNORECASE)
        answer = re.sub(r"\s+", " ", answer).strip(" ；;，,。")
        return answer or None

    def _clean_evidence_text(self, text: str) -> str:
        answer = self._extract_answer(text)
        if answer:
            text = answer
        text = re.sub(
            r"(?:问题|question)\s*[：:].*?(?=(答案|answer)\s*[：:]|$)",
            "",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(r"(?:负责人|owner)\s*[：:].*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"`([^`]+)`", r"\1", text)
        text = re.sub(r"\s+", " ", text).strip(" ；;，,。")
        if len(text) > 180:
            text = text[:177].rstrip() + "..."
        return text or "已检索到相关知识片段。"
