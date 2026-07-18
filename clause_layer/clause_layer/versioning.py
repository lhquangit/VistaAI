"""Clause versioning transactions (TOPIC.md §10).

Every version mutation runs in ONE transaction: on any error the whole change
rolls back. The rules here are deterministic code — no LLM decides versions.

Core operations:
- ``create_original``  — first version of a clause (change_type ORIGINAL).
- ``apply_amendment``  — close the current version (effective_to + SUPERSEDED)
  and open a new ACTIVE version, recording AMENDS/SUPERSEDES relations (§10.2).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

import psycopg

from clause_layer.models import (
    ChangeType,
    Clause,
    ClauseVersion,
    RelationType,
    Status,
)


class VersioningError(Exception):
    """Base class for versioning failures."""


class ClauseNotFound(VersioningError):
    def __init__(self, clause_key: str) -> None:
        super().__init__(f"clause not found: {clause_key}")
        self.clause_key = clause_key


class NoActiveVersion(VersioningError):
    def __init__(self, clause_key: str) -> None:
        super().__init__(f"no open ACTIVE version to amend: {clause_key}")
        self.clause_key = clause_key


class InvalidAmendment(VersioningError):
    """The amendment cannot be applied as given (e.g. bad effective_from)."""


# --- reads -------------------------------------------------------------------


def get_clause_by_key(conn: psycopg.Connection, clause_key: str) -> Clause | None:
    row = conn.execute(
        "SELECT * FROM clauses WHERE clause_key = %s", (clause_key,)
    ).fetchone()
    return Clause.from_row(row) if row else None


def _current_open_version(
    conn: psycopg.Connection, clause_id: UUID
) -> ClauseVersion | None:
    """The version currently in force: open-ended (effective_to IS NULL) + ACTIVE.

    Picks the highest version_no if several are open (should be one).
    """
    row = conn.execute(
        """
        SELECT * FROM clause_versions
        WHERE clause_id = %s AND effective_to IS NULL AND status = %s
        ORDER BY version_no DESC
        LIMIT 1
        """,
        (clause_id, Status.ACTIVE),
    ).fetchone()
    return ClauseVersion.from_row(row) if row else None


def _next_version_no(conn: psycopg.Connection, clause_id: UUID) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(version_no), 0) + 1 AS n FROM clause_versions WHERE clause_id = %s",
        (clause_id,),
    ).fetchone()
    return int(row["n"])


# --- writes ------------------------------------------------------------------


def create_original(
    conn: psycopg.Connection,
    *,
    clause_key: str,
    original_document_id: UUID,
    content: str,
    effective_from: date,
    created_by_document_id: UUID,
    article_no: str | None = None,
    clause_no: str | None = None,
    point_no: str | None = None,
    parent_clause_id: UUID | None = None,
    source_chunk_id: str | None = None,
    extraction_confidence: Decimal | None = None,
    status: str = Status.ACTIVE,
) -> tuple[Clause, ClauseVersion]:
    """Create a clause (if missing) and its version 1 (change_type ORIGINAL).

    Atomic. Raises if the clause already has versions (use ``apply_amendment``).
    """
    with conn.transaction():
        clause = get_clause_by_key(conn, clause_key)
        if clause is None:
            row = conn.execute(
                """
                INSERT INTO clauses
                    (clause_key, original_document_id, article_no, clause_no, point_no, parent_clause_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (clause_key, original_document_id, article_no, clause_no, point_no, parent_clause_id),
            ).fetchone()
            clause = Clause.from_row(row)

        existing = conn.execute(
            "SELECT 1 FROM clause_versions WHERE clause_id = %s LIMIT 1", (clause.id,)
        ).fetchone()
        if existing is not None:
            raise InvalidAmendment(
                f"clause {clause_key} already has versions; use apply_amendment"
            )

        row = conn.execute(
            """
            INSERT INTO clause_versions
                (clause_id, version_no, content, effective_from, effective_to,
                 status, change_type, created_by_document_id, source_chunk_id, extraction_confidence)
            VALUES (%s, 1, %s, %s, NULL, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (clause.id, content, effective_from, status, ChangeType.ORIGINAL,
             created_by_document_id, source_chunk_id, extraction_confidence),
        ).fetchone()
        version = ClauseVersion.from_row(row)
    return clause, version


def apply_amendment(
    conn: psycopg.Connection,
    *,
    target_clause_key: str,
    new_content: str,
    effective_from: date,
    created_by_document_id: UUID,
    change_type: str = ChangeType.AMENDED,
    relation_types: tuple[str, ...] = (RelationType.AMENDS, RelationType.SUPERSEDES),
    source_chunk_id: str | None = None,
    extraction_confidence: Decimal | None = None,
) -> ClauseVersion:
    """Apply an AMEND to a clause, in one transaction (§10.2).

    Steps:
      1. find clause by key,
      2. set ``effective_to = effective_from`` on the current open version,
      3. flip it to SUPERSEDED,
      4. create the new version (ACTIVE, open-ended, links previous),
      5. record AMENDS / SUPERSEDES relations (new version → target clause).

    Any failure rolls the whole thing back.
    """
    with conn.transaction():
        clause = get_clause_by_key(conn, target_clause_key)
        if clause is None:
            raise ClauseNotFound(target_clause_key)

        current = _current_open_version(conn, clause.id)
        if current is None:
            raise NoActiveVersion(target_clause_key)

        if effective_from <= current.effective_from:
            raise InvalidAmendment(
                f"effective_from {effective_from} must be after the current version's "
                f"effective_from {current.effective_from}"
            )

        # 2 + 3: close and supersede the current version.
        conn.execute(
            """
            UPDATE clause_versions
            SET effective_to = %s, status = %s
            WHERE id = %s
            """,
            (effective_from, Status.SUPERSEDED, current.id),
        )

        # 4: open the new active version.
        new_no = _next_version_no(conn, clause.id)
        row = conn.execute(
            """
            INSERT INTO clause_versions
                (clause_id, version_no, content, effective_from, effective_to,
                 status, change_type, created_by_document_id, previous_version_id,
                 source_chunk_id, extraction_confidence)
            VALUES (%s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (clause.id, new_no, new_content, effective_from, Status.ACTIVE,
             change_type, created_by_document_id, current.id,
             source_chunk_id, extraction_confidence),
        ).fetchone()
        new_version = ClauseVersion.from_row(row)

        # 5: record relations (new version is the source, clause is the target).
        for rel in relation_types:
            conn.execute(
                """
                INSERT INTO clause_relations
                    (source_clause_version_id, target_clause_id, relation_type, effective_from)
                VALUES (%s, %s, %s, %s)
                """,
                (new_version.id, clause.id, rel, effective_from),
            )

    return new_version
