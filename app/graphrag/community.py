from __future__ import annotations

import hashlib
from collections import defaultdict

from app.config import settings
from app.graphrag.graph_store import GraphStoreUnavailable, Neo4jGraphStore
from app.graphrag.schemas import GraphCommunity


def _community_id(names: list[str]) -> str:
    digest = hashlib.md5("|".join(sorted(names)).encode("utf-8")).hexdigest()[:10]
    return f"c_{digest}"


class GraphCommunityBuilder:
    def __init__(self, store: Neo4jGraphStore | None = None) -> None:
        self.store = store or Neo4jGraphStore()

    def build(self) -> dict:
        if not settings.enable_graph_community:
            return {"communities": 0, "algorithm": "disabled"}
        try:
            payload = self.store.fetch_entities_relations()
        except GraphStoreUnavailable as exc:
            return {"communities": 0, "algorithm": "unavailable", "error": str(exc)}

        try:
            import networkx as nx
        except Exception as exc:
            return {"communities": 0, "algorithm": "networkx_unavailable", "error": str(exc)[:160]}

        graph = nx.Graph()
        for entity in payload["entities"]:
            graph.add_node(entity["name"])
        for relation in payload["relations"]:
            graph.add_edge(relation["subject"], relation["object"], relation=relation)
        if graph.number_of_nodes() == 0:
            return {"communities": 0, "algorithm": "empty"}

        groups, algorithm = self._detect(graph)
        count = 0
        for names in groups:
            if not names:
                continue
            relations = [data["relation"] for s, o, data in graph.edges(names, data=True) if "relation" in data]
            community = GraphCommunity(
                community_id=_community_id(names),
                title=f"{names[0]} 等 {len(names)} 个实体",
                summary=self._summarize(names, relations),
                size=len(names),
                entities=names,
            )
            self.store.upsert_community(community)
            for name in names:
                self.store.link_entity_community(name, community.community_id)
            for relation in relations[: settings.graph_summary_max_chunks]:
                chunk_id = relation.get("source_chunk_id")
                if chunk_id:
                    self.store.link_chunk_community(chunk_id, community.community_id)
            count += 1
        return {"communities": count, "algorithm": algorithm}

    def _detect(self, graph) -> tuple[list[list[str]], str]:
        if settings.graph_community_algo.lower() == "leiden":
            try:
                import igraph as ig
                import leidenalg

                names = list(graph.nodes())
                index = {name: idx for idx, name in enumerate(names)}
                edges = [(index[a], index[b]) for a, b in graph.edges()]
                ig_graph = ig.Graph(n=len(names), edges=edges)
                partition = leidenalg.find_partition(ig_graph, leidenalg.ModularityVertexPartition)
                return [[names[idx] for idx in group] for group in partition], "leiden"
            except Exception:
                pass
        try:
            import community as community_louvain

            partition = community_louvain.best_partition(graph)
            grouped: dict[int, list[str]] = defaultdict(list)
            for node, label in partition.items():
                grouped[label].append(node)
            return list(grouped.values()), "louvain"
        except Exception:
            return [list(group) for group in nx.connected_components(graph)], settings.graph_community_fallback

    def _summarize(self, names: list[str], relations: list[dict]) -> str:
        core = "、".join(names[:6])
        rel_text = "；".join(
            f"{item.get('subject')}-{item.get('relation')}-{item.get('object')}"
            for item in relations[:6]
        )
        if not rel_text:
            rel_text = "暂无明确关系边"
        return f"该社区包含 {len(names)} 个实体，核心实体包括：{core}。主要关系包括：{rel_text}。"
