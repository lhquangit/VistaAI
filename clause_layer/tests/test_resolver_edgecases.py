"""T17 — resolver abnormal cases (TOPIC.md §11.3).

Non-throwing ``resolve_result`` classifies: FOUND / CONFLICT / PENDING / NOT_FOUND,
so the answer layer can render a clear message instead of catching exceptions.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

from clause_layer.models import ChangeType, Status
from clause_layer.resolver import (
    Outcome,
    resolve_result,
    resolve_result_by_key,
)


def _new_clause(db, key: str | None = None) -> UUID:
    row = db.execute(
        "INSERT INTO clauses (clause_key, original_document_id) VALUES (%s, %s) RETURNING id",
        (key or f"TT-{uuid4().hex[:8]}", uuid4()),
    ).fetchone()
    return row["id"]


def _add(db, cid, no, content, eff_from, eff_to, status):
    db.execute(
        """INSERT INTO clause_versions
           (clause_id, version_no, content, effective_from, effective_to,
            status, change_type, created_by_document_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (cid, no, content, eff_from, eff_to, status, ChangeType.ORIGINAL, uuid4()),
    )


def test_found(db):
    cid = _new_clause(db)
    _add(db, cid, 1, "x", date(2024, 1, 1), None, Status.ACTIVE)
    r = resolve_result(db, cid, date(2025, 1, 1))
    assert r.outcome == Outcome.FOUND
    assert r.version is not None and r.version.content == "x"


def test_conflict(db):
    cid = _new_clause(db)
    _add(db, cid, 1, "A", date(2024, 1, 1), None, Status.ACTIVE)
    _add(db, cid, 2, "B", date(2025, 1, 1), None, Status.ACTIVE)
    r = resolve_result(db, cid, date(2026, 1, 1))
    assert r.outcome == Outcome.CONFLICT
    assert len(r.candidates) == 2
    assert "VERSION_CONFLICT" in r.message


def test_pending_future_issued_not_yet_effective(db):
    cid = _new_clause(db)
    _add(db, cid, 1, "future", date(2030, 1, 1), None, Status.PENDING)
    r = resolve_result(db, cid, date(2026, 1, 1))
    assert r.outcome == Outcome.PENDING
    assert "chưa có hiệu lực" in r.message


def test_not_found_nothing_applicable(db):
    cid = _new_clause(db)
    _add(db, cid, 1, "past", date(2020, 1, 1), date(2021, 1, 1), Status.SUPERSEDED)
    r = resolve_result(db, cid, date(2026, 1, 1))
    assert r.outcome == Outcome.NOT_FOUND
    assert "Không tìm thấy" in r.message


def test_by_key_unknown_clause(db):
    r = resolve_result_by_key(db, "NO-SUCH-KEY", date(2026, 1, 1))
    assert r.outcome == Outcome.NOT_FOUND
    assert r.clause_key == "NO-SUCH-KEY"


def test_by_key_found_sets_key(db):
    _new_clause(db, key="TT-EDGE-1")
    cid = db.execute("SELECT id FROM clauses WHERE clause_key='TT-EDGE-1'").fetchone()["id"]
    _add(db, cid, 1, "y", date(2024, 1, 1), None, Status.ACTIVE)
    r = resolve_result_by_key(db, "TT-EDGE-1", date(2025, 1, 1))
    assert r.outcome == Outcome.FOUND and r.clause_key == "TT-EDGE-1"
