"""Amendment orchestrator tests (DB) — guards, apply, re-compare, persistence."""
from __future__ import annotations

from datetime import date

import pytest

from clause_layer import amend, circular
from clause_layer import db as dbmod
from clause_layer import store_db, versioning
from clause_layer.extract.clause import Clause
from clause_layer.frames import ProvisionFrame
from clause_layer.store import ClauseStore


@pytest.fixture(scope="module", autouse=True)
def _migrated():
    dbmod.migrate()


PARENT = "10/2024/TT-NHNN"
AMEND_DOC = "20/2026/TT-NHNN"
EFF_PARENT = date(2024, 6, 1)
EFF_AMEND = date(2026, 1, 1)


def _parent_clauses() -> list[Clause]:
    return [
        Clause(clause_key="TT10-2024-D3", doc_slug="tt10-2024", article_no="3",
               clause_no=None, point_no=None, content="Lãi suất rút trước hạn",
               parent_key=None, level="article"),
        Clause(clause_key="TT10-2024-D3-K1", doc_slug="tt10-2024", article_no="3",
               clause_no="1", point_no=None, content="Lãi suất tối đa 0,5%/năm.",
               parent_key="TT10-2024-D3", level="clause"),
    ]


def _fake_embed(texts):
    return [[1.0, 0.0] for _ in texts]  # everything cosine-1 → forces a candidate match


def _internal_store() -> ClauseStore:
    store = ClauseStore(embed_fn=_fake_embed)
    store.index([Clause(clause_key="SHB-D5-K1", doc_slug="shb", article_no="5",
                        clause_no="1", point_no=None,
                        content="Lãi suất rút trước hạn 0,5%/năm.",
                        parent_key=None, level="clause")])
    return store


def _frame(clause_key, side, text):
    # new-reg (amended) says 0,2% ; internal legacy says 0,5% → contradiction.
    val = 0.2 if side == "new_regulation" else 0.5
    return ProvisionFrame(clause_key=clause_key, side=side, subject="tiền gửi",
                          obligation="lãi suất rút trước hạn", constraint_type="RATE",
                          value=val, unit="%", direction="max", raw_text=text)


def _mark_adapted(db, doc_id):
    # a stored analysis with no OPEN gaps = company adapted to the parent circular
    store_db.insert_analysis(db, doc_id, EFF_PARENT, {"total": 0}, gaps=[])


# --- guards ------------------------------------------------------------------
def test_blocked_when_parent_missing(db):
    res = amend.process_amendment(
        db, parent_code="99/2099/TT-NHNN", amendment_doc_code=AMEND_DOC,
        amendment_blocks=["Sửa đổi Khoản 1 Điều 3 như sau: x."],
        internal_store=ClauseStore(), effective_from=EFF_AMEND)
    assert res["status"] == "BLOCKED"
    assert res["missing_parent"] == "99/2099/TT-NHNN"


def test_blocked_when_parent_not_adapted(db):
    rep = circular.persist_circular(db, PARENT, _parent_clauses(), effective_from=EFF_PARENT)
    # leave an OPEN gap → not adapted
    store_db.insert_analysis(
        db, rep["document_id"], EFF_PARENT, {},
        gaps=[amend_gap := _open_gap()])
    res = amend.process_amendment(
        db, parent_code=PARENT, amendment_doc_code=AMEND_DOC,
        amendment_blocks=["Sửa đổi Khoản 1 Điều 3 như sau: x."],
        internal_store=ClauseStore(), effective_from=EFF_AMEND)
    assert res["status"] == "BLOCKED"
    assert "chưa đối chiếu" in res["reason"]


# --- happy path --------------------------------------------------------------
def test_amend_applies_and_recompares(db):
    rep = circular.persist_circular(db, PARENT, _parent_clauses(), effective_from=EFF_PARENT)
    _mark_adapted(db, rep["document_id"])

    res = amend.process_amendment(
        db, parent_code=PARENT, amendment_doc_code=AMEND_DOC,
        amendment_blocks=["Sửa đổi Khoản 1 Điều 3 như sau: Lãi suất rút trước hạn tối đa 0,2%/năm."],
        internal_store=_internal_store(), effective_from=EFF_AMEND,
        extract_frame=_frame)

    assert res["status"] == "OK"
    assert res["touched_clause_keys"] == ["TT10-2024-D3-K1"]
    # parent clause now has a v2 ACTIVE (amendment applied)
    clause = versioning.get_clause_by_key(db, "TT10-2024-D3-K1")
    v2 = db.execute(
        "SELECT content, status FROM clause_versions WHERE clause_id=%s AND version_no=2",
        (clause.id,)).fetchone()
    assert v2["status"] == "ACTIVE" and "0,2%" in v2["content"]
    # re-compare surfaced a contradiction, and it was persisted
    assert res["summary"]["total"] == 1
    assert res["gaps"][0].gap_type == "CONTRADICTION"
    stored = db.execute("SELECT COUNT(*) AS n FROM clause_analyses WHERE document_id=%s",
                        (res_amend_doc_id(db),)).fetchone()
    assert stored["n"] >= 1


def test_add_creates_new_clause(db):
    rep = circular.persist_circular(db, PARENT, _parent_clauses(), effective_from=EFF_PARENT)
    _mark_adapted(db, rep["document_id"])
    res = amend.process_amendment(
        db, parent_code=PARENT, amendment_doc_code=AMEND_DOC,
        amendment_blocks=["Bổ sung Điều 7a như sau: Quy định mới về xác thực hai lớp."],
        internal_store=_internal_store(), effective_from=EFF_AMEND, extract_frame=_frame)
    assert res["status"] == "OK"
    assert any(op["applied"] and op["operation"] == "ADD" for op in res["operations"])
    new_key = res["touched_clause_keys"][0]
    assert versioning.get_clause_by_key(db, new_key) is not None


def test_amend_target_not_found_flags_review(db):
    rep = circular.persist_circular(db, PARENT, _parent_clauses(), effective_from=EFF_PARENT)
    _mark_adapted(db, rep["document_id"])
    res = amend.process_amendment(
        db, parent_code=PARENT, amendment_doc_code=AMEND_DOC,
        amendment_blocks=["Sửa đổi Khoản 9 Điều 99 như sau: nội dung."],  # no such clause
        internal_store=_internal_store(), effective_from=EFF_AMEND, extract_frame=_frame)
    assert res["status"] == "OK"
    assert res["touched_clause_keys"] == []
    assert res["operations"][0]["needs_review"] is True


# --- helpers -----------------------------------------------------------------
def _open_gap():
    from clause_layer.gap import Gap
    return Gap(gap_id="g1", gap_type="MISSING", severity="MEDIUM",
               new_reg_clause_key="TT20-2026-D1", internal_clause_key=None,
               new_value=None, internal_value=None, reason="x", status="OPEN")


def res_amend_doc_id(db):
    return store_db.get_document_by_code(db, AMEND_DOC)["id"]
