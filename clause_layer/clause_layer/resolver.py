"""Effective Version Resolver (TOPIC.md §11, SPEC §5) — the point-scoring core.

Given a clause and an ``as_of_date``, return the ONE version in force at that
moment. Pure SQL, deterministic — no LLM ever decides a version.

Rules (§11.1):
    effective_from <= as_of
    AND (effective_to IS NULL OR as_of < effective_to)   -- strict upper bound
    AND status NOT IN ('PENDING','INVALID','CANCELLED')  -- our enum set

A SUPERSEDED version is still valid for a past ``as_of`` — so we filter by the
effective window, NOT by ``status = 'ACTIVE'``.

If two or more versions are in force at the same instant, we raise
``VersionConflict`` — we never silently pick the higher ``version_no``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

import psycopg

from clause_layer.models import ClauseVersion, Status

# Statuses that can never be an effective answer (§11.1 / SPEC §5).
_EXCLUDED_STATUS = list(Status.NON_EFFECTIVE)  # ('PENDING','INVALID','CANCELLED')


class VersionConflict(Exception):
    """Two+ versions are effective at the same ``as_of`` — needs a human/warning."""

    def __init__(self, clause_id: UUID, as_of: date, versions: list[ClauseVersion]):
        super().__init__(
            f"VERSION_CONFLICT: {len(versions)} versions effective for clause "
            f"{clause_id} at {as_of}"
        )
        self.clause_id = clause_id
        self.as_of = as_of
        self.versions = versions


def resolve_effective(
    conn: psycopg.Connection, clause_id: UUID, as_of: date
) -> ClauseVersion | None:
    """Return the version of ``clause_id`` in force at ``as_of``, or None.

    Raises ``VersionConflict`` if more than one qualifies.
    """
    rows = conn.execute(
        """
        SELECT * FROM clause_versions
        WHERE clause_id = %s
          AND effective_from <= %s
          AND (effective_to IS NULL OR %s < effective_to)
          AND status <> ALL(%s)
        ORDER BY version_no DESC
        """,
        (clause_id, as_of, as_of, _EXCLUDED_STATUS),
    ).fetchall()

    if len(rows) > 1:
        raise VersionConflict(
            clause_id, as_of, [ClauseVersion.from_row(r) for r in rows]
        )
    return ClauseVersion.from_row(rows[0]) if rows else None


def resolve_effective_by_key(
    conn: psycopg.Connection, clause_key: str, as_of: date
) -> ClauseVersion | None:
    """Same as ``resolve_effective`` but starting from a ``clause_key``.

    Returns None if the clause key is unknown or has no version in force.
    """
    row = conn.execute(
        "SELECT id FROM clauses WHERE clause_key = %s", (clause_key,)
    ).fetchone()
    if row is None:
        return None
    return resolve_effective(conn, row["id"], as_of)


# --- T17: structured outcomes for the answer layer (§11.3) -------------------


class Outcome:
    FOUND = "FOUND"           # exactly one version in force
    NOT_FOUND = "NOT_FOUND"   # nothing applicable at as_of
    PENDING = "PENDING"       # issued but not yet effective at as_of
    CONFLICT = "CONFLICT"     # two+ versions in force → VERSION_CONFLICT


@dataclass
class Resolution:
    """Non-throwing resolver result, so ``answer.py`` can render a message."""

    outcome: str
    as_of: date
    clause_id: UUID | None = None
    clause_key: str | None = None
    version: ClauseVersion | None = None
    candidates: list[ClauseVersion] = field(default_factory=list)
    message: str = ""


# A future-dated version signals "issued but not yet effective" — it is normally
# stored as PENDING, so we must NOT filter PENDING out here; only drop dead rows.
_DEAD_STATUS = [Status.INVALID, Status.CANCELLED]


def _has_future_version(
    conn: psycopg.Connection, clause_id: UUID, as_of: date
) -> bool:
    """True if a version is issued but only takes effect after ``as_of`` (§11.3)."""
    row = conn.execute(
        """
        SELECT 1 FROM clause_versions
        WHERE clause_id = %s
          AND effective_from > %s
          AND status <> ALL(%s)
        LIMIT 1
        """,
        (clause_id, as_of, _DEAD_STATUS),
    ).fetchone()
    return row is not None


def resolve_result(
    conn: psycopg.Connection, clause_id: UUID, as_of: date
) -> Resolution:
    """Resolve without raising, classifying the §11.3 abnormal cases.

    - FOUND     one effective version
    - CONFLICT  two+ effective versions (never auto-picks the higher one)
    - PENDING   none effective now, but a version takes effect later
    - NOT_FOUND none effective and nothing pending
    """
    try:
        version = resolve_effective(conn, clause_id, as_of)
    except VersionConflict as exc:
        return Resolution(
            outcome=Outcome.CONFLICT,
            as_of=as_of,
            clause_id=clause_id,
            candidates=exc.versions,
            message=(
                f"VERSION_CONFLICT: {len(exc.versions)} phiên bản cùng hiệu lực "
                f"tại {as_of}; cần xác minh, không tự chọn."
            ),
        )

    if version is not None:
        return Resolution(
            outcome=Outcome.FOUND,
            as_of=as_of,
            clause_id=clause_id,
            version=version,
        )

    if _has_future_version(conn, clause_id, as_of):
        return Resolution(
            outcome=Outcome.PENDING,
            as_of=as_of,
            clause_id=clause_id,
            message=(
                f"Có văn bản đã ban hành nhưng chưa có hiệu lực tại {as_of}."
            ),
        )

    return Resolution(
        outcome=Outcome.NOT_FOUND,
        as_of=as_of,
        clause_id=clause_id,
        message=f"Không tìm thấy quy định áp dụng tại {as_of}.",
    )


def resolve_result_by_key(
    conn: psycopg.Connection, clause_key: str, as_of: date
) -> Resolution:
    row = conn.execute(
        "SELECT id FROM clauses WHERE clause_key = %s", (clause_key,)
    ).fetchone()
    if row is None:
        return Resolution(
            outcome=Outcome.NOT_FOUND,
            as_of=as_of,
            clause_key=clause_key,
            message=f"Không tìm thấy điều khoản {clause_key}.",
        )
    res = resolve_result(conn, row["id"], as_of)
    res.clause_key = clause_key
    return res
