"""T6 — Effective Version Resolver (TOPIC.md §11.1, AC-03).

Covers >=5 time points plus SUPERSEDED-in-past, PENDING/INVALID/CANCELLED
exclusion, the strict effective_to boundary, and VERSION_CONFLICT.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest

from clause_layer.models import ChangeType, Status
from clause_layer.resolver import (
    VersionConflict,
    resolve_effective,
    resolve_effective_by_key,
)


def _new_clause(db, key: str | None = None) -> UUID:
    key = key or f"TT-{uuid4().hex[:8]}"
    row = db.execute(
        "INSERT INTO clauses (clause_key, original_document_id) VALUES (%s, %s) RETURNING id",
        (key, uuid4()),
    ).fetchone()
    return row["id"]


def _add_version(
    db,
    clause_id: UUID,
    version_no: int,
    content: str,
    effective_from: date,
    effective_to: date | None,
    status: str,
) -> UUID:
    row = db.execute(
        """
        INSERT INTO clause_versions
            (clause_id, version_no, content, effective_from, effective_to,
             status, change_type, created_by_document_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """,
        (clause_id, version_no, content, effective_from, effective_to,
         status, ChangeType.ORIGINAL, uuid4()),
    ).fetchone()
    return row["id"]


def _amended_clause(db) -> UUID:
    """v1 5-ngay 2024-01-01→2026-07-01 SUPERSEDED, v2 3-ngay 2026-07-01→NULL ACTIVE."""
    cid = _new_clause(db)
    _add_version(db, cid, 1, "5 ngay", date(2024, 1, 1), date(2026, 7, 1), Status.SUPERSEDED)
    _add_version(db, cid, 2, "3 ngay", date(2026, 7, 1), None, Status.ACTIVE)
    return cid


@pytest.mark.parametrize(
    "as_of, expected",
    [
        (date(2023, 6, 1), None),      # before v1 → nothing
        (date(2024, 1, 1), "5 ngay"),  # exactly v1 start (inclusive lower bound)
        (date(2025, 1, 1), "5 ngay"),  # mid v1 — SUPERSEDED still valid in the past
        (date(2026, 6, 30), "5 ngay"), # last day of v1
        (date(2026, 7, 1), "3 ngay"),  # cutover: v1 excluded (strict <), v2 starts
        (date(2027, 1, 1), "3 ngay"),  # in v2
    ],
)
def test_resolve_time_points(db, as_of, expected):
    cid = _amended_clause(db)
    v = resolve_effective(db, cid, as_of)
    if expected is None:
        assert v is None
    else:
        assert v is not None and v.content == expected


def test_superseded_past_still_valid(db):
    cid = _amended_clause(db)
    v = resolve_effective(db, cid, date(2025, 1, 1))
    assert v.status == Status.SUPERSEDED and v.content == "5 ngay"


def test_pending_excluded(db):
    cid = _new_clause(db)
    _add_version(db, cid, 1, "active", date(2024, 1, 1), None, Status.ACTIVE)
    _add_version(db, cid, 2, "pending", date(2024, 1, 1), None, Status.PENDING)
    v = resolve_effective(db, cid, date(2025, 1, 1))
    assert v.content == "active"  # PENDING ignored, no conflict


def test_invalid_and_cancelled_excluded(db):
    cid = _new_clause(db)
    _add_version(db, cid, 1, "invalid", date(2024, 1, 1), None, Status.INVALID)
    _add_version(db, cid, 2, "cancelled", date(2024, 1, 1), None, Status.CANCELLED)
    assert resolve_effective(db, cid, date(2025, 1, 1)) is None


def test_pending_not_chosen_before_effective_from(db):
    cid = _new_clause(db)
    _add_version(db, cid, 1, "future", date(2030, 1, 1), None, Status.PENDING)
    assert resolve_effective(db, cid, date(2026, 1, 1)) is None


def test_version_conflict_raises_not_autopicks(db):
    cid = _new_clause(db)
    _add_version(db, cid, 1, "A", date(2024, 1, 1), None, Status.ACTIVE)
    _add_version(db, cid, 2, "B", date(2025, 1, 1), None, Status.ACTIVE)
    with pytest.raises(VersionConflict) as ei:
        resolve_effective(db, cid, date(2026, 1, 1))
    assert len(ei.value.versions) == 2


def test_resolve_by_key(db):
    cid = _new_clause(db, key="TT10-2024-D8-K2-RESOLVE")
    _add_version(db, cid, 1, "x", date(2024, 1, 1), None, Status.ACTIVE)
    v = resolve_effective_by_key(db, "TT10-2024-D8-K2-RESOLVE", date(2025, 1, 1))
    assert v is not None and v.content == "x"
    assert resolve_effective_by_key(db, "NO-SUCH-KEY", date(2025, 1, 1)) is None
