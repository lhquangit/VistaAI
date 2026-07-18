"""Wiring test: analyze() lets the Effective Version Resolver decide which
internal evidence is in force before the Gap Classifier compares.

Fully offline — resolver + LLM injected, no psycopg / no DB / no API key.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from clause_layer.analyze import analyze
from clause_layer.extract.clause import Clause
from clause_layer.frames import ProvisionFrame
from clause_layer.store import Candidate


# --- fakes -------------------------------------------------------------------
@dataclass
class _FakeVersion:
    content: str


@dataclass
class _FakeResolution:
    outcome: str
    clause_id: object | None = None
    version: _FakeVersion | None = None
    message: str = ""


class _FakeStore:
    """Returns a fixed candidate regardless of query."""

    def __init__(self, cand: Candidate | None):
        self._cand = cand

    def best(self, _query: str) -> Candidate | None:
        return self._cand


def _new_clause(content: str) -> Clause:
    return Clause(
        clause_key="TT15-2026-D3-K1",
        doc_slug="tt15-2026",
        article_no="3",
        clause_no="1",
        point_no=None,
        content=content,
        parent_key="TT15-2026-D3",
        level="clause",
    )


# extract_frame keyed on side + content so we can prove WHICH text was compared.
def _frame_factory(new_value: float, internal_value_by_content: dict[str, float]):
    def extract_frame(clause_key: str, side: str, content: str) -> ProvisionFrame:
        if side == "new_regulation":
            val = new_value
        else:
            val = internal_value_by_content[content]
        return ProvisionFrame(
            clause_key=clause_key, side=side, subject="tiền gửi",
            obligation="kỳ hạn tối thiểu", constraint_type="TIMEFRAME",
            value=val, unit="ngày", direction="min", raw_text=content,
        )

    return extract_frame


CAND = Candidate(clause_key="SHB-QD-D8-K2", content="stale text: tối thiểu 30 ngày", score=0.9)
SENTINEL_CONN = object()


def test_conn_none_uses_in_memory_candidate():
    """Demo path: no conn → candidate content is compared as-is (unchanged behavior)."""
    extract = _frame_factory(30, {"stale text: tối thiểu 30 ngày": 30})
    gaps = analyze([_new_clause("tối thiểu 30 ngày")], _FakeStore(CAND),
                   extract_frame=extract)
    assert gaps == []  # 30 == 30 → no gap


def test_found_uses_effective_version_text():
    """conn present + FOUND → the EFFECTIVE version's text feeds the classifier,
    not the (stale) in-memory candidate. Effective says 60 → contradiction with new 30."""
    extract = _frame_factory(30, {
        "stale text: tối thiểu 30 ngày": 30,          # candidate (must NOT be used)
        "effective: tối thiểu 60 ngày": 60,            # resolved version (must be used)
    })
    resolve = lambda conn, key, as_of: _FakeResolution(
        outcome="FOUND", clause_id="x", version=_FakeVersion("effective: tối thiểu 60 ngày"))
    gaps = analyze([_new_clause("tối thiểu 30 ngày")], _FakeStore(CAND),
                   extract_frame=extract, conn=SENTINEL_CONN, resolve=resolve)
    assert len(gaps) == 1
    assert gaps[0].gap_type == "CONTRADICTION"


def test_superseded_candidate_excluded_becomes_missing():
    """Clause exists in DB but no effective version now (superseded/pending) →
    candidate is excluded → the new-reg requirement shows up as MISSING."""
    extract = _frame_factory(30, {"stale text: tối thiểu 30 ngày": 30})
    resolve = lambda conn, key, as_of: _FakeResolution(
        outcome="NOT_FOUND", clause_id="x", message="hết hiệu lực tại as_of")
    gaps = analyze([_new_clause("tối thiểu 30 ngày")], _FakeStore(CAND),
                   extract_frame=extract, conn=SENTINEL_CONN, resolve=resolve)
    assert len(gaps) == 1
    assert gaps[0].gap_type == "MISSING"
    assert gaps[0].internal_clause_key is None


def test_unknown_key_falls_back_to_candidate():
    """clause_key not in DB (clause_id None) → fall back to in-memory candidate."""
    extract = _frame_factory(30, {"stale text: tối thiểu 30 ngày": 30})
    resolve = lambda conn, key, as_of: _FakeResolution(outcome="NOT_FOUND", clause_id=None)
    gaps = analyze([_new_clause("tối thiểu 30 ngày")], _FakeStore(CAND),
                   extract_frame=extract, conn=SENTINEL_CONN, resolve=resolve)
    assert gaps == []  # candidate 30 == new 30 → no gap, same as demo path


def test_conflict_flags_needs_review():
    """CONFLICT → keep candidate but mark needs_review + annotate reason."""
    extract = _frame_factory(60, {"stale text: tối thiểu 30 ngày": 30})  # 60 vs 30 → contradiction
    resolve = lambda conn, key, as_of: _FakeResolution(
        outcome="CONFLICT", clause_id="x", message="2 phiên bản cùng hiệu lực")
    gaps = analyze([_new_clause("tối thiểu 60 ngày")], _FakeStore(CAND),
                   extract_frame=extract, conn=SENTINEL_CONN, resolve=resolve)
    assert len(gaps) == 1
    assert gaps[0].needs_review is True
    assert "resolver" in gaps[0].reason
