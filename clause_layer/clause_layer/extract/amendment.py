from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ..classify import canonical_document_code
from ..models import (
    AgentDecision,
    AmendmentArticleChunk,
    AmendmentOperation,
    AmendmentType,
    ClauseVersion,
    DocumentClassification,
    LookupTrace,
    TargetRef,
)
from .clause import extract_legal_nodes


ATX_RE = re.compile(r"^(?P<marks>#{1,6})\s+(?P<title>.+?)\s*$")
ARTICLE_RE = re.compile(
    r"^[“\"']?Điều\s+(?P<label>\d+[A-Za-zĐđ]?)\b"
    r"(?:\s*[.:\-–—]\s*|\s+)?(?P<title>.*)$",
    re.I,
)
OP_RE = re.compile(
    r"\b(sửa đổi|bổ sung|thay thế|bãi bỏ|hủy bỏ|huỷ bỏ|"
    r"ngưng hiệu lực|đình chỉ)\b",
    re.I,
)
ARTICLE_TARGET_RE = re.compile(r"\bĐiều\s+(\d+[A-Za-zĐđ]?)\b", re.I)
CLAUSE_TARGET_RE = re.compile(r"\bkhoản\s+(\d+[A-Za-z]?)\b", re.I)
POINT_TARGET_RE = re.compile(
    r"\bđiểm\s+([A-Za-zĐđ](?:\s*\([ivxlcdm]+\))?)", re.I
)
QUOTE_RE = re.compile(r"[“\"]([^”\"]+)[”\"]")


class ClauseLookup(Protocol):
    def current(self, clause_key: str) -> ClauseVersion | None: ...


class StructuredModelHub(Protocol):
    """Application-owned model boundary; implementations must not expose keys."""

    def complete_json(
        self,
        *,
        purpose: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
    ) -> dict[str, Any]: ...


def _clean(value: str) -> str:
    value = value.strip().lstrip(">").strip()
    value = re.sub(r"^#{1,6}\s+", "", value)
    value = re.sub(r"^\s*[-*]\s+", "", value)
    value = value.replace("**", "").strip()
    return value.strip("“”\"' ")


def _fold(value: str) -> str:
    value = value.replace("đ", "d").replace("Đ", "D")
    return (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode()
        .casefold()
    )


def extract_amendment_articles(
    markdown: str,
    *,
    document_code: str,
    source_path: str,
) -> list[AmendmentArticleChunk]:
    """Chunk an amending circular at its own formal Article level only."""

    lines = markdown.splitlines()
    headings: list[tuple[int, int, str, str]] = []
    for index, line in enumerate(lines):
        match = ATX_RE.match(line)
        if not match:
            continue
        title = _clean(match.group("title"))
        article = ARTICLE_RE.match(title)
        if article:
            headings.append(
                (index, len(match.group("marks")), article.group("label"), title)
            )
    if not headings:
        return []
    formal_level = min(level for _, level, _, _ in headings)
    formal = [item for item in headings if item[1] == formal_level]
    chunks: list[AmendmentArticleChunk] = []
    for position, (index, _, label, title) in enumerate(formal):
        next_article = (
            formal[position + 1][0]
            if position + 1 < len(formal)
            else len(lines)
        )
        end = next_article
        for candidate_index in range(index + 1, next_article):
            heading = ATX_RE.match(lines[candidate_index])
            if heading and len(heading.group("marks")) <= formal_level:
                end = candidate_index
                break
        chunks.append(
            AmendmentArticleChunk(
                clause_key=f"{document_code}-D{label.upper()}",
                document_code=document_code,
                article_no=label.upper(),
                title=title,
                content="\n".join(lines[index + 1 : end]).strip(),
                source_path=source_path,
                source_line_start=index + 1,
                source_line_end=end,
            )
        )
    return chunks


@dataclass(frozen=True)
class _Candidate:
    instruction: str
    body: str
    context_article: str | None
    context_clause: str | None
    context_point: str | None
    context_locked: bool = False


