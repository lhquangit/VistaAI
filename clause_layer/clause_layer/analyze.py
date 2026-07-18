"""G2 lõi — pipeline phát hiện điểm lệch (thông tư mới ↔ nội bộ).

Với mỗi clause thông-tư:
  store.best  → ứng viên nội-bộ (clause_key) qua embedding
  extract_frame 2 phía (LLM, chỉ cho clause được xét — tiết kiệm)
  G1.classify → gap

LLM injectable (`extract_frame`) → test offline. Trả list Gap xếp severity.
"""
from __future__ import annotations

from typing import Callable

from . import gap as G
from .extract import frame as frame_mod
from .extract.clause import Clause
from .store import ClauseStore, clause_embed_text


def analyze(
    new_clauses: list[Clause],
    store: ClauseStore,
    *,
    extract_frame: Callable = frame_mod.extract_frame,
    superseded_docs: frozenset[str] = frozenset(),
    limit: int | None = None,
) -> list[G.Gap]:
    gaps: list[G.Gap] = []
    todo = [c for c in new_clauses if c.content.strip() and c.level != "article"]
    for nc in (todo[:limit] if limit else todo):
        cand = store.best(clause_embed_text(nc))
        new_frame = extract_frame(nc.clause_key, "new_regulation", nc.content)
        if cand and cand.score >= G.TOPIC_MATCH_MIN:
            internal_frame = extract_frame(cand.clause_key, "internal", cand.content)
            score = cand.score
        else:
            internal_frame = None
            score = cand.score if cand else 0.0
        g = G.classify(new_frame, internal_frame, score, set(superseded_docs))
        if g is not None:
            gaps.append(g)
    return sorted(gaps, key=lambda g: (G._SEV_ORDER[g.severity], g.needs_review))
