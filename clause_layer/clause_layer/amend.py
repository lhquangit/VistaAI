"""Amendment orchestrator — apply a "Thông tư sửa đổi, bổ sung" and re-compare.

Flow (SPEC amendment-axis), given the amendment's parent code + provisions:

  1. Find the parent circular in the DB.
       - missing            → BLOCKED "cần nạp Thông tư gốc trước" (never guess).
       - present but the company never adapted its legacy to it → BLOCKED too
         (no adapted baseline to amend on top of).
  2. Extract deltas (AMEND / ADD / REPEAL) from the amendment provisions.
  3. Apply each delta to the parent via versioning (new versions + AMENDS/
     SUPERSEDES, or a new clause for ADD, or REPEALED for REPEAL) — one txn each.
  4. Re-compare ONLY the touched clauses (their new effective text) against the
     current internal legacy → the fresh gap flags = what now needs changing.
  5. Persist the run as an analysis of the amendment document.

The version decision stays in code/SQL (versioning + resolver); the LLM only
reads (delta extraction fallback, provision-frame). Precision-first throughout.
"""
from __future__ import annotations

from datetime import date
from typing import Callable
from uuid import UUID

import psycopg

from . import store_db, versioning
from .analyze import analyze
from .extract import frame as frame_mod
from .extract.amendment import ADD, AMEND, REPEAL, extract_amendments
from .extract.clause import Clause
from .gap import Gap
from .models import Status
from .store import ClauseStore

STATUS_OK = "OK"
STATUS_BLOCKED = "BLOCKED"


# --- target resolution -------------------------------------------------------
def _find_parent_clause_key(
    conn: psycopg.Connection, parent_doc_id: UUID,
    article_no: str | None, clause_no: str | None, point_no: str | None,
) -> str | None:
    row = conn.execute(
        """
        SELECT clause_key FROM clauses
        WHERE original_document_id = %s
          AND article_no = %s
          AND clause_no IS NOT DISTINCT FROM %s
          AND point_no  IS NOT DISTINCT FROM %s
        LIMIT 1
        """,
        (parent_doc_id, article_no, clause_no, point_no),
    ).fetchone()
    return row["clause_key"] if row else None


def _parent_prefix(conn: psycopg.Connection, parent_doc_id: UUID) -> str | None:
    row = conn.execute(
        "SELECT clause_key FROM clauses WHERE original_document_id = %s ORDER BY created_at LIMIT 1",
        (parent_doc_id,),
    ).fetchone()
    if not row:
        return None
    return row["clause_key"].split("-D")[0]  # 'TT10-2024-D3-K1' → 'TT10-2024'


def _new_clause_key(prefix: str, article_no: str, clause_no: str | None, point_no: str | None) -> str:
    key = f"{prefix}-D{article_no.upper()}"
    if clause_no:
        key += f"-K{clause_no}"
    if point_no:
        key += f"-{point_no}"
    return key


def _repeal(conn: psycopg.Connection, clause_key: str, effective_from: date) -> bool:
    """Close the current open version (effective_to + REPEALED). One txn."""
    clause = versioning.get_clause_by_key(conn, clause_key)
    if clause is None:
        return False
    with conn.transaction():
        cur = conn.execute(
            """
            SELECT id FROM clause_versions
            WHERE clause_id = %s AND effective_to IS NULL AND status = %s
            ORDER BY version_no DESC LIMIT 1
            """,
            (clause.id, Status.ACTIVE),
        ).fetchone()
        if cur is None:
            return False
        conn.execute(
            "UPDATE clause_versions SET effective_to = %s, status = %s WHERE id = %s",
            (effective_from, Status.REPEALED, cur["id"]),
        )
    return True


