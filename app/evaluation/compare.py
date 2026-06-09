from __future__ import annotations

from app.evaluation.runner import compare_strategies


def render_markdown_report() -> str:
    comparison = compare_strategies()
    lines = [
        "# Retrieval Strategy Report",
        "",
        "| Strategy | Hit@5 | MRR | Keyword Recall | Avg Latency(ms) |",
        "|---|---:|---:|---:|---:|",
    ]
    for item in comparison["results"]:
        lines.append(
            f"| {item['strategy']} | {item['hit_at_5']} | {item['mrr']} | "
            f"{item['keyword_recall']} | {item['avg_latency_ms']} |"
        )
    lines.append("")
    lines.append(f"Best strategy: **{comparison['best_strategy']}**")
    return "\n".join(lines)
