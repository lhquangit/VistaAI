from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any


class DocumentKind(StrEnum):
    ORIGINAL = "ORIGINAL"
    AMENDMENT = "AMENDMENT"
    CONSOLIDATED = "CONSOLIDATED"


class AmendmentType(StrEnum):
    AMEND = "AMEND"
    ADD = "ADD"
    REPLACE_TEXT = "REPLACE_TEXT"
    REPEAL = "REPEAL"
    SUSPEND = "SUSPEND"


class VersionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    REPEALED = "REPEALED"
    SUSPENDED = "SUSPENDED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


@dataclass(frozen=True)
class DocumentClassification:
    path: str
    document_code: str
    kind: DocumentKind
    effective_from: date | None
    target_document_codes: tuple[str, ...] = ()
    document_title: str | None = None
    target_document_references: tuple[str, ...] = ()
    subtype: str | None = None
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["kind"] = self.kind.value
        value["effective_from"] = (
            self.effective_from.isoformat() if self.effective_from else None
        )
        return value


@dataclass
class LegalNode:
    clause_key: str
    document_code: str
    node_type: str
    label: str | None
    title: str
    content: str
    parent_key: str | None
    heading_path: tuple[str, ...]
    source_line_start: int
    source_line_end: int

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["heading_path"] = list(self.heading_path)
        return value


@dataclass(frozen=True)
class AmendmentArticleChunk:
    clause_key: str
    document_code: str
    article_no: str
    title: str
    content: str
    source_path: str
    source_line_start: int
    source_line_end: int
    clause_no: str | None = None
    point_no: str | None = None
    action_index: int | None = None
    target_context_article_no: str | None = None
    target_context_clause_no: str | None = None
    target_context_point_no: str | None = None
    target_context_document_code: str | None = None
    action_chunk_key: str | None = None
    shared_span_group: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TargetRef:
    document_code: str
    article_no: str
    clause_no: str | None = None
    point_no: str | None = None

    @property
    def clause_key(self) -> str:
        key = f"{self.document_code}-D{self.article_no.upper()}"
        if self.clause_no:
            key += f"-K{self.clause_no.upper()}"
        if self.point_no:
            key += f"-{self.point_no.upper()}"
        return key

    def resolution_keys(self) -> tuple[tuple[str, str], ...]:
        """Return candidates from the most specific legal unit to document.

        A nested point such as ``b(ii)`` is represented by ``B-II`` and is
        resolved as ``B-II → B → Khoản → Điều → Thông tư``.
        """

        candidates: list[tuple[str, str]] = []
        article_key = f"{self.document_code}-D{self.article_no.upper()}"
        clause_key = (
            f"{article_key}-K{self.clause_no.upper()}"
            if self.clause_no
            else None
        )
        if self.point_no and clause_key:
            parts = self.point_no.upper().split("-")
            for length in range(len(parts), 0, -1):
                candidates.append(
                    (f"{clause_key}-{'-'.join(parts[:length])}", "DIEM")
                )
        if clause_key:
            candidates.append((clause_key, "KHOAN"))
        candidates.append((article_key, "DIEU"))
        candidates.append((self.document_code, "THONG_TU"))
        return tuple(dict.fromkeys(candidates))

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["clause_key"] = self.clause_key
        return value


@dataclass(frozen=True)
class AmendmentOperation:
    operation: AmendmentType
    target: TargetRef
    created_by_document: str
    source_article_key: str
    effective_from: date | None
    instruction: str
    source_unit_key: str | None = None
    new_content: str | None = None
    old_text: str | None = None
    new_text: str | None = None
    confidence: float = 0.9
    needs_review: bool = False
    resolved_clause_key: str | None = None
    resolution_level: str | None = None
    rewrite_method: str | None = None
    rewritten_from_version_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["operation"] = self.operation.value
        value["target"] = self.target.to_dict()
        value["effective_from"] = (
            self.effective_from.isoformat() if self.effective_from else None
        )
        return value


@dataclass
class ClauseVersion:
    version_id: str
    clause_key: str
    version_no: int
    content: str
    effective_from: date
    effective_to: date | None
    status: VersionStatus
    change_type: str
    created_by_document: str
    previous_version_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["status"] = self.status.value
        value["effective_from"] = self.effective_from.isoformat()
        value["effective_to"] = (
            self.effective_to.isoformat() if self.effective_to else None
        )
        return value


@dataclass
class LookupTrace:
    clause_key: str
    found: bool
    current_version_id: str | None
    current_status: str | None
    requested_clause_key: str | None = None
    level: str | None = None
    sequence: int = 0
    selected: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentDecision:
    source_article_key: str
    operations: list[AmendmentOperation] = field(default_factory=list)
    lookups: list[LookupTrace] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_article_key": self.source_article_key,
            "operations": [item.to_dict() for item in self.operations],
            "lookups": [item.to_dict() for item in self.lookups],
            "issues": self.issues,
        }
