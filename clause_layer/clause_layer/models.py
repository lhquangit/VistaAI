"""Data models for the Clause Versioning Layer (TOPIC.md §9).

Plain dataclasses mapped 1:1 to the three tables. The resolver / versioning
code decides effective versions in SQL; these types only carry rows in and out.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

# --- Enums (kept as string constants; DB enforces via CHECK) -----------------


class Status:
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    REPEALED = "REPEALED"
    INVALID = "INVALID"
    CANCELLED = "CANCELLED"
    ALL = (PENDING, ACTIVE, SUPERSEDED, REPEALED, INVALID, CANCELLED)
    #: Versions never eligible as an effective answer (see resolver §11.1).
    NON_EFFECTIVE = (PENDING, INVALID, CANCELLED)


class ChangeType:
    ORIGINAL = "ORIGINAL"
    AMENDED = "AMENDED"
    REPLACED = "REPLACED"
    PARTIALLY_REPLACED = "PARTIALLY_REPLACED"
    REPEALED = "REPEALED"
    ALL = (ORIGINAL, AMENDED, REPLACED, PARTIALLY_REPLACED, REPEALED)


class RelationType:
    REFERENCES = "REFERENCES"
    AMENDS = "AMENDS"
    SUPERSEDES = "SUPERSEDES"
    PARTIALLY_SUPERSEDES = "PARTIALLY_SUPERSEDES"
    REPEALS = "REPEALS"
    ALL = (REFERENCES, AMENDS, SUPERSEDES, PARTIALLY_SUPERSEDES, REPEALS)


# --- Row dataclasses ---------------------------------------------------------


def _from_row(cls: type, row: dict[str, Any]):
    """Build a dataclass from a dict row, ignoring unknown columns."""
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in row.items() if k in known})


@dataclass
class Clause:
    id: UUID
    clause_key: str
    original_document_id: UUID
    created_at: datetime
    article_no: str | None = None
    clause_no: str | None = None
    point_no: str | None = None
    parent_clause_id: UUID | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Clause":
        return _from_row(cls, row)


@dataclass
class ClauseVersion:
    id: UUID
    clause_id: UUID
    version_no: int
    content: str
    effective_from: date
    status: str
    change_type: str
    created_by_document_id: UUID
    created_at: datetime
    effective_to: date | None = None
    previous_version_id: UUID | None = None
    source_chunk_id: str | None = None
    extraction_confidence: Decimal | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "ClauseVersion":
        return _from_row(cls, row)


@dataclass
class ClauseRelation:
    id: UUID
    source_clause_version_id: UUID
    target_clause_id: UUID
    relation_type: str
    created_at: datetime
    effective_from: date | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "ClauseRelation":
        return _from_row(cls, row)
