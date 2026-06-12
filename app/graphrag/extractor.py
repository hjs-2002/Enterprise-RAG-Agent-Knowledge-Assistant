from __future__ import annotations

import json
import re
from collections import OrderedDict
from typing import Any

from app.config import settings
from app.graphrag.schemas import GraphEntity, GraphExtractionResult, RelationTriple, normalize_entity_name
from app.llm.client import OpenAICompatibleLLM
from app.rag.schemas import Chunk

RELATION_WORDS = [
    "负责", "属于", "依赖", "包含", "用于", "支持", "要求", "管理", "部署", "备份",
    "审批", "连接", "访问", "禁止", "允许", "使用", "生成", "存储", "关联", "保护",
]
ENTITY_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_\-]{1,}|[\u4e00-\u9fa5A-Za-z0-9_\-]{2,18}")


def _sentence_split(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;\n])", text or "")
    return [part.strip() for part in parts if part.strip()]


def _clean_entity(value: str) -> str:
    value = re.sub(r"^[\s\-—、:：，。；;（）()【】\[\]#*]+", "", value or "")
    value = re.sub(r"[\s\-—、:：，。；;（）()【】\[\]#*]+$", "", value)
    value = re.sub(r"^(如果|当|在|对|将|把|由|并|且|和|及|或)", "", value)
    return value.strip()[:40]


def _entity_type(name: str) -> str:
    lower = name.lower()
    if any(token in name for token in ["部", "团队", "小组", "部门"]):
        return "department"
    if any(token in name for token in ["系统", "平台", "服务", "数据库", "API", "VPN", "MFA"]):
        return "system"
    if any(token in name for token in ["制度", "策略", "规范", "手册", "流程"]):
        return "policy"
    if lower in {"ai", "rag", "llm", "bm25", "milvus", "neo4j"}:
        return "concept"
    return "other"


def _dedupe_entities(entities: list[GraphEntity]) -> list[GraphEntity]:
    merged: OrderedDict[str, GraphEntity] = OrderedDict()
    for entity in entities:
        key = entity.normalized_name or normalize_entity_name(entity.name)
        if key and len(key) >= settings.graph_entity_min_len:
            merged.setdefault(key, entity)
    return list(merged.values())


def _dedupe_triples(triples: list[RelationTriple]) -> list[RelationTriple]:
    merged: OrderedDict[tuple[str, str, str], RelationTriple] = OrderedDict()
    for triple in triples:
        if not triple.subject or not triple.object or not triple.relation:
            continue
        if triple.confidence < settings.graph_relation_confidence_threshold and settings.graph_extractor_provider == "llm":
            continue
        merged.setdefault(triple.key, triple)
    return list(merged.values())[: settings.graph_max_triples_per_chunk]


class RuleBasedTripleExtractor:
    name = "rule_based"

    def extract(self, chunk: Chunk) -> GraphExtractionResult:
        entities: list[GraphEntity] = []
        triples: list[RelationTriple] = []
        text = chunk.text or ""

        for heading in re.findall(r"(?:^|\n)\s{0,3}(?:#{1,6}|\*\*)\s*([^\n*]{2,40})", text):
            heading = _clean_entity(heading)
            if heading:
                entities.append(GraphEntity(name=heading, entity_type=_entity_type(heading)))

        for sentence in _sentence_split(text):
            candidates = [_clean_entity(match.group(0)) for match in ENTITY_PATTERN.finditer(sentence)]
            for candidate in candidates:
                if len(normalize_entity_name(candidate)) >= settings.graph_entity_min_len:
                    entities.append(GraphEntity(name=candidate, entity_type=_entity_type(candidate)))

            for relation in RELATION_WORDS:
                if relation not in sentence:
                    continue
                left, right = sentence.split(relation, 1)
                left_candidates = [_clean_entity(item) for item in ENTITY_PATTERN.findall(left)]
                right_candidates = [_clean_entity(item) for item in ENTITY_PATTERN.findall(right)]
                subject = next((item for item in reversed(left_candidates) if len(normalize_entity_name(item)) >= settings.graph_entity_min_len), "")
                obj = next((item for item in right_candidates if len(normalize_entity_name(item)) >= settings.graph_entity_min_len), "")
                if subject and obj and normalize_entity_name(subject) != normalize_entity_name(obj):
                    triples.append(
                        RelationTriple(
                            subject=subject,
                            relation=relation,
                            object=obj,
                            confidence=0.55,
                            evidence_text=sentence[:260],
                            subject_type=_entity_type(subject),
                            object_type=_entity_type(obj),
                        )
                    )
                break

        for triple in triples:
            entities.append(GraphEntity(name=triple.subject, entity_type=triple.subject_type))
            entities.append(GraphEntity(name=triple.object, entity_type=triple.object_type))

        return GraphExtractionResult(
            chunk_id=chunk.id,
            entities=_dedupe_entities(entities),
            triples=_dedupe_triples(triples),
            extractor=self.name,
        )


