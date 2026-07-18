"""Doc-type classifier — REGULAR circular vs AMENDMENT ("sửa đổi, bổ sung").

Routes an uploaded legal document (a "Thông tư") into one of two flows:

- REGULAR    : a standalone new circular → compared directly against the
               company's internal legacy (existing gap flow).
- AMENDMENT  : "Thông tư sửa đổi, bổ sung ... của Thông tư số XX/YYYY/TT-…" →
               carries only deltas; must be applied on top of its PARENT
               circular before any comparison makes sense.

Deterministic regex is the frame (precision-first, reproducible); an injectable
LLM (`chat_json`) is only consulted when the header is ambiguous. The LLM never
overrides a confident regex verdict — it only fills the "don't know" gap.

Works on the document HEADER region — the preamble text before the first
"Điều N." — since that is where the title / "sửa đổi, bổ sung" clause and the
parent reference live.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

# --- doc types ---------------------------------------------------------------
REGULAR = "REGULAR"
AMENDMENT = "AMENDMENT"

# Circular code, e.g. "10/2024/TT-NHNN" (số/năm/TT-<cơ quan>).
_RE_TT_CODE = re.compile(r"\b(\d{1,3}/\d{4}/TT-[A-ZĐ]{2,12})\b")

# Amendment markers in the preamble/title.
_RE_AMEND_MARK = re.compile(r"sửa\s*đổi|bổ\s*sung|thay\s*thế", re.IGNORECASE)

# The parent reference phrase: "... của Thông tư số 10/2024/TT-NHNN".
_RE_PARENT_PHRASE = re.compile(r"của\s+Thông\s*tư\s*(?:số)?", re.IGNORECASE)

# First article marker → everything before it is the header region.
_RE_FIRST_ARTICLE = re.compile(r"^\s*Điều\s+\d+", re.IGNORECASE | re.MULTILINE)


@dataclass
class DocClass:
    doc_type: str                 # REGULAR | AMENDMENT
    parent_code: str | None = None  # circular code this doc amends (AMENDMENT only)
    own_code: str | None = None     # this doc's own circular code, if stated
    needs_review: bool = False      # ambiguous → route to a human
    reason: str = ""


ChatJson = Callable[[str, str], dict]


def header_region(text: str, *, max_chars: int = 1200) -> str:
    """Text before the first 'Điều N.' (the preamble/title), capped."""
    m = _RE_FIRST_ARTICLE.search(text)
    head = text[: m.start()] if m else text
    return head[:max_chars]


def classify_doc(text: str, *, chat_json: ChatJson | None = None) -> DocClass:
    """Classify a parsed document. Regex-first; LLM only for the ambiguous case."""
    head = header_region(text)
    codes = _RE_TT_CODE.findall(head)
    has_marker = bool(_RE_AMEND_MARK.search(head))

    if not has_marker:
        # No amend language anywhere in the header → a standalone circular.
        return DocClass(REGULAR, own_code=codes[0] if codes else None,
                        reason="Không thấy dấu hiệu 'sửa đổi/bổ sung' → thông tư thường.")

    parent, own = _split_parent_own(head, codes)
    if parent:
        return DocClass(AMENDMENT, parent_code=parent, own_code=own,
                        reason=f"Sửa đổi/bổ sung Thông tư {parent}.")

    # Marker present but no resolvable parent code → ambiguous. Try the LLM, then
    # fall back to needs_review (precision-first: never guess a parent).
    if chat_json is not None:
        llm_res = _classify_via_llm(head, chat_json)
        if llm_res is not None:
            return llm_res
    return DocClass(AMENDMENT, own_code=own, needs_review=True,
                    reason="Có dấu hiệu sửa đổi/bổ sung nhưng không xác định được Thông tư gốc — cần rà.")


def _split_parent_own(head: str, codes: list[str]) -> tuple[str | None, str | None]:
    """Pick the parent circular code (after 'của Thông tư số') and the doc's own.

    Returns (parent_code | None, own_code | None).
    """
    if not codes:
        return None, None
    phrase = _RE_PARENT_PHRASE.search(head)
    if phrase:
        # First TT code appearing AFTER "của Thông tư [số]" is the parent.
        after = _RE_TT_CODE.search(head, phrase.end())
        if after:
            parent = after.group(1)
            own = next((c for c in codes if c != parent), None)
            return parent, own
    if len(codes) >= 2:
        # Two codes, no explicit phrase: assume own-first, parent-second.
        return codes[1], codes[0]
    # Exactly one code + marker but no parent phrase → can't tell own vs parent.
    return None, codes[0]


_LLM_SYSTEM = (
    "Bạn là trợ lý pháp chế. Xác định một văn bản Thông tư là loại thường hay "
    "sửa đổi/bổ sung, và nếu là sửa đổi thì Thông tư gốc bị sửa là mã nào. "
    "Chỉ trả JSON."
)
_LLM_USER = """Phần đầu văn bản:
\"\"\"{head}\"\"\"

Trả JSON đúng schema:
{{
  "doc_type": "REGULAR | AMENDMENT",
  "parent_code": "mã Thông tư gốc dạng 10/2024/TT-NHNN, hoặc null",
  "own_code": "mã của chính văn bản này, hoặc null"
}}"""


def _classify_via_llm(head: str, chat_json: ChatJson) -> DocClass | None:
    try:
        data = chat_json(_LLM_SYSTEM, _LLM_USER.format(head=head))
    except Exception:
        return None
    dt = str(data.get("doc_type", "")).upper()
    if dt not in (REGULAR, AMENDMENT):
        return None
    parent = data.get("parent_code")
    parent = parent if isinstance(parent, str) and _RE_TT_CODE.fullmatch(parent) else None
    own = data.get("own_code")
    own = own if isinstance(own, str) and _RE_TT_CODE.fullmatch(own) else None
    if dt == AMENDMENT and not parent:
        return DocClass(AMENDMENT, own_code=own, needs_review=True,
                        reason="LLM cho là sửa đổi nhưng không rõ Thông tư gốc — cần rà.")
    return DocClass(dt, parent_code=parent, own_code=own,
                    reason="Phân loại bằng LLM (header mập mờ).")
