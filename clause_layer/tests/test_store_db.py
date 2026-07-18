"""DB store tests (migration 002) — run against the shared pgvector.

The `db` fixture (conftest) wraps each test in a rollback txn, so inserts never
persist. A module-scoped fixture applies migrations once (idempotent).
"""
from __future__ import annotations

from datetime import date

import pytest

from clause_layer import db as dbmod
from clause_layer import store_db as S
from clause_layer.gap import Gap


@pytest.fixture(scope="module", autouse=True)
def _migrated():
    dbmod.migrate()  # idempotent (CREATE TABLE IF NOT EXISTS)


def _gap(gid: str, status: str = "OPEN") -> Gap:
    return Gap(
        gap_id=gid, gap_type="CONTRADICTION", severity="HIGH",
        new_reg_clause_key="TT20-2026-D1-K1", internal_clause_key="SHB-D3-K2",
        new_value="0,2%", internal_value="0,5%", reason="lệch lãi suất",
        status=status,
    )


def test_upsert_document_is_idempotent_by_code(db):
    id1 = S.upsert_document(db, "10/2024/TT-NHNN", title="TT gốc", kind=S.KIND_CIRCULAR)
    id2 = S.upsert_document(db, "10/2024/TT-NHNN", title="TT gốc (v2)")
    assert id1 == id2
    doc = S.get_document_by_code(db, "10/2024/TT-NHNN")
    assert doc["title"] == "TT gốc (v2)"  # metadata refreshed, id stable


def test_amendment_links_to_parent(db):
    parent = S.upsert_document(db, "10/2024/TT-NHNN", kind=S.KIND_CIRCULAR)
    child = S.upsert_document(db, "20/2026/TT-NHNN", kind=S.KIND_CIRCULAR,
                              doc_type=S.DOCTYPE_AMENDMENT, parent_document_id=parent)
    row = S.get_document_by_code(db, "20/2026/TT-NHNN")
    assert row["parent_document_id"] == parent
    assert row["doc_type"] == "AMENDMENT"
    assert child == row["id"]


def test_insert_analysis_and_gap_counts(db):
    doc = S.upsert_document(db, "10/2024/TT-NHNN")
    aid = S.insert_analysis(db, doc, date(2026, 1, 1), {"total": 2},
                            gaps=[_gap("g1"), _gap("g2", status="RESOLVED")])
    counts = S.gap_status_counts(db, aid)
    assert counts == {"OPEN": 1, "RESOLVED": 1, "NEW": 0}


def test_not_adapted_when_no_analysis(db):
    doc = S.upsert_document(db, "99/2099/TT-NHNN")
    assert S.is_company_adapted(db, doc) is False


def test_not_adapted_when_open_gaps_remain(db):
    doc = S.upsert_document(db, "10/2024/TT-NHNN")
    S.insert_analysis(db, doc, date(2026, 1, 1), {}, gaps=[_gap("g1", status="OPEN")])
    assert S.is_company_adapted(db, doc) is False


def test_adapted_when_all_gaps_resolved(db):
    doc = S.upsert_document(db, "10/2024/TT-NHNN")
    S.insert_analysis(db, doc, date(2026, 1, 1), {},
                      gaps=[_gap("g1", status="RESOLVED"), _gap("g2", status="RESOLVED")])
    assert S.is_company_adapted(db, doc) is True


def test_adapted_when_analysis_has_no_gaps(db):
    doc = S.upsert_document(db, "10/2024/TT-NHNN")
    S.insert_analysis(db, doc, date(2026, 1, 1), {"total": 0}, gaps=[])
    assert S.is_company_adapted(db, doc) is True


def test_latest_analysis_wins(db):
    doc = S.upsert_document(db, "10/2024/TT-NHNN")
    S.insert_analysis(db, doc, date(2026, 1, 1), {}, gaps=[_gap("g1", status="OPEN")])
    S.insert_analysis(db, doc, date(2026, 2, 1), {}, gaps=[_gap("g1", status="RESOLVED")])
    # latest run has everything resolved → adapted
    assert S.is_company_adapted(db, doc) is True
