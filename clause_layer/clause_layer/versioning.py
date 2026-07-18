from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date
from typing import Any

from .models import (
    AmendmentOperation,
    AmendmentType,
    ClauseVersion,
    LegalNode,
    VersionStatus,
)


@dataclass(frozen=True)
class ApplyResult:
    operation: AmendmentOperation
    status: str
    version_id: str | None = None
    issue: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation.to_dict(),
            "status": self.status,
            "version_id": self.version_id,
            "issue": self.issue,
        }


class InMemoryVersionStore:
    """Transaction-like version store used by corpus processing and tests.

    The same guards map directly to a PostgreSQL transaction: code resolves the
    current version, closes it, then inserts the next immutable version.
    """

    def __init__(self) -> None:
        self.clauses: dict[str, LegalNode] = {}
        self.versions: dict[str, list[ClauseVersion]] = {}
        self.relations: list[dict[str, str]] = []

    def current(self, clause_key: str) -> ClauseVersion | None:
        candidates = [
            version
            for version in self.versions.get(clause_key, [])
            if version.effective_to is None
            and version.status in {VersionStatus.ACTIVE}
        ]
        if len(candidates) > 1:
            raise RuntimeError(f"VERSION_CONFLICT: {clause_key}")
        return candidates[0] if candidates else None

    def _new_version(
        self,
        *,
        clause_key: str,
        content: str,
        effective_from: date,
        change_type: str,
        created_by: str,
        previous: ClauseVersion | None,
    ) -> ClauseVersion:
        version_no = len(self.versions.get(clause_key, [])) + 1
        version = ClauseVersion(
            version_id=f"CV-{clause_key}-V{version_no}",
            clause_key=clause_key,
            version_no=version_no,
            content=content,
            effective_from=effective_from,
            effective_to=None,
            status=VersionStatus.ACTIVE,
            change_type=change_type,
            created_by_document=created_by,
            previous_version_id=previous.version_id if previous else None,
        )
        self.versions.setdefault(clause_key, []).append(version)
        return version

    def seed_nodes(
        self,
        nodes: list[LegalNode],
        *,
        effective_from: date,
        created_by: str,
        change_type: str = "ORIGINAL",
    ) -> None:
        for node in nodes:
            self.clauses.setdefault(node.clause_key, node)
            if node.clause_key not in self.versions:
                self._new_version(
                    clause_key=node.clause_key,
                    content=node.content,
                    effective_from=effective_from,
                    change_type=change_type,
                    created_by=created_by,
                    previous=None,
                )

    @staticmethod
    def _parent_key(key: str) -> str | None:
        if "-" not in key:
            return None
        if key.rsplit("-", 1)[-1].startswith("D") and "-K" not in key:
            return key.rsplit("-D", 1)[0]
        return key.rsplit("-", 1)[0]

    def _create_added_clause(self, operation: AmendmentOperation) -> LegalNode:
        key = operation.target.clause_key
        parent_key = self._parent_key(key)
        if parent_key and parent_key not in self.clauses:
            raise ValueError(f"ADD_PARENT_NOT_FOUND: {parent_key}")
        node_type = (
            "DIEM"
            if operation.target.point_no
            else "KHOAN"
            if operation.target.clause_no
            else "DIEU"
        )
        label = (
            operation.target.point_no
            or operation.target.clause_no
            or operation.target.article_no
        )
        parent_path = (
            self.clauses[parent_key].heading_path
            if parent_key and parent_key in self.clauses
            else (operation.target.document_code,)
        )
        return LegalNode(
            clause_key=key,
            document_code=operation.target.document_code,
            node_type=node_type,
            label=label,
            title=(
                f"Điểm {label}"
                if node_type == "DIEM"
                else f"Khoản {label}"
                if node_type == "KHOAN"
                else f"Điều {label}"
            ),
            content=operation.new_content or "",
            parent_key=parent_key,
            heading_path=parent_path
            + (
                (
                    f"Điểm {label}"
                    if node_type == "DIEM"
                    else f"Khoản {label}"
                    if node_type == "KHOAN"
                    else f"Điều {label}"
                ),
            ),
            source_line_start=0,
            source_line_end=0,
        )

    def _apply_one(self, operation: AmendmentOperation) -> ApplyResult:
        if operation.effective_from is None:
            return ApplyResult(
                operation, "REVIEW_REQUIRED", issue="MISSING_EFFECTIVE_DATE"
            )
        if operation.needs_review or operation.confidence < 0.75:
            return ApplyResult(
                operation, "REVIEW_REQUIRED", issue="AGENT_LOW_CONFIDENCE_OR_LOOKUP"
            )

        key = (
            operation.target.clause_key
            if operation.operation == AmendmentType.ADD
            else (
                operation.resolved_clause_key
                or operation.target.clause_key
            )
        )
        current = self.current(key)
        if operation.rewrite_method == "NO_CHANGE" and current is not None:
            return ApplyResult(
                operation,
                "NO_CHANGE",
                version_id=current.version_id,
                issue="CONTENT_ALREADY_CURRENT",
            )
        updates_existing_add = (
            operation.operation == AmendmentType.ADD
            and operation.rewrite_method == "MODEL_HUB_FULL_UNIT"
            and current is not None
        )
        if operation.operation == AmendmentType.ADD and not updates_existing_add:
            if current is not None:
                return ApplyResult(
                    operation, "REVIEW_REQUIRED", issue="ADD_TARGET_ALREADY_EXISTS"
                )
            try:
                node = self._create_added_clause(operation)
            except ValueError as error:
                return ApplyResult(operation, "REVIEW_REQUIRED", issue=str(error))
            self.clauses[key] = node
            version = self._new_version(
                clause_key=key,
                content=operation.new_content or "",
                effective_from=operation.effective_from,
                change_type="ADDED",
                created_by=operation.created_by_document,
                previous=None,
            )
            self.relations.append(
                {
                    "type": "ADDS",
                    "source": (
                        operation.source_unit_key
                        or operation.source_article_key
                    ),
                    "target": key,
                    "version_id": version.version_id,
                }
            )
            return ApplyResult(operation, "APPLIED", version.version_id)

        if current is None:
            return ApplyResult(
                operation, "REVIEW_REQUIRED", issue="TARGET_CURRENT_VERSION_NOT_FOUND"
            )
        if operation.effective_from < current.effective_from:
            return ApplyResult(
                operation, "REVIEW_REQUIRED", issue="NON_MONOTONIC_EFFECTIVE_DATE"
            )
        if (
            operation.effective_from == current.effective_from
            and operation.operation
            not in {AmendmentType.REPEAL, AmendmentType.SUSPEND}
        ):
            return ApplyResult(
                operation, "REVIEW_REQUIRED", issue="NON_MONOTONIC_EFFECTIVE_DATE"
            )

        new_content = operation.new_content
        if (
            operation.operation == AmendmentType.REPLACE_TEXT
            and operation.rewrite_method != "MODEL_HUB_FULL_UNIT"
        ):
            if not operation.old_text or operation.new_text is None:
                return ApplyResult(
                    operation, "REVIEW_REQUIRED", issue="REPLACE_TEXT_MISSING_TERMS"
                )
            if current.content.count(operation.old_text) != 1:
                return ApplyResult(
                    operation,
                    "REVIEW_REQUIRED",
                    issue="REPLACE_TEXT_OLD_TERM_NOT_UNIQUE",
                )
            new_content = current.content.replace(
                operation.old_text, operation.new_text, 1
            )

        current.effective_to = operation.effective_from
        if operation.operation in {AmendmentType.REPEAL, AmendmentType.SUSPEND}:
            current.status = (
                VersionStatus.REPEALED
                if operation.operation == AmendmentType.REPEAL
                else VersionStatus.SUSPENDED
            )
            self.relations.append(
                {
                    "type": operation.operation.value,
                    "source": (
                        operation.source_unit_key
                        or operation.source_article_key
                    ),
                    "target": key,
                    "version_id": current.version_id,
                }
            )
            return ApplyResult(operation, "APPLIED", current.version_id)

        if not new_content:
            return ApplyResult(
                operation, "REVIEW_REQUIRED", issue="AMENDMENT_CONTENT_EMPTY"
            )
        current.status = VersionStatus.SUPERSEDED
        version = self._new_version(
            clause_key=key,
            content=new_content,
            effective_from=operation.effective_from,
            change_type=(
                "AMEND"
                if updates_existing_add
                else operation.operation.value
            ),
            created_by=operation.created_by_document,
            previous=current,
        )
        self.relations.append(
            {
                "type": "SUPERSEDES",
                "source": (
                    operation.source_unit_key
                    or operation.source_article_key
                ),
                "target": key,
                "version_id": version.version_id,
            }
        )
        return ApplyResult(operation, "APPLIED", version.version_id)

    def apply_operations(
        self, operations: list[AmendmentOperation]
    ) -> list[ApplyResult]:
        clauses_before = copy.deepcopy(self.clauses)
        versions_before = copy.deepcopy(self.versions)
        relations_before = copy.deepcopy(self.relations)
        try:
            return [self._apply_one(operation) for operation in operations]
        except Exception:
            self.clauses = clauses_before
            self.versions = versions_before
            self.relations = relations_before
            raise

    def snapshot(self) -> dict[str, Any]:
        return {
            "clauses": [
                self.clauses[key].to_dict() for key in sorted(self.clauses)
            ],
            "versions": [
                version.to_dict()
                for key in sorted(self.versions)
                for version in self.versions[key]
            ],
            "relations": self.relations,
        }
