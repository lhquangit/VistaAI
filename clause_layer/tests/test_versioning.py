"""T5 — AMEND versioning transaction (TOPIC.md §10.2)."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest

from clause_layer.models import ChangeType, RelationType, Status
from clause_layer.versioning import (
    ClauseNotFound,
    InvalidAmendment,
    NoActiveVersion,
    apply_amendment,
    create_original,
    get_clause_by_key,
)

KEY = "TT10-2024-D8-K2"


def _seed_original(db):
    """Version 1: '5 ngày', effective 2024-01-01, ACTIVE (matches §10.1)."""
    doc = uuid4()
    clause, v1 = create_original(
        db,
        clause_key=KEY,
        original_document_id=doc,
        content="Ho so doanh nghiep duoc xu ly trong 5 ngay.",
        effective_from=date(2024, 1, 1),
        created_by_document_id=doc,
        article_no="8",
        clause_no="2",
    )
    return clause, v1


def _versions(db, clause_id):
    rows = db.execute(
        "SELECT * FROM clause_versions WHERE clause_id=%s ORDER BY version_no",
        (clause_id,),
    ).fetchall()
    return rows


def test_amend_matches_topic_table(db):
    clause, v1 = _seed_original(db)
    doc2 = uuid4()

    v2 = apply_amendment(
        db,
        target_clause_key=KEY,
        new_content="Ho so doanh nghiep duoc xu ly trong 3 ngay.",
        effective_from=date(2026, 7, 1),
        created_by_document_id=doc2,
    )

    rows = _versions(db, clause.id)
    assert len(rows) == 2

    # Version 1 → closed + SUPERSEDED (§10.2 table row 1)
    r1 = rows[0]
    assert r1["version_no"] == 1
    assert r1["effective_from"] == date(2024, 1, 1)
    assert r1["effective_to"] == date(2026, 7, 1)
    assert r1["status"] == Status.SUPERSEDED
    assert "5 ngay" in r1["content"]

    # Version 2 → new ACTIVE, open-ended (§10.2 table row 2)
    r2 = rows[1]
    assert r2["version_no"] == 2
    assert r2["effective_from"] == date(2026, 7, 1)
    assert r2["effective_to"] is None
    assert r2["status"] == Status.ACTIVE
    assert r2["change_type"] == ChangeType.AMENDED
    assert r2["previous_version_id"] == v1.id
    assert "3 ngay" in r2["content"]
    assert v2.id == r2["id"]


def test_amend_writes_relations(db):
    clause, _ = _seed_original(db)
    v2 = apply_amendment(
        db,
        target_clause_key=KEY,
        new_content="3 ngay",
        effective_from=date(2026, 7, 1),
        created_by_document_id=uuid4(),
    )
    rels = db.execute(
        "SELECT relation_type FROM clause_relations WHERE source_clause_version_id=%s AND target_clause_id=%s",
        (v2.id, clause.id),
    ).fetchall()
    types = {r["relation_type"] for r in rels}
    assert types == {RelationType.AMENDS, RelationType.SUPERSEDES}


def test_amend_missing_clause_raises(db):
    with pytest.raises(ClauseNotFound):
        apply_amendment(
            db,
            target_clause_key="DOES-NOT-EXIST",
            new_content="x",
            effective_from=date(2026, 1, 1),
            created_by_document_id=uuid4(),
        )


def test_amend_effective_from_not_after_current_raises(db):
    _seed_original(db)  # effective_from 2024-01-01
    with pytest.raises(InvalidAmendment):
        apply_amendment(
            db,
            target_clause_key=KEY,
            new_content="x",
            effective_from=date(2024, 1, 1),  # equal → invalid
            created_by_document_id=uuid4(),
        )


def test_amend_no_active_version_raises(db):
    # Create a clause whose only version is PENDING (not ACTIVE/open).
    doc = uuid4()
    create_original(
        db,
        clause_key=KEY,
        original_document_id=doc,
        content="future",
        effective_from=date(2030, 1, 1),
        created_by_document_id=doc,
        status=Status.PENDING,
    )
    with pytest.raises(NoActiveVersion):
        apply_amendment(
            db,
            target_clause_key=KEY,
            new_content="x",
            effective_from=date(2031, 1, 1),
            created_by_document_id=uuid4(),
        )


def test_amend_rolls_back_on_error(db):
    """A failure late in the transaction must undo the supersede + new version."""
    clause, v1 = _seed_original(db)
    with pytest.raises(Exception):
        apply_amendment(
            db,
            target_clause_key=KEY,
            new_content="3 ngay",
            effective_from=date(2026, 7, 1),
            created_by_document_id=uuid4(),
            relation_types=("BOGUS_REL",),  # violates CHECK → whole txn rolls back
        )

    # v1 untouched, no v2 created.
    rows = _versions(db, clause.id)
    assert len(rows) == 1
    assert rows[0]["status"] == Status.ACTIVE
    assert rows[0]["effective_to"] is None
    assert get_clause_by_key(db, KEY).id == clause.id