def _without_source_article(title: str, article_no: str) -> str:
    return re.sub(
        rf"^Điều\s+{re.escape(article_no)}\b(?:\s*[.:\-–—]\s*|\s+)?",
        "",
        _clean(title),
        flags=re.I,
    )


def _candidate_lines(chunk: AmendmentArticleChunk) -> list[_Candidate]:
    raw_lines = [chunk.title] + chunk.content.splitlines()
    clean_lines = [
        _without_source_article(line, chunk.article_no)
        if index == 0
        else _clean(line)
        for index, line in enumerate(raw_lines)
    ]
    starts: list[int] = []
    contexts: dict[
        int,
        tuple[str | None, str | None, str | None],
    ] = {}
    current_article: str | None = chunk.target_context_article_no
    current_clause: str | None = chunk.target_context_clause_no
    current_point: str | None = chunk.target_context_point_no
    context_locked = chunk.action_index is not None
    for index, line in enumerate(clean_lines):
        folded_line = _fold(line)
        target_segment = re.split(
            r"\bđã được\b|\bđược sửa đổi\b",
            line,
            maxsplit=1,
            flags=re.I,
        )[0]
        articles = ARTICLE_TARGET_RE.findall(target_segment)
        clauses = CLAUSE_TARGET_RE.findall(target_segment)
        is_operation = bool(
            re.search(
                r"\b(?:sua doi|bo sung|thay the|bai bo|huy bo|"
                r"ngung hieu luc|dinh chi)\b",
                folded_line,
            )
        )
        is_actionable_shape = bool(
            "nhu sau" in folded_line
            or index == 0
            or re.match(r"^(?:\d+[.)]|[a-zđ][.)])\s+", line, re.I)
            or re.match(
                r"^(?:sửa đổi|bổ sung|thay thế|bãi bỏ|hủy bỏ|huỷ bỏ|"
                r"ngưng hiệu lực|đình chỉ)",
                line,
                re.I,
            )
        )
        has_legal_target = bool(
            articles
            or clauses
            or POINT_TARGET_RE.search(target_segment)
            or "thông tư số" in line.casefold()
            or "biểu số" in line.casefold()
            or re.search(r"\b(?:Mục|Chương)\s+\w+", line, re.I)
        )
        if is_operation and is_actionable_shape and has_legal_target:
            starts.append(index)
            contexts[index] = (
                (
                    current_article
                    if context_locked and current_article
                    else (
                        articles[0].upper().replace("Đ", "D")
                        if articles
                        else current_article
                    )
                ),
                (
                    current_clause
                    if context_locked and current_clause
                    else (
                        clauses[0].upper().replace("Đ", "D")
                        if clauses
                        else current_clause
                    )
                ),
                current_point if context_locked else None,
            )
            # Only an instruction can update the target context. References
            # inside replacement content must not redirect later operations.
            if articles:
                current_article = articles[0].upper().replace("Đ", "D")
            if clauses:
                current_clause = clauses[0].upper().replace("Đ", "D")

    result: list[_Candidate] = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(raw_lines)
        body_lines = raw_lines[start + 1 : end]
        body = "\n".join(body_lines).strip()
        context_article, context_clause, context_point = contexts[start]
        result.append(
            _Candidate(
                instruction=clean_lines[start],
                body=body,
                context_article=context_article,
                context_clause=context_clause,
                context_point=context_point,
                context_locked=context_locked,
            )
        )
    return result


def _operation_type(instruction: str) -> AmendmentType:
    folded = _fold(instruction)
    if "ngung hieu luc" in folded or "dinh chi" in folded:
        return AmendmentType.SUSPEND
    if "bai bo" in folded or "huy bo" in folded:
        return AmendmentType.REPEAL
    if "thay the tu" in folded or "thay the cum tu" in folded:
        return AmendmentType.REPLACE_TEXT
    # OCR in the source corpus contains variants such as "Sửa đốt".  When an
    # instruction contains both a fuzzy "sửa ..." signal and "bổ sung", it is
    # still an amendment of an existing target, not an unconditional ADD.
    has_amend_signal = bool(re.search(r"\bsua\s+\w+", folded))
    if "bo sung" in folded and not has_amend_signal:
        return AmendmentType.ADD
    return AmendmentType.AMEND


