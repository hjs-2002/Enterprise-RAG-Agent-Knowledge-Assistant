from __future__ import annotations

import json
from pathlib import Path

from app.config import settings


def load_eval_questions(path: str | Path | None = None) -> list[dict]:
    target = Path(path or settings.eval_dir / "eval_questions.json")
    if not target.exists():
        return []
    return json.loads(target.read_text(encoding="utf-8"))
