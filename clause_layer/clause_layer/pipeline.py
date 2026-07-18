from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from .classify import classify_document
from .extract.amendment import (
    KeywordAmendmentAgent,
    LLMContentRewriter,
    extract_amendment_articles,
)
from .extract.llm_segment import LLMAmendmentSegmenter
from .extract.clause import extract_legal_nodes
from .models import DocumentClassification, DocumentKind, LegalNode
from .versioning import InMemoryVersionStore


class LegalCorpusPipeline:
    def __init__(
        self,
        *,
        agent: KeywordAmendmentAgent | None = None,
        segmenter: LLMAmendmentSegmenter | None = None,
        content_rewriter: LLMContentRewriter | None = None,
    ) -> None:
        self.agent = agent or KeywordAmendmentAgent()
        self.segmenter = segmenter
        self.content_rewriter = content_rewriter
        self.store = InMemoryVersionStore()

    @staticmethod
    def _operation_signature(operation: dict[str, Any]) -> str:
        target = operation["target"]
        return json.dumps(
            {
                "operation": operation["operation"],
                "target": target["clause_key"],
                "new_content": operation.get("new_content"),
                "old_text": operation.get("old_text"),
                "new_text": operation.get("new_text"),
            },
            ensure_ascii=False,
            sort_keys=True,
        )

    @staticmethod
    def _amendment_nodes(
        classification: DocumentClassification,
        chunks: list,
    ) -> list[LegalNode]:
        root = LegalNode(
            clause_key=classification.document_code,
            document_code=classification.document_code,
            node_type="THONG_TU",
            label=None,
            title=classification.document_code,
            content="",
            parent_key=None,
            heading_path=(classification.document_code,),
            source_line_start=1,
            source_line_end=1,
        )
        nodes = [root]
        units: dict[str, LegalNode] = {
            classification.document_code: root
        }
        for chunk in chunks:
            article_key = (
                f"{classification.document_code}-D{chunk.article_no}"
            )
            if article_key not in units:
                article = LegalNode(
                    clause_key=article_key,
                    document_code=chunk.document_code,
                    node_type="DIEU",
                    label=chunk.article_no,
                    title=(
                        chunk.title
                        if chunk.action_index is None
                        else f"Điều {chunk.article_no}"
                    ),
                    content=(
                        chunk.content
                        if chunk.action_index is None
                        else ""
                    ),
                    parent_key=classification.document_code,
                    heading_path=(
                        classification.document_code,
                        f"Điều {chunk.article_no}",
                    ),
                    source_line_start=chunk.source_line_start,
                    source_line_end=chunk.source_line_end,
                )
                units[article_key] = article
                nodes.append(article)
            if chunk.action_index is None or not chunk.clause_no:
                continue
            clause_key = f"{article_key}-K{chunk.clause_no}"
            if clause_key not in units:
                clause = LegalNode(
                    clause_key=clause_key,
                    document_code=chunk.document_code,
                    node_type="KHOAN",
                    label=chunk.clause_no,
                    title=f"Khoản {chunk.clause_no}",
                    content="",
                    parent_key=article_key,
                    heading_path=(
                        classification.document_code,
                        f"Điều {chunk.article_no}",
                        f"Khoản {chunk.clause_no}",
                    ),
                    source_line_start=chunk.source_line_start,
                    source_line_end=chunk.source_line_end,
                )
                units[clause_key] = clause
                nodes.append(clause)
            if chunk.point_no:
                point_key = f"{clause_key}-{chunk.point_no}"
                if point_key not in units:
                    point = LegalNode(
                        clause_key=point_key,
                        document_code=chunk.document_code,
                        node_type="DIEM",
                        label=chunk.point_no,
                        title=f"Điểm {chunk.point_no}",
                        content=(
                            f"{chunk.title}\n{chunk.content}"
                        ).strip(),
                        parent_key=clause_key,
                        heading_path=(
                            classification.document_code,
                            f"Điều {chunk.article_no}",
                            f"Khoản {chunk.clause_no}",
                            f"Điểm {chunk.point_no}",
                        ),
                        source_line_start=chunk.source_line_start,
                        source_line_end=chunk.source_line_end,
                    )
                    units[point_key] = point
                    nodes.append(point)
            else:
                clause = units[clause_key]
                content = f"{chunk.title}\n{chunk.content}".strip()
                if content and content not in clause.content:
                    clause.content = (
                        f"{clause.content}\n\n{content}".strip()
                    )
                clause.source_line_start = min(
                    clause.source_line_start,
                    chunk.source_line_start,
                )
                clause.source_line_end = max(
                    clause.source_line_end,
                    chunk.source_line_end,
                )
        return nodes

    def _materialize_referenced_amendment_units(
        self,
        chunks: list,
        *,
        classifications_by_code: dict[str, DocumentClassification],
    ) -> list[LegalNode]:
        """Materialize a cited unit path in an earlier amending circular.

        Later circulars sometimes repeal a Khoản/Điểm of an amending circular
        whose very long Điều could not be segmented reliably.  The explicit
        target returned by the LLM is authoritative for identity; content is
        left empty rather than invented.
        """

        created: list[LegalNode] = []
        for chunk in chunks:
            target_code = chunk.target_context_document_code
            target_classification = classifications_by_code.get(
                target_code or ""
            )
            if (
                target_classification is None
                or target_classification.kind != DocumentKind.AMENDMENT
                or not target_classification.effective_from
                or not chunk.target_context_article_no
            ):
                continue
            article_no = chunk.target_context_article_no.upper()
            article_key = f"{target_code}-D{article_no}"
            specs: list[
                tuple[str, str, str, str | None, tuple[str, ...]]
            ] = [
                (
                    article_key,
                    "DIEU",
                    article_no,
                    target_code,
                    (target_code, f"Điều {article_no}"),
                )
            ]
            if chunk.target_context_clause_no:
                clause_no = chunk.target_context_clause_no.upper()
                clause_key = f"{article_key}-K{clause_no}"
                specs.append(
                    (
                        clause_key,
                        "KHOAN",
                        clause_no,
                        article_key,
                        (
                            target_code,
                            f"Điều {article_no}",
                            f"Khoản {clause_no}",
                        ),
                    )
                )
                if chunk.target_context_point_no:
                    point_no = chunk.target_context_point_no.upper()
                    specs.append(
                        (
                            f"{clause_key}-{point_no}",
                            "DIEM",
                            point_no,
                            clause_key,
                            (
                                target_code,
                                f"Điều {article_no}",
                                f"Khoản {clause_no}",
                                f"Điểm {point_no}",
                            ),
                        )
                    )
            for key, node_type, label, parent_key, heading_path in specs:
                if key in self.store.clauses:
                    continue
                node = LegalNode(
                    clause_key=key,
                    document_code=target_code,
                    node_type=node_type,
                    label=label,
                    title=(
                        f"Điểm {label}"
                        if node_type == "DIEM"
                        else f"Khoản {label}"
                        if node_type == "KHOAN"
                        else f"Điều {label}"
                    ),
                    content="",
                    parent_key=parent_key,
                    heading_path=heading_path,
                    source_line_start=0,
                    source_line_end=0,
                )
                self.store.seed_nodes(
                    [node],
                    effective_from=target_classification.effective_from,
                    created_by=target_code,
                    change_type="AMENDING_PROVISION",
                )
                created.append(node)
        return created

    def run(self, corpus_dir: Path) -> dict[str, Any]:
        paths = sorted(corpus_dir.rglob("*.md"))
        classifications = [classify_document(path) for path in paths]
        classifications_by_code = {
            item.document_code: item for item in classifications
        }
        document_catalog = {
            item.document_code: item.document_title or item.document_code
            for item in classifications
        }
        documents: list[dict[str, Any]] = []
        decisions: list[dict[str, Any]] = []
        applications: list[dict[str, Any]] = []
        issues: list[dict[str, str]] = []
        source_nodes: list[LegalNode] = []
        source_action_chunks: list[dict[str, Any]] = []
        segmentation_traces: list[dict[str, Any]] = []
        content_rewrite_traces: list[dict[str, Any]] = []

        # New circulars establish the initial hierarchy and immutable v1.
        for classification in classifications:
            path = Path(classification.path)
            if classification.kind != DocumentKind.ORIGINAL:
                continue
            markdown = path.read_text(encoding="utf-8")
            nodes = extract_legal_nodes(
                markdown, document_code=classification.document_code
            )
            source_nodes.extend(nodes)
            effective = classification.effective_from
            if effective is None:
                issues.append(
                    {
                        "document": classification.document_code,
                        "issue": "MISSING_EFFECTIVE_DATE_ORIGINAL_NOT_VERSIONED",
                    }
                )
            else:
                self.store.seed_nodes(
                    nodes,
                    effective_from=effective,
                    created_by=classification.document_code,
                )
            documents.append(
                {
                    "document_code": classification.document_code,
                    "kind": classification.kind.value,
                    "path": classification.path,
                    "node_count": len(nodes),
                    "node_types": dict(
                        Counter(node.node_type for node in nodes)
                    ),
                    "clause_keys": [node.clause_key for node in nodes],
                }
            )

        # Consolidated documents are snapshots for QA, never another history
        # source. Count their structure without inserting duplicate versions.
        for classification in classifications:
            if classification.kind != DocumentKind.CONSOLIDATED:
                continue
            markdown = Path(classification.path).read_text(encoding="utf-8")
            nodes = extract_legal_nodes(
                markdown, document_code=classification.document_code
            )
            source_nodes.extend(nodes)
            documents.append(
                {
                    "document_code": classification.document_code,
                    "kind": classification.kind.value,
                    "path": classification.path,
                    "node_count": len(nodes),
                    "node_types": dict(
                        Counter(node.node_type for node in nodes)
                    ),
                    "persisted": False,
                    "reason": "read-only consolidated snapshot",
                }
            )

        amendments = sorted(
            (
                item
                for item in classifications
                if item.kind == DocumentKind.AMENDMENT
            ),
            key=lambda item: (
                item.effective_from or date.max,
                item.subtype == "SUSPENSION",
                int(item.document_code.removeprefix("TT").split("-", 1)[0]),
            ),
        )
        for classification in amendments:
            markdown = Path(classification.path).read_text(encoding="utf-8")
            articles = extract_amendment_articles(
                markdown,
                document_code=classification.document_code,
                source_path=classification.path,
            )
            if self.segmenter:
                segmentation = self.segmenter.segment_document(
                    articles,
                    classification=classification,
                    document_catalog=document_catalog,
                )
                chunks = segmentation.chunks
                segmentation_traces.append(segmentation.trace)
                for warning in segmentation.warnings:
                    issues.append(
                        {
                            "document": classification.document_code,
                            "issue": warning,
                        }
                    )
            else:
                chunks = articles
            source_nodes.extend(
                self._amendment_nodes(classification, chunks)
            )
            source_action_chunks.extend(
                {
                    "chunk_key": chunk.action_chunk_key,
                    "legal_unit_key": chunk.clause_key,
                    "document_code": chunk.document_code,
                    "article_no": chunk.article_no,
                    "source_clause_no": chunk.clause_no,
                    "source_point_no": chunk.point_no,
                    "action_index": chunk.action_index,
                    "title": chunk.title,
                    "content": chunk.content,
                    "source_path": chunk.source_path,
                    "source_line_start": chunk.source_line_start,
                    "source_line_end": chunk.source_line_end,
                    "target_document_code": (
                        chunk.target_context_document_code
                    ),
                    "target_article_no": (
                        chunk.target_context_article_no
                    ),
                    "target_clause_no": (
                        chunk.target_context_clause_no
                    ),
                    "target_point_no": (
                        chunk.target_context_point_no
                    ),
                    "shared_span_group": chunk.shared_span_group,
                }
                for chunk in chunks
                if chunk.action_chunk_key is not None
            )
            if classification.effective_from:
                self.store.seed_nodes(
                    self._amendment_nodes(classification, chunks),
                    effective_from=classification.effective_from,
                    created_by=classification.document_code,
                    change_type="AMENDING_PROVISION",
                )
            else:
                issues.append(
                    {
                        "document": classification.document_code,
                        "issue": "MISSING_EFFECTIVE_DATE_AMENDMENT",
                    }
                )
            source_nodes.extend(
                self._materialize_referenced_amendment_units(
                    chunks,
                    classifications_by_code=classifications_by_code,
                )
            )
            documents.append(
                {
                    "document_code": classification.document_code,
                    "kind": classification.kind.value,
                    "path": classification.path,
                    "article_chunk_count": len(chunks),
                    "article_chunk_keys": [
                        chunk.action_chunk_key or chunk.clause_key
                        for chunk in chunks
                    ],
                    "action_chunk_count": sum(
                        chunk.action_index is not None for chunk in chunks
                    ),
                    "fallback_article_chunk_count": sum(
                        chunk.action_index is None for chunk in chunks
                    ),
                }
            )

            chunks_by_article: dict[str, list] = {}
            for chunk in chunks:
                chunks_by_article.setdefault(chunk.article_no, []).append(
                    chunk
                )
            for article in articles:
                article_chunks = chunks_by_article.get(
                    article.article_no,
                    [article],
                )
                action_decisions = [
                    self.agent.analyze(
                        chunk,
                        classification=classification,
                        lookup=self.store,
                    )
                    for chunk in article_chunks
                ]
                selected_decisions = action_decisions
                if any(
                    chunk.action_index is not None
                    for chunk in article_chunks
                ):
                    baseline = self.agent.analyze(
                        article,
                        classification=classification,
                        lookup=self.store,
                    )
                    action_signatures = [
                        self._operation_signature(operation.to_dict())
                        for decision in action_decisions
                        for operation in decision.operations
                    ]
                    baseline_signatures = [
                        self._operation_signature(operation.to_dict())
                        for operation in baseline.operations
                    ]
                    if action_signatures != baseline_signatures:
                        # Overlapping LLM chunks may intentionally split one
                        # source sentence into several independent actions.
                        # Prefer the richer result only for an actual overlap;
                        # otherwise retain whole-Điều fallback.
                        span_groups = [
                            chunk.shared_span_group
                            for chunk in article_chunks
                            if chunk.shared_span_group
                        ]
                        has_overlap = any(
                            span_groups.count(group) > 1
                            for group in set(span_groups)
                        )
                        action_operations = [
                            operation
                            for decision in action_decisions
                            for operation in decision.operations
                        ]
                        all_action_targets_exact = bool(
                            action_operations
                        ) and all(
                            not operation.needs_review
                            and operation.resolved_clause_key
                            == operation.target.clause_key
                            for operation in action_operations
                        )
                        if not (
                            has_overlap
                            and len(action_signatures)
                            >= len(baseline_signatures)
                            and all_action_targets_exact
                        ):
                            selected_decisions = [baseline]
                        issues.append(
                            {
                                "document": classification.document_code,
                                "article": article.clause_key,
                                "issue": (
                                    "ACTION_RECONCILIATION_MISMATCH: "
                                    f"action={len(action_signatures)}, "
                                    f"article={len(baseline_signatures)}, "
                                    "selected="
                                    f"{'action' if selected_decisions is action_decisions else 'article'}"
                                ),
                            }
                        )
                for decision in selected_decisions:
                    for issue in decision.issues:
                        issues.append(
                            {
                                "document": classification.document_code,
                                "article": decision.source_article_key,
                                "issue": issue,
                            }
                        )
                    if self.content_rewriter:
                        rewritten_operations = []
                        results = []
                        for operation in decision.operations:
                            rewritten, rewrite_trace = (
                                self.content_rewriter.rewrite(
                                    operation,
                                    lookup=self.store,
                                )
                            )
                            rewritten_operations.append(rewritten)
                            content_rewrite_traces.append(rewrite_trace)
                            results.extend(
                                self.store.apply_operations([rewritten])
                            )
                        decision.operations = rewritten_operations
                    else:
                        results = self.store.apply_operations(
                            decision.operations
                        )
                    decisions.append(decision.to_dict())
                    applications.extend(
                        result.to_dict() for result in results
                    )

        kind_counts = Counter(item.kind.value for item in classifications)
        application_counts = Counter(item["status"] for item in applications)
        snapshot = self.store.snapshot()
        summary = {
            "file_count": len(paths),
            "classification_counts": dict(kind_counts),
            "original_clause_count": sum(
                1
                for document in documents
                if document["kind"] == DocumentKind.ORIGINAL.value
                for _ in document.get("clause_keys", [])
            ),
            "amendment_article_chunk_count": sum(
                document.get("article_chunk_count", 0)
                for document in documents
            ),
            "amendment_action_chunk_count": sum(
                document.get("action_chunk_count", 0)
                for document in documents
            ),
            "amendment_fallback_article_chunk_count": sum(
                document.get("fallback_article_chunk_count", 0)
                for document in documents
            ),
            "agent_decision_count": len(decisions),
            "operation_count": len(applications),
            "application_counts": dict(application_counts),
            "agent_issue_count": len(issues),
            "review_required_count": application_counts.get(
                "REVIEW_REQUIRED", 0
            ),
            "review_issue_count": len(issues)
            + application_counts.get("REVIEW_REQUIRED", 0),
            "stored_clause_count": len(snapshot["clauses"]),
            "stored_version_count": len(snapshot["versions"]),
            "relation_count": len(snapshot["relations"]),
            "content_rewrite_counts": dict(
                Counter(
                    item["status"] for item in content_rewrite_traces
                )
            ),
            "source_chunk_count": sum(
                node.node_type != "THONG_TU" for node in source_nodes
            )
            + len(source_action_chunks),
        }
        return {
            "summary": summary,
            "classifications": [
                classification.to_dict()
                for classification in classifications
            ],
            "documents": documents,
            "agent_decisions": decisions,
            "applications": applications,
            "issues": issues,
            "segmentation_traces": segmentation_traces,
            "content_rewrite_traces": content_rewrite_traces,
            "store": snapshot,
            "source_nodes": [node.to_dict() for node in source_nodes],
            "source_action_chunks": source_action_chunks,
        }


