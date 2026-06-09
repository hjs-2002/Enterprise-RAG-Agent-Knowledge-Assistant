from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.evaluation.runner import compare_strategies


if __name__ == "__main__":
    result = compare_strategies()
    print(json.dumps(result, ensure_ascii=False, indent=2))