# --- orchestrator ------------------------------------------------------------
def process_amendment(
    conn: psycopg.Connection,
    *,
    parent_code: str,
    amendment_doc_code: str,
    amendment_blocks: list[str],
    internal_store: ClauseStore,
    effective_from: date,
    as_of: date | None = None,
    extract_frame: Callable = frame_mod.extract_frame,
    chat_json: Callable | None = None,
) -> dict:
    as_of = as_of or effective_from
    parent = store_db.get_document_by_code(conn, parent_code)
    if parent is None:
        return {
            "status": STATUS_BLOCKED,
            "reason": f"Chưa nạp Thông tư gốc {parent_code} — cần nạp và đối chiếu bản gốc trước.",
            "missing_parent": parent_code,
        }
    if not store_db.is_company_adapted(conn, parent["id"]):
        return {
            "status": STATUS_BLOCKED,
            "reason": (f"Thông tư gốc {parent_code} đã nạp nhưng nội bộ chưa đối chiếu/áp dụng "
                       f"xong (còn điểm lệch OPEN) — hoàn tất trước khi áp bản sửa đổi."),
            "parent_code": parent_code,
        }

    amend_doc_id = store_db.upsert_document(
        conn, amendment_doc_code, kind=store_db.KIND_CIRCULAR,
        doc_type=store_db.DOCTYPE_AMENDMENT, parent_document_id=parent["id"],
        effective_from=effective_from,
    )

    ops = extract_amendments(amendment_blocks, chat_json=chat_json)
    prefix = _parent_prefix(conn, parent["id"]) or amendment_doc_code
    applied: list[dict] = []
    touched: list[Clause] = []   # amended/added clauses to re-compare (new-reg side)

    for op in ops:
        rec = {"operation": op.operation, "article_no": op.article_no,
               "clause_no": op.clause_no, "point_no": op.point_no,
               "applied": False, "needs_review": op.needs_review, "reason": op.reason}
        if op.needs_review:
            applied.append(rec)
            continue

        if op.operation == AMEND:
            key = _find_parent_clause_key(conn, parent["id"], op.article_no, op.clause_no, op.point_no)
            if key is None:
                rec.update(needs_review=True, reason="Không tìm thấy điều khoản gốc để sửa.")
            else:
                try:
                    nv = versioning.apply_amendment(
                        conn, target_clause_key=key, new_content=op.new_text,
                        effective_from=effective_from, created_by_document_id=amend_doc_id)
                    rec.update(applied=True, target_clause_key=key)
                    touched.append(_op_clause(key, op, nv.content))
                except versioning.VersioningError as exc:
                    rec.update(needs_review=True, reason=f"Không áp được sửa đổi: {exc}")

        elif op.operation == ADD:
            key = _new_clause_key(prefix, op.article_no, op.clause_no, op.point_no)
            if versioning.get_clause_by_key(conn, key) is not None:
                rec.update(needs_review=True, reason=f"Điều khoản {key} đã tồn tại, không bổ sung trùng.")
            else:
                _clause, ver = versioning.create_original(
                    conn, clause_key=key, original_document_id=parent["id"],
                    content=op.new_text, effective_from=effective_from,
                    created_by_document_id=amend_doc_id, article_no=op.article_no,
                    clause_no=op.clause_no, point_no=op.point_no)
                rec.update(applied=True, target_clause_key=key)
                touched.append(_op_clause(key, op, ver.content))

        elif op.operation == REPEAL:
            key = _find_parent_clause_key(conn, parent["id"], op.article_no, op.clause_no, op.point_no)
            if key and _repeal(conn, key, effective_from):
                rec.update(applied=True, target_clause_key=key)  # repealed → no re-compare
            else:
                rec.update(needs_review=True, reason="Không tìm thấy điều khoản để bãi bỏ.")

        applied.append(rec)

    # Re-compare ONLY the touched clauses against the current internal legacy.
    # conn is NOT passed: internal legacy lives in the in-memory store (baseline =
    # current internal state), so the resolver override doesn't apply here.
    gaps: list[Gap] = analyze(touched, internal_store, extract_frame=extract_frame,
                              as_of=as_of) if touched else []

    summary = {"total": len(gaps),
               "HIGH": sum(g.severity == "HIGH" for g in gaps),
               "MEDIUM": sum(g.severity == "MEDIUM" for g in gaps),
               "LOW": sum(g.severity == "LOW" for g in gaps)}
    analysis_id = store_db.insert_analysis(conn, amend_doc_id, as_of, summary, gaps=gaps)

    return {
        "status": STATUS_OK,
        "parent_code": parent_code,
        "amendment_doc_code": amendment_doc_code,
        "analysis_id": analysis_id,
        "operations": applied,
        "touched_clause_keys": [c.clause_key for c in touched],
        "summary": summary,
        "gaps": gaps,
    }


def _op_clause(clause_key: str, op, content: str) -> Clause:
    """Build a new-regulation-side Clause from an applied op's effective content."""
    level = "point" if op.point_no else "clause" if op.clause_no else "article"
    return Clause(
        clause_key=clause_key, doc_slug="amended", article_no=op.article_no,
        clause_no=op.clause_no, point_no=op.point_no, content=content,
        parent_key=None, level=level,
    )