class LLMTripleExtractor:
    name = "llm"

    def __init__(self, llm: OpenAICompatibleLLM | None = None, fallback: RuleBasedTripleExtractor | None = None):
        self.llm = llm or OpenAICompatibleLLM()
        self.fallback = fallback or RuleBasedTripleExtractor()

    def extract(self, chunk: Chunk) -> GraphExtractionResult:
        if settings.disable_remote_llm:
            return self.fallback.extract(chunk)
        result = self.llm.chat(
            [
                {"role": "system", "content": "你是企业知识图谱抽取助手，只输出 JSON。"},
                {"role": "user", "content": self._build_prompt(chunk.text)},
            ],
            contexts=[],
        )
        if result.status == "llm_error" or not result.answer:
            fallback = self.fallback.extract(chunk)
            fallback.error = result.error or "LLM extraction failed"
            return fallback
        try:
            extraction = self._from_payload(chunk, self._parse_json(result.answer))
            if not extraction.entities and not extraction.triples:
                raise ValueError("empty extraction")
            return extraction
        except Exception as exc:
            fallback = self.fallback.extract(chunk)
            fallback.error = f"LLM JSON parse failed: {str(exc)[:160]}"
            return fallback

    def _build_prompt(self, text: str) -> str:
        return f"""
你是企业知识图谱抽取助手。请从下面文档片段中抽取实体关系三元组。

要求：
1. 只抽取文档中明确出现或可以直接判断的关系。
2. 不要编造。
3. 实体名称要简洁。
4. relation_type 用中文或英文短语均可，但要稳定。
5. 每个三元组必须包含 evidence_text。
6. 输出 JSON，不要输出其他解释。
7. 最多输出 {settings.graph_max_triples_per_chunk} 个三元组。

文档片段：
{text[:3000]}

输出格式：
{{
  "entities": [{{"name": "...", "entity_type": "person/project/department/system/concept/policy/other"}}],
  "triples": [{{"subject": "...", "relation": "...", "object": "...", "confidence": 0.0, "evidence_text": "..."}}]
}}
""".strip()

    def _parse_json(self, answer: str) -> dict[str, Any]:
        text = answer.strip()
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            text = match.group(0)
        return json.loads(text)

    def _from_payload(self, chunk: Chunk, payload: dict[str, Any]) -> GraphExtractionResult:
        entities = [
            GraphEntity(name=str(item.get("name", "")).strip(), entity_type=str(item.get("entity_type", "other") or "other"))
            for item in payload.get("entities", [])
            if item.get("name")
        ]
        triples = []
        for item in payload.get("triples", []):
            try:
                triple = RelationTriple(
                    subject=str(item.get("subject", "")).strip(),
                    relation=str(item.get("relation") or item.get("relation_type") or "关联").strip(),
                    object=str(item.get("object", "")).strip(),
                    confidence=float(item.get("confidence", 0.6) or 0.6),
                    evidence_text=str(item.get("evidence_text", "")).strip()[:300],
                    subject_type="other",
                    object_type="other",
                )
                triples.append(triple)
                entities.append(GraphEntity(name=triple.subject, entity_type="other"))
                entities.append(GraphEntity(name=triple.object, entity_type="other"))
            except Exception:
                continue
        return GraphExtractionResult(
            chunk_id=chunk.id,
            entities=_dedupe_entities(entities),
            triples=_dedupe_triples(triples),
            extractor=self.name,
        )


def get_triple_extractor() -> RuleBasedTripleExtractor | LLMTripleExtractor:
    if settings.graph_extractor_provider.lower() == "rule_based":
        return RuleBasedTripleExtractor()
    return LLMTripleExtractor()