def _normalize_point(value: str) -> str:
    value = value.upper().replace("Đ", "D")
    value = re.sub(r"\s*[()]\s*", "-", value)
    return value.strip("-")


def _target_refs(
    candidate: _Candidate,
    *,
    created_by: str,
    default_target: str | None,
) -> list[TargetRef]:
    target_phrase = re.split(
        r"\bđã được\b|\bđược sửa đổi\b|\bđược bổ sung\b",
        candidate.instruction,
        maxsplit=1,
        flags=re.I,
    )[0]
    explicit_codes = re.findall(
        r"(\d{1,3}\s*/\s*\d{4}\s*/\s*TT-NHNN)",
        target_phrase,
        re.I,
    )
    target_document = default_target
    for value in explicit_codes:
        code = canonical_document_code(value)
        if code != created_by:
            target_document = code
            break
    if not target_document:
        return []
    if candidate.context_locked and candidate.context_article:
        return [
            TargetRef(
                target_document,
                candidate.context_article,
                candidate.context_clause,
                candidate.context_point,
            )
        ]

    articles = [
        value.upper().replace("Đ", "D")
        for value in ARTICLE_TARGET_RE.findall(target_phrase)
    ]
    clauses = [
        value.upper().replace("Đ", "D")
        for value in CLAUSE_TARGET_RE.findall(target_phrase)
    ]
    points = [_normalize_point(value) for value in POINT_TARGET_RE.findall(target_phrase)]
    if not articles and candidate.context_article:
        articles = [candidate.context_article]
    if not clauses and candidate.context_clause and points:
        clauses = [candidate.context_clause]
    if not articles:
        return []

    # Legal amendment sentences in this corpus target one Article context; a
    # list of repeated "Điều X, Điều Y" is expanded one-by-one.
    if points:
        clause = clauses[0] if clauses else None
        return [
            TargetRef(target_document, articles[0], clause, point)
            for point in dict.fromkeys(points)
        ]
    if clauses:
        return [
            TargetRef(target_document, articles[0], clause)
            for clause in dict.fromkeys(clauses)
        ]
    return [
        TargetRef(target_document, article)
        for article in dict.fromkeys(articles)
    ]


def _fragment_nodes(
    *,
    target: TargetRef | None,
    document_code: str,
    body: str,
) -> list:
    normalized = "\n".join(
        re.sub(r"^\s*>\s?", "", line) for line in body.splitlines()
    )
    if target is None:
        fragment = f"# {document_code}\n\n{normalized}"
    elif target.point_no:
        return []
    elif target.clause_no:
        fragment = (
            f"# {document_code}\n\n"
            f"## Điều {target.article_no}\n\n"
            f"### Khoản {target.clause_no}\n\n{normalized}"
        )
    else:
        fragment = f"# {document_code}\n\n{normalized}"
    return extract_legal_nodes(fragment, document_code=document_code)


