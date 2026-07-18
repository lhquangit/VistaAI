"""A-NEW2 — Provision-frame Extractor (LLM bóc, code chuẩn hoá).

LLM (FPT AI Inference) đọc 1 điều khoản → JSON provision-frame; code map sang ProvisionFrame.
Feed cho G1 Gap Classifier. `chat_json` injectable → test offline.
"""
from __future__ import annotations

from typing import Callable

from .. import llm
from ..frames import ProvisionFrame

_VALID_CT = {"TIMEFRAME", "RATE", "LIMIT", "CONDITION", "OTHER"}
_VALID_DIR = {"min", "max", "exact"}

SYSTEM = (
    "Bạn là trợ lý pháp chế ngân hàng. Đọc MỘT điều khoản và trích thành JSON "
    "provision-frame để so sánh máy. Chỉ trả JSON, không giải thích."
)

USER_TEMPLATE = """Điều khoản:
\"\"\"{text}\"\"\"

Trả JSON đúng schema:
{{
  "subject": "đối tượng điều chỉnh (ngắn gọn)",
  "obligation": "nghĩa vụ/hành động chính (vd 'kỳ hạn tối thiểu')",
  "constraint_type": "TIMEFRAME | RATE | LIMIT | CONDITION | OTHER",
  "value": số hoặc null,
  "unit": "ngày|tuần|tháng|năm|%|VND|null",
  "direction": "min | max | exact | null",
  "references": ["mã văn bản được dẫn chiếu", ...]
}}"""

ChatJson = Callable[[str, str], dict]


def extract_frame(
    clause_key: str,
    side: str,
    text: str,
    *,
    chat_json: ChatJson = llm.chat_json,
) -> ProvisionFrame:
    data = chat_json(SYSTEM, USER_TEMPLATE.format(text=text))
    return _to_frame(clause_key, side, text, data)


def _to_frame(clause_key: str, side: str, text: str, data: dict) -> ProvisionFrame:
    ct = str(data.get("constraint_type", "OTHER")).upper()
    if ct not in _VALID_CT:
        ct = "OTHER"
    direction = data.get("direction")
    direction = direction if direction in _VALID_DIR else None
    value = data.get("value")
    value = float(value) if isinstance(value, (int, float)) else None
    unit = data.get("unit") or None
    refs = tuple(str(r) for r in (data.get("references") or []) if r)
    return ProvisionFrame(
        clause_key=clause_key,
        side=side,
        subject=str(data.get("subject", "")).strip(),
        obligation=str(data.get("obligation", "")).strip(),
        constraint_type=ct,
        value=value,
        unit=None if unit in (None, "null", "") else str(unit),
        direction=direction,
        raw_text=text,
        references=refs,
    )
