from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings
from app.graphrag.pipeline import GraphRAGPipeline


if __name__ == "__main__":
    if not settings.enable_graphrag:
        print("GraphRAG is disabled. Set ENABLE_GRAPHRAG=true in .env first.")
        raise SystemExit(0)
    result = GraphRAGPipeline().build(clear=False)
    print(result)