class KeywordAmendmentAgent:
    """Auditable rule agent that uses a Clause lookup tool before deciding.

    This is the deterministic fallback and CI implementation. A model-backed
    implementation can use ``StructuredModelHub`` with the same operation
    schema; it must still call the lookup tool and cannot mutate versions.
    """

    def analyze(
        self,
        chunk: AmendmentArticleChunk,
        *,
        classification: DocumentClassification,
        lookup: ClauseLookup,
    ) -> AgentDecision:
        source_trace_key = chunk.action_chunk_key or chunk.clause_key
        decision = AgentDecision(source_article_key=source_trace_key)
        primary_targets = classification.target_document_codes
        if len(primary_targets) == 1:
            default_target = primary_targets[0]
        elif (
            chunk.target_context_document_code
            and chunk.target_context_document_code in primary_targets
        ):
            default_target = chunk.target_context_document_code
        else:
            default_target = (
                primary_targets[0]
                if primary_targets
                else chunk.target_context_document_code
            )
        for candidate in _candidate_lines(chunk):
            operation_type = _operation_type(candidate.instruction)
            folded_instruction = _fold(candidate.instruction)

            # A newly inserted Section/Chapter contains several independently
            # versioned Articles/Clauses/Points.
            if (
                operation_type == AmendmentType.ADD
                and (
                    "muc " in folded_instruction
                    or "chuong " in folded_instruction
                )
                and candidate.body
                and default_target
            ):
                subtree = _fragment_nodes(
                    target=None,
                    document_code=default_target,
                    body=candidate.body,
                )
                for node in subtree:
                    # Keep empty structural Article/Clause nodes.  They are
                    # required as parents before child clauses/points can be
                    # inserted into the version store.
                    if node.node_type == "THONG_TU":
                        continue
                    target = self._node_target(node.clause_key, node.node_type)
                    current, resolved_key, resolved_level, traces = (
                        self._resolve_target(target, lookup)
                    )
                    decision.lookups.extend(traces)
                    decision.operations.append(
                        AmendmentOperation(
                            operation=AmendmentType.ADD,
                            target=target,
                            created_by_document=classification.document_code,
                            source_article_key=source_trace_key,
                            source_unit_key=chunk.clause_key,
                            effective_from=classification.effective_from,
                            instruction=candidate.instruction,
                            new_content=node.content,
                            confidence=0.92,
                            needs_review=current is None,
                            resolved_clause_key=resolved_key,
                            resolution_level=resolved_level,
                        )
                    )
                continue

            targets = _target_refs(
                candidate,
                created_by=classification.document_code,
                default_target=default_target,
            )
            if not targets:
                decision.issues.append(
                    f"Không resolve được target: {candidate.instruction[:180]}"
                )
                continue

            requires_content = operation_type in {
                AmendmentType.AMEND,
                AmendmentType.ADD,
            }
            body = candidate.body.strip() or None
            if requires_content and not body:
                decision.issues.append(
                    f"Thiếu nội dung sau sửa đổi: {candidate.instruction[:180]}"
                )
                continue
            if requires_content and len(targets) > 1:
                decision.issues.append(
                    "Một nội dung mới ánh xạ tới nhiều target; cần reviewer: "
                    f"{candidate.instruction[:180]}"
                )
                continue

            old_text = new_text = None
            needs_review = False
            if operation_type == AmendmentType.REPLACE_TEXT:
                quoted = QUOTE_RE.findall(candidate.instruction)
                if len(quoted) >= 2:
                    old_text, new_text = quoted[0], quoted[1]
                else:
                    needs_review = True

            for target in targets:
                operation_needs_review = needs_review
                current, resolved_key, resolved_level, traces = (
                    self._resolve_target(target, lookup)
                )
                decision.lookups.extend(traces)
                exact_match = resolved_key == target.clause_key
                if operation_type == AmendmentType.ADD:
                    # ADD needs an existing ancestor but the exact target must
                    # not already have a current version.
                    operation_needs_review = (
                        operation_needs_review or current is None
                    )
                elif not exact_match:
                    operation_needs_review = True
                decision.operations.append(
                    AmendmentOperation(
                        operation=operation_type,
                        target=target,
                        created_by_document=classification.document_code,
                        source_article_key=source_trace_key,
                        source_unit_key=chunk.clause_key,
                        effective_from=classification.effective_from,
                        instruction=candidate.instruction,
                        new_content=body if requires_content else None,
                        old_text=old_text,
                        new_text=new_text,
                        confidence=(
                            0.92
                            if current is not None
                            else 0.72
                        ),
                        needs_review=operation_needs_review,
                        resolved_clause_key=resolved_key,
                        resolution_level=resolved_level,
                    )
                )

                # Whole-Article/Clause replacement: derive child operations
                # from the replacement body so subsequent amendments can look
                # up the exact Khoản/Điểm identity.
                if (
                    operation_type == AmendmentType.AMEND
                    and body
                    and target.point_no is None
                ):
                    for node in _fragment_nodes(
                        target=target,
                        document_code=target.document_code,
                        body=body,
                    ):
                        if (
                            node.node_type == "THONG_TU"
                            or node.clause_key == target.clause_key
                            or not node.content
                            or not node.clause_key.startswith(
                                target.clause_key
                            )
                        ):
                            continue
                        child_target = self._node_target(
                            node.clause_key, node.node_type
                        )
                        (
                            child_current,
                            child_resolved_key,
                            child_resolved_level,
                            child_traces,
                        ) = self._resolve_target(child_target, lookup)
                        decision.lookups.extend(child_traces)
                        child_exact = child_resolved_key == node.clause_key
                        child_operation = (
                            AmendmentType.AMEND
                            if child_exact
                            else AmendmentType.ADD
                        )
                        decision.operations.append(
                            AmendmentOperation(
                                operation=child_operation,
                                target=child_target,
                                created_by_document=(
                                    classification.document_code
                                ),
                                source_article_key=source_trace_key,
                                source_unit_key=chunk.clause_key,
                                effective_from=classification.effective_from,
                                instruction=(
                                    f"subtree:{candidate.instruction}"
                                ),
                                new_content=node.content,
                                confidence=0.92 if child_current else 0.72,
                                needs_review=child_current is None,
                                resolved_clause_key=child_resolved_key,
                                resolution_level=child_resolved_level,
                            )
                        )
        return decision

    @staticmethod
    def _resolve_target(
        target: TargetRef,
        lookup: ClauseLookup,
    ) -> tuple[
        ClauseVersion | None,
        str | None,
        str | None,
        list[LookupTrace],
    ]:
        """Resolve target bottom-up and stop at the first existing version."""

        traces: list[LookupTrace] = []
        for sequence, (candidate_key, level) in enumerate(
            target.resolution_keys(),
            start=1,
        ):
            current = lookup.current(candidate_key)
            found = current is not None
            traces.append(
                LookupTrace(
                    clause_key=candidate_key,
                    found=found,
                    current_version_id=current.version_id if current else None,
                    current_status=current.status.value if current else None,
                    requested_clause_key=target.clause_key,
                    level=level,
                    sequence=sequence,
                    selected=found,
                )
            )
            if found:
                return current, candidate_key, level, traces
        return None, None, None, traces

    @staticmethod
    def _node_target(clause_key: str, node_type: str) -> TargetRef:
        document_code, suffix = clause_key.split("-D", 1)
        article_no = suffix.split("-", 1)[0]
        clause_no = (
            suffix.split("-K", 1)[1].split("-", 1)[0]
            if "-K" in suffix
            else None
        )
        point_no = (
            suffix.rsplit("-", 1)[1] if node_type == "DIEM" else None
        )
        return TargetRef(
            document_code=document_code,
            article_no=article_no,
            clause_no=clause_no,
            point_no=point_no,
        )


