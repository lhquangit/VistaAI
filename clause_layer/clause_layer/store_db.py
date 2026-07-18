"""DB store for the amendment flow — documents + analysis history (migration 002).

Persists the two facts the amendment flow needs (SPEC amendment-axis):
  1. which circulars were uploaded (documents, kind='CIRCULAR'), and
  2. whether the company adapted its legacy to a circular — inferred from a
     stored analysis whose gaps are all RESOLVED (``is_company_adapted``).

Thin functions over psycopg dict-row connections; the caller owns the txn.
"""
from __future__ import annotations

import json
from datetime import date
from uuid import UUID

import psycopg

KIND_INTERNAL = "INTERNAL"
KIND_CIRCULAR = "CIRCULAR"
DOCTYPE_REGULAR = "REGULAR"
DOCTYPE_AMENDMENT = "AMENDMENT"


# --- documents ---------------------------------------------------------------
def upsert_document(
    conn: psycopg.Connection,
    doc_code: str,
    *,
    title: str | None = None,
    kind: str = KIND_CIRCULAR,
    doc_type: str = DOCTYPE_REGULAR,
    parent_document_id: UUID | None = None,
    effective_from: date | None = None,
) -> UUID:
    """Insert a document, or return the existing id for ``doc_code``.

    On conflict the metadata is refreshed (title/type/parent/effective_from) so a
    re-upload keeps the same id but updated fields.
    """
    row = conn.execute(
        """
        INSERT INTO clause_documents (doc_code, title, kind, doc_type, parent_document_id, effective_from)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (doc_code) DO UPDATE SET
            title = COALESCE(EXCLUDED.title, clause_documents.title),
            doc_type = EXCLUDED.doc_type,
            parent_document_id = COALESCE(EXCLUDED.parent_document_id, clause_documents.parent_document_id),
            effective_from = COALESCE(EXCLUDED.effective_from, clause_documents.effective_from)
        RETURNING id
        """,
        (doc_code, title, kind, doc_type, parent_document_id, effective_from),
    ).fetchone()
    return row["id"]


def get_document_by_code(conn: psycopg.Connection, doc_code: str) -> dict | None:
    return conn.execute(
        "SELECT * FROM clause_documents WHERE doc_code = %s", (doc_code,)
    ).fetchone()


# --- analyses ----------------------------------------------------------------
def insert_analysis(
    conn: psycopg.Connection,
    document_id: UUID,
    as_of: date,
    summary: dict,
    gaps: list | None = None,
) -> UUID:
    """Record one analysis run and its gaps (status defaults OPEN)."""
    row = conn.execute(
        "INSERT INTO clause_analyses (document_id, as_of, summary) VALUES (%s, %s, %s) RETURNING id",
        (document_id, as_of, json.dumps(summary)),
    ).fetchone()
    analysis_id = row["id"]
    for g in gaps or []:
        conn.execute(
            """
            INSERT INTO clause_analysis_gaps
                (analysis_id, gap_id, gap_type, severity, status, new_reg_clause_key,
                 internal_clause_key, new_value, internal_value, reason,
                 remediation_text, needs_review)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (analysis_id, g.gap_id, g.gap_type, g.severity, g.status,
             g.new_reg_clause_key, g.internal_clause_key, g.new_value,
             g.internal_value, g.reason, g.remediation_text, g.needs_review),
        )
    return analysis_id


def latest_analysis(conn: psycopg.Connection, document_id: UUID) -> dict | None:
    return conn.execute(
        """
        SELECT * FROM clause_analyses WHERE document_id = %s
        ORDER BY created_at DESC LIMIT 1
        """,
        (document_id,),
    ).fetchone()


def gap_status_counts(conn: psycopg.Connection, analysis_id: UUID) -> dict[str, int]:
    rows = conn.execute(
        "SELECT status, COUNT(*) AS n FROM clause_analysis_gaps WHERE analysis_id = %s GROUP BY status",
        (analysis_id,),
    ).fetchall()
    counts = {"OPEN": 0, "RESOLVED": 0, "NEW": 0}
    for r in rows:
        counts[r["status"]] = r["n"]
    return counts


def is_company_adapted(conn: psycopg.Connection, document_id: UUID) -> bool:
    """True if the company already adapted its legacy to this circular.

    Definition (precision-first): there is at least one stored analysis for the
    circular and it has NO gap still OPEN — every flagged gap was resolved (or
    there were no gaps to begin with).
    """
    latest = latest_analysis(conn, document_id)
    if latest is None:
        return False
    counts = gap_status_counts(conn, latest["id"])
    return counts["OPEN"] == 0
