"""G2 lõi — pipeline phát hiện điểm lệch (thông tư mới ↔ nội bộ).

Với mỗi clause thông-tư:
  store.best  → ứng viên nội-bộ (clause_key) qua embedding
  Effective Version Resolver → lấy VĂN BẢN phiên bản đang hiệu lực của ứng viên
  extract_frame 2 phía (LLM, chỉ cho clause được xét — tiết kiệm)
  G1.classify → gap

Ranh giới trách nhiệm (CLAUDE.md): việc chọn phiên bản hiệu lực là của CODE/SQL
(`resolver`), không phải LLM. Ở đây resolver quyết định bằng chứng nội-bộ nào *có
hiệu lực* trước khi đưa vào so sánh.

Suy biến mềm: không truyền `conn` (demo/mock, chưa nạp DB) → dùng thẳng nội dung
ứng viên trong bộ nhớ như trước. Có `conn` → resolver quyết định:
  - FOUND     → dùng văn bản phiên bản đang hiệu lực
  - hết hiệu lực (SUPERSEDED/PENDING/NOT_FOUND nhưng clause CÓ trong DB)
              → loại ứng viên → thành MISSING (superseded-exclusion)
  - CONFLICT  → giữ ứng viên nhưng gắn cờ needs_review
  - clause_key lạ (không có trong DB) → fallback nội dung trong bộ nhớ

LLM injectable (`extract_frame`) + resolver injectable (`resolve`) → test offline.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from . import gap as G
from .extract import frame as frame_mod
from .extract.clause import Clause
from .store import ClauseStore, clause_embed_text


def _effective_internal(
    conn: Any | None,
    clause_key: str,
    cand_content: str,
    as_of: date,
    resolve: Callable | None,
) -> tuple[str | None, str]:
    """Trả (nội-dung-nội-bộ-hiệu-lực | None, ghi-chú-cảnh-báo).

    ``None`` = ứng viên không còn hiệu lực → tầng gọi coi như MISSING.
    Import resolver trễ để module vẫn nạp được khi chưa cài psycopg (demo offline).
    """
    if conn is None:
        return cand_content, ""  # demo/mock: dùng ứng viên trong bộ nhớ
    fn = resolve
    if fn is None:  # import trễ: chỉ cần psycopg khi thật sự query DB
        from . import resolver as R

        fn = R.resolve_result_by_key
    res = fn(conn, clause_key, as_of)
    # So bằng chuỗi (Outcome.* là hằng chuỗi) để không phải import resolver khi resolve được inject.
    if res.outcome == "FOUND" and res.version is not None:
        return res.version.content, ""          # phiên bản đang hiệu lực thắng
    if res.clause_id is None:
        return cand_content, ""                  # clause_key không có trong DB → fallback
    if res.outcome == "CONFLICT":
        return cand_content, res.message         # mập mờ → giữ lại, gắn cờ rà
    return None, res.message                      # có trong DB nhưng hết hiệu lực → loại


def analyze(
    new_clauses: list[Clause],
    store: ClauseStore,
    *,
    extract_frame: Callable = frame_mod.extract_frame,
    superseded_docs: frozenset[str] = frozenset(),
    limit: int | None = None,
    conn: Any | None = None,
    as_of: date | None = None,
    resolve: Callable | None = None,
) -> list[G.Gap]:
    as_of = as_of or date.today()
    gaps: list[G.Gap] = []
    todo = [c for c in new_clauses if c.content.strip() and c.level != "article"]
    for nc in (todo[:limit] if limit else todo):
        cand = store.best(clause_embed_text(nc))
        new_frame = extract_frame(nc.clause_key, "new_regulation", nc.content)

        warn = ""
        if cand and cand.score >= G.TOPIC_MATCH_MIN:
            internal_content, warn = _effective_internal(
                conn, cand.clause_key, cand.content, as_of, resolve
            )
        else:
            internal_content = None

        if cand and cand.score >= G.TOPIC_MATCH_MIN and internal_content is not None:
            internal_frame = extract_frame(cand.clause_key, "internal", internal_content)
            score = cand.score
        else:
            internal_frame = None
            score = 0.0  # không có bằng chứng nội-bộ hiệu lực → nhánh MISSING

        g = G.classify(new_frame, internal_frame, score, set(superseded_docs))
        if g is not None:
            if warn:
                g.needs_review = True
                g.reason = f"{g.reason} [resolver: {warn}]"
            gaps.append(g)
    return sorted(gaps, key=lambda g: (G._SEV_ORDER[g.severity], g.needs_review))
