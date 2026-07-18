"""Persist-circular tests (DB) — clauses + version-1 rows, parent links, idempotency."""
from __future__ import annotations

from datetime import date

import pytest

from clause_layer import circular
from clause_layer import db as dbmod
from clause_layer import versioning
from clause_layer.extract.clause import Clause


@pytest.fixture(scope="module", autouse=True)
def _migrated():
    dbmod.migrate()


def _clauses() -> list[Clause]:
    # article → clause → point (document order: parents first).
    return [
        Clause(clause_key="TT10-2024-D3", doc_slug="tt10-2024", article_no="3",
               clause_no=None, point_no=None, content="Lãi suất rút trước hạn",
               parent_key=None, level="article"),
        Clause(clause_key="TT10-2024-D3-K1", doc_slug="tt10-2024", article_no="3",
               clause_no="1", point_no=None, content="Lãi suất tối đa 0,5%/năm.",
               parent_key="TT10-2024-D3", level="clause"),
        Clause(clause_key="TT10-2024-D3-K1-A", doc_slug="tt10-2024", article_no="3",
               clause_no="1", point_no="A", content="áp dụng cho KHTC.",
               parent_key="TT10-2024-D3-K1", level="point"),
    ]


def test_persist_creates_document_clauses_and_versions(db):
    rep = circular.persist_circular(db, "10/2024/TT-NHNN", _clauses(),
                                    title="TT gốc", effective_from=date(2024, 6, 1))
    assert rep["clauses_created"] == ["TT10-2024-D3", "TT10-2024-D3-K1", "TT10-2024-D3-K1-A"]

    # each clause has an ACTIVE version-1
    for key in rep["clauses_created"]:
        clause = versioning.get_clause_by_key(db, key)
        assert clause is not None
        row = db.execute(
            "SELECT version_no, status, change_type FROM clause_versions WHERE clause_id = %s",
            (clause.id,),
        ).fetchone()
        assert (row["version_no"], row["status"], row["change_type"]) == (1, "ACTIVE", "ORIGINAL")


def test_parent_links_are_wired(db):
    circular.persist_circular(db, "10/2024/TT-NHNN", _clauses(),
                              effective_from=date(2024, 6, 1))
    point = versioning.get_clause_by_key(db, "TT10-2024-D3-K1-A")
    clause = versioning.get_clause_by_key(db, "TT10-2024-D3-K1")
    assert point.parent_clause_id == clause.id


def test_reingest_is_idempotent(db):
    circular.persist_circular(db, "10/2024/TT-NHNN", _clauses(), effective_from=date(2024, 6, 1))
    rep2 = circular.persist_circular(db, "10/2024/TT-NHNN", _clauses(), effective_from=date(2024, 6, 1))
    assert rep2["clauses_created"] == []
    assert set(rep2["clauses_skipped"]) == {"TT10-2024-D3", "TT10-2024-D3-K1", "TT10-2024-D3-K1-A"}


def test_document_marked_circular(db):
    circular.persist_circular(db, "10/2024/TT-NHNN", _clauses(), effective_from=date(2024, 6, 1))
    from clause_layer import store_db
    doc = store_db.get_document_by_code(db, "10/2024/TT-NHNN")
    assert doc["kind"] == "CIRCULAR"
    assert doc["doc_type"] == "REGULAR"