class LLMHubAmendmentAgent:
    """Optional structured-output agent; all model traffic stays in ModelHub."""

    SCHEMA: dict[str, Any] = {
        "type": "object",
        "required": ["operations"],
        "properties": {
            "operations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["operation", "target", "instruction"],
                },
            }
        },
    }

    def __init__(self, hub: StructuredModelHub) -> None:
        self.hub = hub

    def propose(self, chunk: AmendmentArticleChunk) -> dict[str, Any]:
        return self.hub.complete_json(
            purpose="legal-amendment-extraction",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Trích xuất operation pháp lý có cấu trúc. Không quyết định "
                        "version hiệu lực và không tự ghi dữ liệu."
                    ),
                },
                {
                    "role": "user",
                    "content": f"{chunk.title}\n\n{chunk.content}",
                },
            ],
            schema=self.SCHEMA,
        )


class LLMContentRewriter:
    """Create a full new version from the current unit and an amendment.

    The model never returns a fragment that is written over an existing legal
    unit.  It receives the complete current content of the resolved
    THONG_TU/DIEU/KHOAN/DIEM and must return the complete content after the
    requested change.
    """

    SCHEMA: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "legal_unit_key",
            "full_new_content",
            "change_applied",
            "confidence",
            "summary",
        ],
        "properties": {
            "legal_unit_key": {"type": "string"},
            "full_new_content": {"type": "string"},
            "change_applied": {"type": "boolean"},
            "confidence": {"type": "number"},
            "summary": {"type": "string"},
        },
    }

    def __init__(self, hub: StructuredModelHub) -> None:
        self.hub = hub

    @staticmethod
    def _comparable_content(value: str) -> str:
        lines: list[str] = []
        for raw in value.splitlines():
            line = _clean(raw)
            line = re.sub(
                r"^(?:\(?[ivxlcdm]+\)?|[a-zđ]|\d+[a-z]?)"
                r"\s*[.)\-:]\s*",
                "",
                line,
                flags=re.I,
            )
            lines.append(line)
        return re.sub(r"\s+", " ", _fold("\n".join(lines))).strip(" .;:")

    def rewrite(
        self,
        operation: AmendmentOperation,
        *,
        lookup: ClauseLookup,
    ) -> tuple[AmendmentOperation, dict[str, Any]]:
        trace: dict[str, Any] = {
            "source_chunk_key": operation.source_article_key,
            "source_unit_key": operation.source_unit_key,
            "requested_unit_key": operation.target.clause_key,
            "resolved_unit_key": operation.resolved_clause_key,
            "operation": operation.operation.value,
            "instruction": operation.instruction,
            "amendment_content": operation.new_content,
            "status": "SKIPPED",
        }
        resolved_key = (
            operation.resolved_clause_key or operation.target.clause_key
        )
        current = lookup.current(resolved_key)
        rewrites_existing_add = (
            operation.operation == AmendmentType.ADD
            and resolved_key == operation.target.clause_key
            and current is not None
        )
        if (
            operation.operation
            not in {
                AmendmentType.AMEND,
                AmendmentType.REPLACE_TEXT,
            }
            and not rewrites_existing_add
        ):
            trace["reason"] = (
                "Thao tác không sửa nội dung của đơn vị đã tồn tại"
            )
            return operation, trace
        if current is None:
            trace.update(
                {
                    "status": "REVIEW_REQUIRED",
                    "reason": "Không tìm thấy phiên bản hiện hành",
                }
            )
            return replace(operation, needs_review=True), trace

        trace.update(
            {
                "resolved_unit_key": resolved_key,
                "original_version_id": current.version_id,
                "original_content": current.content,
            }
        )
        if (
            operation.operation != AmendmentType.ADD
            and
            operation.new_content
            and self._comparable_content(operation.new_content)
            == self._comparable_content(current.content)
        ):
            trace.update(
                {
                    "status": "NO_CHANGE",
                    "full_new_content": current.content,
                    "reason": (
                        "Nội dung trong văn bản sửa đổi giống phiên bản hiện hành"
                    ),
                }
            )
            return (
                replace(
                    operation,
                    new_content=current.content,
                    needs_review=False,
                    resolved_clause_key=resolved_key,
                    rewrite_method="NO_CHANGE",
                    rewritten_from_version_id=current.version_id,
                ),
                trace,
            )
        prompt = (
            "Tạo TOÀN BỘ nội dung phiên bản mới của đúng một đơn vị pháp lý.\n"
            "Cây pháp lý chỉ có: THONG_TU, DIEU, KHOAN, DIEM; không tạo cấp "
            "nhỏ hơn DIEM.\n"
            "Nếu yêu cầu dẫn tới b(ii), (iii)... thì đó chỉ là vị trí văn bản "
            "bên trong DIEM b. Hãy sửa đúng vị trí nhưng trả lại đầy đủ DIEM b.\n"
            "Giữ nguyên mọi nội dung ngoài phạm vi yêu cầu. Không tóm tắt, "
            "không tự thêm quy định và không trả riêng đoạn bị thay.\n\n"
            f"ACTION ĐANG THỰC HIỆN: {operation.operation.value}\n"
            f"CHUNK NGUỒN: {operation.source_article_key}\n"
            f"Mã đơn vị phải tạo phiên bản: {resolved_key}\n"
            f"Cấp đơn vị: {operation.resolution_level or 'UNKNOWN'}\n"
            f"Vị trí được văn bản sửa đổi nhắc tới: "
            f"{operation.target.clause_key}\n"
            f"Version hiện hành: {current.version_id}\n\n"
            "Nếu ACTION là ADD nhưng mã đơn vị đã tồn tại, hãy so sánh hai "
            "nội dung. Nếu khác, trả toàn bộ nội dung sau khi cập nhật và "
            "change_applied=true. Nếu tương đương, giữ nguyên toàn bộ nội "
            "dung hiện hành và change_applied=false.\n\n"
            "NỘI DUNG HIỆN HÀNH ĐẦY ĐỦ:\n"
            f"{current.content}\n\n"
            "YÊU CẦU SỬA ĐỔI:\n"
            f"{operation.instruction}\n\n"
            "NỘI DUNG KÈM THEO YÊU CẦU:\n"
            f"{operation.new_content or ''}\n\n"
            f"CỤM TỪ CŨ (nếu có): {operation.old_text or ''}\n"
            f"CỤM TỪ MỚI (nếu có): {operation.new_text or ''}\n"
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "Bạn tạo phiên bản pháp lý toàn vẹn từ nội dung "
                    "hiện hành và yêu cầu sửa đổi. Chỉ trả JSON."
                ),
            },
            {"role": "user", "content": prompt},
        ]
        response: dict[str, Any] | None = None
        error: Exception | None = None
        for attempt in range(2):
            try:
                response = self.hub.complete_json(
                    purpose="legal_content_rewrite",
                    messages=messages,
                    schema=self.SCHEMA,
                )
                trace["model_response"] = response
                response_key = str(
                    response.get("legal_unit_key", "")
                ).strip()
                new_content = str(
                    response.get("full_new_content", "")
                ).strip()
                confidence = float(response.get("confidence", 0))
                change_applied = response.get("change_applied") is True
                if response_key != resolved_key:
                    raise ValueError(
                        "Model Hub trả sai mã đơn vị: "
                        f"{response_key!r}, cần {resolved_key!r}"
                    )
                if not new_content:
                    raise ValueError("Model Hub trả nội dung phiên bản rỗng")
                if (
                    not change_applied
                    and self._comparable_content(new_content)
                    == self._comparable_content(current.content)
                ):
                    error = None
                    break
                if not change_applied or new_content == current.content.strip():
                    raise ValueError("Model Hub chưa áp dụng thay đổi")
                if confidence < 0.75:
                    raise ValueError(
                        f"Độ tin cậy của nội dung mới quá thấp: {confidence}"
                    )
                error = None
                break
            except Exception as caught:
                error = caught
                if attempt == 0:
                    messages.extend(
                        [
                            {
                                "role": "assistant",
                                "content": json.dumps(
                                    response or {},
                                    ensure_ascii=False,
                                ),
                            },
                            {
                                "role": "user",
                                "content": (
                                    "Kết quả trên không hợp lệ: "
                                    f"{caught}. Hãy sửa lại. "
                                    "legal_unit_key bắt buộc chính xác là "
                                    f"{resolved_key}; full_new_content phải là "
                                    "toàn bộ nội dung mới của đơn vị này."
                                ),
                            },
                        ]
                    )
        if error is not None:
            trace.update(
                {
                    "status": "REVIEW_REQUIRED",
                    "reason": str(error),
                }
            )
            return replace(operation, needs_review=True), trace

        assert response is not None
        if not change_applied:
            trace.update(
                {
                    "status": "NO_CHANGE",
                    "model_response": response,
                    "full_new_content": current.content,
                    "reason": "Model Hub xác nhận hai nội dung tương đương",
                }
            )
            return (
                replace(
                    operation,
                    new_content=current.content,
                    needs_review=False,
                    resolved_clause_key=resolved_key,
                    rewrite_method="NO_CHANGE",
                    rewritten_from_version_id=current.version_id,
                ),
                trace,
            )
        trace.update(
            {
                "status": "REWRITTEN",
                "model_response": response,
                "full_new_content": new_content,
            }
        )
        return (
            replace(
                operation,
                new_content=new_content,
                confidence=min(operation.confidence, confidence),
                needs_review=False,
                resolved_clause_key=resolved_key,
                rewrite_method="MODEL_HUB_FULL_UNIT",
                rewritten_from_version_id=current.version_id,
            ),
            trace,
        )
