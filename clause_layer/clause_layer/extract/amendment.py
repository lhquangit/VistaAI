"""Amendment delta extractor — what a "Thông tư sửa đổi, bổ sung" changes.

Each provision of an amending circular reads like:
    "Sửa đổi, bổ sung Khoản 1 Điều 3 như sau: <văn bản mới>"
    "Bổ sung Điều 7a như sau: <văn bản mới>"
    "Bãi bỏ Điểm b Khoản 2 Điều 5"

We turn each into an AmendOp {operation, locus (article/clause/point), new_text}
so amend.py can apply it to the parent circular via versioning.

Regex is the frame (precision-first, reproducible); an injectable LLM
(`chat_json`) is the fallback ONLY for blocks the regex can't parse — it never
overrides a confident regex parse. A block with an operation word but an
unparseable locus is returned needs_review (never guessed).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Callable

AMEND = "AMEND"    # sửa đổi / thay thế nội dung một điều khoản đã có
ADD = "ADD"        # bổ sung một điều khoản mới
REPEAL = "REPEAL"  # bãi bỏ một điều khoản

# Operation keyword → op. Order matters: check the most specific phrasing first.
_OP_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"sửa\s*đổi", re.IGNORECASE), AMEND),
    (re.compile(r"thay\s*thế", re.IGNORECASE), AMEND),
    (re.compile(r"bãi\s*bỏ", re.IGNORECASE), REPEAL),
    (re.compile(r"bổ\s*sung", re.IGNORECASE), ADD),
]

_LOCUS_POINT = re.compile(
    r"Điểm\s+([a-zđ])\s+Khoản\s+(\d+)\s+Điều\s+(\d+[A-Za-zĐđ]?)", re.IGNORECASE)
_LOCUS_CLAUSE = re.compile(
    r"Khoản\s+(\d+)\s+Điều\s+(\d+[A-Za-zĐđ]?)", re.IGNORECASE)
_LOCUS_ARTICLE = re.compile(r"Điều\s+(\d+[A-Za-zĐđ]?)", re.IGNORECASE)

# "... như sau:" (or ". như sau") introduces the replacement/added text.
_RE_NHU_SAU = re.compile(r"như\s+sau\s*[:\.]?", re.IGNORECASE)


@dataclass
class AmendOp:
    operation: str                 # AMEND | ADD | REPEAL
    article_no: str | None = None
    clause_no: str | None = None
    point_no: str | None = None    # normalized upper, e.g. "B"
    new_text: str = ""
    raw: str = ""
    needs_review: bool = False
    reason: str = ""

    @property
    def has_locus(self) -> bool:
        return self.article_no is not None


ChatJson = Callable[[str, str], dict]


def _point_code(letter: str) -> str:
    return unicodedata.normalize("NFC", letter).upper()


def _detect_op(text: str) -> str | None:
    for pat, op in _OP_PATTERNS:
        if pat.search(text):
            return op
    return None


def _detect_locus(text: str) -> tuple[str | None, str | None, str | None]:
    """Return (article_no, clause_no, point_no) — most specific match wins."""
    m = _LOCUS_POINT.search(text)
    if m:
        return m.group(3), m.group(2), _point_code(m.group(1))
    m = _LOCUS_CLAUSE.search(text)
    if m:
        return m.group(2), m.group(1), None
    m = _LOCUS_ARTICLE.search(text)
    if m:
        return m.group(1), None, None
    return None, None, None


def _new_text(text: str) -> str:
    m = _RE_NHU_SAU.search(text)
    if m:
        return text[m.end():].strip()
    return ""


def parse_amendment_block(text: str, *, chat_json: ChatJson | None = None) -> AmendOp | None:
    """Parse ONE amendment provision into an AmendOp, or None if it isn't one."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    op = _detect_op(text)
    if op is None:
        return None  # not an amendment provision

    article_no, clause_no, point_no = _detect_locus(text)
    new_text = _new_text(text)

    if article_no is None:
        # Operation word but no parseable locus → try LLM, else needs_review.
        if chat_json is not None:
            llm_op = _parse_via_llm(text, chat_json)
            if llm_op is not None:
                return llm_op
        return AmendOp(operation=op, raw=text, needs_review=True,
                       reason="Xác định được thao tác nhưng không rõ Điều/Khoản/Điểm mục tiêu — cần rà.")

    # AMEND/ADD need replacement text; REPEAL does not.
    needs_review = op in (AMEND, ADD) and not new_text
    reason = "Thiếu nội dung mới sau 'như sau:' — cần rà." if needs_review else ""
    return AmendOp(operation=op, article_no=article_no, clause_no=clause_no,
                   point_no=point_no, new_text=new_text, raw=text,
                   needs_review=needs_review, reason=reason)


def extract_amendments(
    blocks: list[str], *, chat_json: ChatJson | None = None
) -> list[AmendOp]:
    """Parse each text block; keep only those that are amendment provisions."""
    ops = [parse_amendment_block(b, chat_json=chat_json) for b in blocks]
    return [o for o in ops if o is not None]


_LLM_SYSTEM = (
    "Bạn là trợ lý pháp chế. Đọc MỘT quy định sửa đổi/bổ sung và trích cấu trúc. "
    "Chỉ trả JSON."
)
_LLM_USER = """Quy định:
\"\"\"{text}\"\"\"

Trả JSON đúng schema:
{{
  "operation": "AMEND | ADD | REPEAL",
  "article_no": "số Điều, vd '3' hoặc '7a', hoặc null",
  "clause_no": "số Khoản hoặc null",
  "point_no": "chữ Điểm (a/b/c) hoặc null",
  "new_text": "nội dung mới nếu có, hoặc ''"
}}"""


def _parse_via_llm(text: str, chat_json: ChatJson) -> AmendOp | None:
    try:
        data = chat_json(_LLM_SYSTEM, _LLM_USER.format(text=text))
    except Exception:
        return None
    op = str(data.get("operation", "")).upper()
    if op not in (AMEND, ADD, REPEAL):
        return None
    article_no = data.get("article_no") or None
    if article_no is None:
        return AmendOp(operation=op, raw=text, needs_review=True,
                       reason="LLM không xác định được Điều mục tiêu — cần rà.")
    point = data.get("point_no")
    return AmendOp(
        operation=op,
        article_no=str(article_no),
        clause_no=str(data["clause_no"]) if data.get("clause_no") else None,
        point_no=_point_code(str(point)) if point else None,
        new_text=str(data.get("new_text") or "").strip(),
        raw=text,
        reason="Trích bằng LLM (regex không parse được).",
    )