def write_report(result: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    sections = {
        "summary.json": result["summary"],
        "classifications.json": result["classifications"],
        "documents.json": result["documents"],
        "agent-trace.json": result["agent_decisions"],
        "applications.json": result["applications"],
        "issues.json": result["issues"],
        "segmentation-trace.json": result.get(
            "segmentation_traces", []
        ),
        "action-chunks.json": result.get("source_action_chunks", []),
        "content-rewrite-trace.json": result.get(
            "content_rewrite_traces", []
        ),
        "version-store.json": result["store"],
    }
    for name, value in sections.items():
        (output_dir / name).write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    summary = result["summary"]
    report = [
        "# Legal corpus pipeline run",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Markdown files | {summary['file_count']} |",
        f"| Đơn vị từ thông tư gốc | {summary['original_clause_count']} |",
        f"| Chunk thao tác do LLM tách | {summary.get('amendment_action_chunk_count', 0)} |",
        f"| Điều dùng phương án dự phòng | {summary.get('amendment_fallback_article_chunk_count', 0)} |",
        f"| Kết quả agent sau đối chiếu | {summary['agent_decision_count']} |",
        f"| Thao tác đề xuất | {summary['operation_count']} |",
        f"| Đã áp dụng | {summary['application_counts'].get('APPLIED', 0)} |",
        f"| Cần rà soát | {summary['review_required_count']} |",
        f"| Cảnh báo trích xuất | {summary['agent_issue_count']} |",
        f"| Phiên bản đã lưu | {summary['stored_version_count']} |",
        f"| Chunk nguồn | {summary['source_chunk_count']} |",
        "",
        "## Classification",
        "",
        "| Document | Kind | Subtype | Effective from |",
        "|---|---|---|---|",
    ]
    for item in result["classifications"]:
        report.append(
            f"| {item['document_code']} | {item['kind']} | "
            f"{item.get('subtype') or ''} | "
            f"{item.get('effective_from') or ''} |"
        )
    report.extend(
        [
            "",
            "## Operations held for review",
            "",
            "| Điều nguồn | Thao tác | Đích | Lý do |",
            "|---|---|---|---|",
        ]
    )
    for item in result["applications"]:
        if item["status"] != "REVIEW_REQUIRED":
            continue
        operation = item["operation"]
        report.append(
            f"| {operation['source_article_key']} | "
            f"{operation['operation']} | "
            f"{operation['target']['clause_key']} | "
            f"{item.get('issue') or ''} |"
        )
    report.extend(
        [
            "",
            "Xem `agent-trace.json` để kiểm tra dấu vết truy vấn và "
            "`version-store.json` để kiểm tra toàn bộ lịch sử phiên bản.",
            "",
        ]
    )
    (output_dir / "run-report.md").write_text(
        "\n".join(report), encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus_dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = LegalCorpusPipeline().run(args.corpus_dir)
    write_report(result, args.output)
    print(json.dumps(result["summary"], ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
