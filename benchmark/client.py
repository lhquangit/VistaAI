"""Client gọi clause_layer /ask cho benchmark.

--mock  : đọc benchmark/mocks/ask_{mode}.json (không cần backend, dùng ở C2).
thật    : POST http://localhost:8100/ask  (khớp docs/api-contract.md).

Cùng một endpoint, phân biệt standard vs extended bằng tham số `mode` (Cách A).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MOCK_DIR = Path(__file__).parent / "mocks"
DEFAULT_BASE = "http://localhost:8100"


_BY_QUESTION: dict[str, Any] | None = None


def _by_question() -> dict[str, Any]:
    global _BY_QUESTION
    if _BY_QUESTION is None:
        _BY_QUESTION = json.loads((MOCK_DIR / "by_question.json").read_text(encoding="utf-8"))
    return _BY_QUESTION


def ask(question: str, as_of_date: str, mode: str, *, mock: bool = False,
        qid: str | None = None, base_url: str = DEFAULT_BASE) -> dict[str, Any]:
    if mode not in ("standard", "extended"):
        raise ValueError(f"mode phải là standard|extended, nhận: {mode}")
    if mock:
        # ưu tiên mock theo câu hỏi (thể hiện đúng kỳ vọng); fallback file chung.
        per_q = _by_question().get(qid or "")
        data = dict(per_q[mode]) if per_q else json.loads(
            (MOCK_DIR / f"ask_{mode}.json").read_text(encoding="utf-8"))
        data["mode"] = mode
        return data

    import requests  # import trễ để --mock không cần requests
    res = requests.post(
        f"{base_url}/ask",
        json={"question": question, "as_of_date": as_of_date, "mode": mode},
        timeout=60,
    )
    res.raise_for_status()
    return res.json()
