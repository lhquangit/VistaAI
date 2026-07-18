"""Persist an uploaded circular (Thông tư) into the DB as clauses + versions.

Type-A ("Thông tư thường") ingest calls this so the circular's clauses become
first-class version-tracked records. That is what later lets an amendment
("Thông tư sửa đổi, bổ sung") find its parent and diff against it.

Reuses ``versioning.create_original`` (one clause → its version 1, ORIGINAL/
ACTIVE). Idempotent: a clause_key that already exists is skipped, so re-ingesting
the same circular does not raise or duplicate.
"""
from __future__ import annotations

from datetime import date
from uuid import UUID

import psycopg

from . import store_db, versioning
from .extract.clause import Clause


def persist_circular(
    conn: psycopg.Connection,
    doc_code: str,
    clauses: list[Clause],
    *,
    title: str | None = None,
    effective_from: date,
    doc_type: str = store_db.DOCTYPE_REGULAR,
    parent_document_id: UUID | None = None,
) -> dict:
    """Store a circular and version-1 of each of its clauses.

    Parents are created before children (document order) so ``parent_clause_id``
    links resolve. Returns a small report dict.
    """
    document_id = store_db.upsert_document(
        conn, doc_code, title=title, kind=store_db.KIND_CIRCULAR,
        doc_type=doc_type, parent_document_id=parent_document_id,
        effective_from=effective_from,
    )

    key_to_id: dict[str, UUID] = {}
    created: list[str] = []
    skipped: list[str] = []

    for c in clauses:
        if not c.content.strip():
            continue
        existing = versioning.get_clause_by_key(conn, c.clause_key)
        if existing is not None:
            key_to_id[c.clause_key] = existing.id
            skipped.append(c.clause_key)
            continue
        clause, _ = versioning.create_original(
            conn,
            clause_key=c.clause_key,
            original_document_id=document_id,
            content=c.content,
            effective_from=effective_from,
            created_by_document_id=document_id,
            article_no=c.article_no,
            clause_no=c.clause_no,
            point_no=c.point_no,
            parent_clause_id=key_to_id.get(c.parent_key) if c.parent_key else None,
        )
        key_to_id[c.clause_key] = clause.id
        created.append(c.clause_key)

    return {
        "document_id": document_id,
        "doc_code": doc_code,
        "clauses_created": created,
        "clauses_skipped": skipped,
    }
