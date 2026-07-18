"""T3 / G5 — Clause Extractor: markdown (SAG parse) → Điều/Khoản/Điểm + clause_key.

Bám cấu trúc văn bản pháp lý VN:
    Điều 2.  <tiêu đề>          → article
    1.  <nội dung>              → clause (Khoản)
    a)  <nội dung>             → point (Điểm)

Xử lý thực tế PDF: dòng bị wrap (gộp vào đơn vị hiện tại) + double-space (chuẩn hoá).
Regex làm khung (bố cục chuẩn); bố cục rối → về sau bổ sung LLM (SPEC §14). Deterministic, test được.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_RE_ARTICLE = re.compile(r"^Điều\s+(\d+[A-Za-zĐđ]?)\s*\.\s*(.*)$")
_RE_CLAUSE = re.compile(r"^(\d{1,2})\s*\.\s+(.+)$")
_RE_POINT = re.compile(r"^([a-zđ])\s*\)\s*(.+)$")


@dataclass
class Clause:
    clause_key: str
    doc_slug: str
    article_no: str | None
    clause_no: str | None
    point_no: str | None
    content: str
    parent_key: str | None
    level: str  # "article" | "clause" | "point"


def _norm(s: str) -> str:
    """Chuẩn hoá khoảng trắng thừa (PDF hay chèn double-space giữa chữ)."""
    return re.sub(r"[ \t]+", " ", s).strip()


def _point_code(letter: str) -> str:
    return unicodedata.normalize("NFC", letter).upper()


def extract_clauses(markdown: str, doc_slug: str) -> list[Clause]:
    clauses: list[Clause] = []
    by_key: dict[str, Clause] = {}
    cur_article: str | None = None
    cur_clause: str | None = None
    cur: Clause | None = None

    def push(level, article, clause, point, content):
        nonlocal cur
        parts = [doc_slug, f"D{article}"] if article else [doc_slug]
        if clause:
            parts.append(f"K{clause}")
        if point:
            parts.append(_point_code(point))
        key = "-".join(parts)
        parent = None
        if level == "clause":
            parent = f"{doc_slug}-D{article}"
        elif level == "point":
            # Điểm có thể nằm dưới Khoản, hoặc TRỰC TIẾP dưới Điều (không có Khoản)
            parent = f"{doc_slug}-D{article}-K{clause}" if clause else f"{doc_slug}-D{article}"
        c = Clause(key, doc_slug, article, clause, point, _norm(content), parent, level)
        clauses.append(c)
        by_key[key] = c
        cur = c
        return c

    for raw in markdown.splitlines():
        line = _norm(raw)
        if not line:
            continue
        m = _RE_ARTICLE.match(line)
        if m:
            cur_article, cur_clause = m.group(1), None
            push("article", cur_article, None, None, m.group(2))
            continue
        m = _RE_CLAUSE.match(line)
        if m and cur_article:  # Khoản chỉ hợp lệ trong một Điều
            cur_clause = m.group(1)
            push("clause", cur_article, cur_clause, None, m.group(2))
            continue
        m = _RE_POINT.match(line)
        if m and cur_article:  # Điểm hợp lệ khi ở trong một Điều (Khoản có thể không có)
            push("point", cur_article, cur_clause, m.group(1), m.group(2))
            continue
        # dòng wrap → nối vào đơn vị hiện tại
        if cur is not None:
            cur.content = _norm(cur.content + " " + line)

    return clauses
