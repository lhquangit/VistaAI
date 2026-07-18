from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from clause_layer.classify import classify_document
from clause_layer.extract.amendment import (
    KeywordAmendmentAgent,
    LLMContentRewriter,
    extract_amendment_articles,
)
from clause_layer.extract.llm_segment import LLMAmendmentSegmenter
from clause_layer.extract.clause import extract_legal_nodes
from clause_layer.models import (
    AmendmentArticleChunk,
    AmendmentOperation,
    AmendmentType,
    DocumentClassification,
    DocumentKind,
    LegalNode,
    TargetRef,
)
from clause_layer.pipeline import LegalCorpusPipeline
from clause_layer.versioning import InMemoryVersionStore


CORPUS = Path(__file__).resolve().parents[2] / "data" / "nha_nuoc"


class FakeModelHub:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls: list[dict] = []

    def complete_json(self, **kwargs: dict) -> dict:
        self.calls.append(kwargs)
        return self.payload


class FakeSequenceModelHub:
    def __init__(self, payloads: list[dict]) -> None:
        self.payloads = payloads
        self.calls: list[dict] = []

    def complete_json(self, **kwargs: dict) -> dict:
        self.calls.append(kwargs)
        return self.payloads[len(self.calls) - 1]


@pytest.fixture(scope="module")
def pipeline_result() -> dict:
    return LegalCorpusPipeline().run(CORPUS)


def test_classifier_uses_three_distinct_document_kinds() -> None:
    classifications = [
        classify_document(path) for path in sorted(CORPUS.glob("*.md"))
    ]

    assert Counter(item.kind for item in classifications) == {
        DocumentKind.ORIGINAL: 8,
        DocumentKind.AMENDMENT: 6,
        DocumentKind.CONSOLIDATED: 5,
    }
    assert len({item.document_code for item in classifications}) == 19


def test_classifier_keeps_source_title_and_target_reference() -> None:
    classification = classify_document(
        CORPUS / "Thong_tu_06-2023-TT-NHNN.md"
    )

    assert classification.document_title
    assert "Thông tư số 06/2023/TT-NHNN" in classification.document_title
    assert classification.target_document_codes == ("TT39-2016",)
    assert "39/2016/TT-NHNN" in classification.target_document_references[0]


def test_original_is_split_to_article_clause_and_point() -> None:
    path = CORPUS / "33-2012-TT-NHNN.md"
    classification = classify_document(path)
    nodes = extract_legal_nodes(
        path.read_text(encoding="utf-8"),
        document_code=classification.document_code,
    )
    by_key = {node.clause_key: node for node in nodes}

    point = next(node for node in nodes if node.node_type == "DIEM")
    assert classification.kind == DocumentKind.ORIGINAL
    assert by_key[point.parent_key].node_type == "KHOAN"
    assert by_key[by_key[point.parent_key].parent_key].node_type == "DIEU"
    assert point.clause_key.startswith(f"{classification.document_code}-D")
    assert "-K" in point.clause_key


def test_amendment_is_chunked_only_by_its_own_articles() -> None:
    path = CORPUS / "Thong_tu_06-2023-TT-NHNN.md"
    classification = classify_document(path)
    chunks = extract_amendment_articles(
        path.read_text(encoding="utf-8"),
        document_code=classification.document_code,
        source_path=str(path),
    )

    assert classification.kind == DocumentKind.AMENDMENT
    assert [chunk.clause_key for chunk in chunks] == [
        "TT6-2023-D1",
        "TT6-2023-D2",
        "TT6-2023-D3",
        "TT6-2023-D4",
    ]


def test_llm_segmenter_does_not_promote_quoted_target_number() -> None:
    article = AmendmentArticleChunk(
        clause_key="TT99-2026-D1",
        document_code="TT99-2026",
        article_no="1",
        title="Điều 1. Sửa đổi, bổ sung một số điều",
        content=(
            "1. Điều chỉnh, bổ sung khoản 2 Điều 1 như sau:\n"
            '"2. Nội dung thay thế của khoản đích."\n'
            "2. Bổ sung khoản 3 Điều 3 như sau:\n"
            '"3. Nội dung bổ sung của khoản đích."'
        ),
        source_path="sample.md",
        source_line_start=10,
        source_line_end=14,
    )
    classification = DocumentClassification(
        path="sample.md",
        document_code="TT99-2026",
        kind=DocumentKind.AMENDMENT,
        effective_from=date(2026, 1, 1),
        target_document_codes=("TT1-2020",),
    )
    hub = FakeModelHub(
        {
            "article_no": "1",
            "actions": [
                {
                    "action_index": 1,
                    "source_clause_no": "1",
                    "source_point_no": None,
                    "start_line": 2,
                    "end_line": 3,
                    "context_line_numbers": [],
                    "target_context_article_no": "1",
                    "target_context_clause_no": "2",
                    "reason": "Khoản nguồn 1 và phần trích dẫn",
                },
                {
                    "action_index": 2,
                    "source_clause_no": "2",
                    "source_point_no": None,
                    "start_line": 4,
                    "end_line": 5,
                    "context_line_numbers": [],
                    "target_context_article_no": "3",
                    "target_context_clause_no": "3",
                    "reason": "Khoản nguồn 2 và phần trích dẫn",
                },
            ],
            "warnings": [],
        }
    )

    result = LLMAmendmentSegmenter(hub).segment_document(
        [article],
        classification=classification,
    )

    assert [chunk.clause_key for chunk in result.chunks] == [
        "TT99-2026-D1",
        "TT99-2026-D1",
    ]
    assert [chunk.action_chunk_key for chunk in result.chunks] == [
        "chunk:TT99-2026-D1:001",
        "chunk:TT99-2026-D1:002",
    ]
    assert [chunk.clause_no for chunk in result.chunks] == ["1", "2"]
    assert result.chunks[0].title.startswith("1. Điều chỉnh")
    assert result.chunks[0].content == '"2. Nội dung thay thế của khoản đích."'
    assert not result.warnings
    assert hub.calls[0]["purpose"] == "legal_amendment_segmentation"


def test_invalid_llm_line_coverage_falls_back_to_whole_article() -> None:
    article = AmendmentArticleChunk(
        clause_key="TT99-2026-D1",
        document_code="TT99-2026",
        article_no="1",
        title="Điều 1. Sửa đổi",
        content="1. Sửa đổi Điều 2.\nDòng bắt buộc không được bỏ sót.",
        source_path="sample.md",
        source_line_start=10,
        source_line_end=12,
    )
    classification = DocumentClassification(
        path="sample.md",
        document_code="TT99-2026",
        kind=DocumentKind.AMENDMENT,
        effective_from=date(2026, 1, 1),
    )
    hub = FakeModelHub(
        {
            "article_no": "1",
            "actions": [
                {
                    "action_index": 1,
                    "source_clause_no": "1",
                    "source_point_no": None,
                    "start_line": 4,
                    "end_line": 4,
                    "context_line_numbers": [],
                    "target_context_article_no": "2",
                    "target_context_clause_no": None,
                    "reason": "Bỏ sót L003",
                }
            ],
            "warnings": [],
        }
    )

    result = LLMAmendmentSegmenter(hub).segment_document(
        [article],
        classification=classification,
    )

    assert result.chunks == [article]
    assert "invalid span" in result.warnings[0]


def test_llm_returns_nested_action_chunks_with_source_clause_keys() -> None:
    article = AmendmentArticleChunk(
        clause_key="TT99-2026-D1",
        document_code="TT99-2026",
        article_no="1",
        title="Điều 1. Sửa đổi một số điều",
        content=(
            "1. Sửa điểm c khoản 6 và bổ sung khoản 12 Điều 2:\n"
            "a) Sửa điểm c khoản 6 như sau:\n"
            "> c) Nội dung mới.\n"
            "b) Bổ sung khoản 12 như sau:\n"
            "> 12. Nội dung bổ sung."
        ),
        source_path="sample.md",
        source_line_start=20,
        source_line_end=25,
    )
    classification = DocumentClassification(
        path="sample.md",
        document_code="TT99-2026",
        kind=DocumentKind.AMENDMENT,
        effective_from=date(2026, 1, 1),
        target_document_codes=("TT1-2020",),
    )
    hub = FakeModelHub(
        {
            "article_no": "1",
            "actions": [
                {
                    "action_index": 1,
                    "source_clause_no": "1",
                    "source_point_no": "a",
                    "start_line": 3,
                    "end_line": 4,
                    "context_line_numbers": [2],
                    "target_context_article_no": "2",
                    "target_context_clause_no": "6",
                    "reason": "Action tại điểm nguồn a",
                },
                {
                    "action_index": 2,
                    "source_clause_no": "1",
                    "source_point_no": "b",
                    "start_line": 5,
                    "end_line": 6,
                    "context_line_numbers": [2],
                    "target_context_article_no": "2",
                    "target_context_clause_no": None,
                    "reason": "Action tại điểm nguồn b",
                },
            ],
            "warnings": [],
        }
    )

    result = LLMAmendmentSegmenter(hub).segment_document(
        [article],
        classification=classification,
    )

    assert [chunk.action_chunk_key for chunk in result.chunks] == [
        "chunk:TT99-2026-D1:001",
        "chunk:TT99-2026-D1:002",
    ]
    assert [chunk.point_no for chunk in result.chunks] == ["A", "B"]
    assert result.chunks[0].target_context_article_no == "2"
    assert result.chunks[0].target_context_clause_no == "6"


def test_overlapping_action_chunks_split_two_repeal_targets() -> None:
    article = AmendmentArticleChunk(
        clause_key="TT12-2024-D4",
        document_code="TT12-2024",
        article_no="4",
        title="Điều 4. Điều khoản thi hành",
        content=(
            "2. Bãi bỏ khoản 8, điểm b khoản 9 Điều 1 "
            "Thông tư số 06/2023/TT-NHNN."
        ),
        source_path="sample.md",
        source_line_start=1,
        source_line_end=2,
    )
    classification = DocumentClassification(
        path="sample.md",
        document_code="TT12-2024",
        kind=DocumentKind.AMENDMENT,
        effective_from=date(2024, 7, 1),
        target_document_codes=("TT6-2023",),
    )
    hub = FakeModelHub(
        {
            "article_no": "4",
            "actions": [
                {
                    "action_index": 1,
                    "source_clause_no": "2",
                    "source_point_no": None,
                    "start_line": 2,
                    "end_line": 2,
                    "context_line_numbers": [],
                    "target_context_document_code": "TT6-2023",
                    "target_context_article_no": "1",
                    "target_context_clause_no": "8",
                    "target_context_point_no": None,
                    "shared_span_group": "repeal-L002",
                    "reason": "Bãi bỏ Khoản 8",
                },
                {
                    "action_index": 2,
                    "source_clause_no": "2",
                    "source_point_no": None,
                    "start_line": 2,
                    "end_line": 2,
                    "context_line_numbers": [],
                    "target_context_document_code": "TT6-2023",
                    "target_context_article_no": "1",
                    "target_context_clause_no": "9",
                    "target_context_point_no": "B",
                    "shared_span_group": "repeal-L002",
                    "reason": "Bãi bỏ Điểm b Khoản 9",
                },
            ],
            "warnings": [],
        }
    )
    segmentation = LLMAmendmentSegmenter(hub).segment_document(
        [article],
        classification=classification,
    )
    store = InMemoryVersionStore()
    store.seed_nodes(
        [
            LegalNode(
                clause_key="TT6-2023-D1-K8",
                document_code="TT6-2023",
                node_type="KHOAN",
                label="8",
                title="Khoản 8",
                content="Nội dung Khoản 8.",
                parent_key="TT6-2023-D1",
                heading_path=("TT6-2023", "Điều 1", "Khoản 8"),
                source_line_start=1,
                source_line_end=1,
            ),
            LegalNode(
                clause_key="TT6-2023-D1-K9-B",
                document_code="TT6-2023",
                node_type="DIEM",
                label="B",
                title="Điểm b",
                content="Nội dung Điểm b.",
                parent_key="TT6-2023-D1-K9",
                heading_path=(
                    "TT6-2023",
                    "Điều 1",
                    "Khoản 9",
                    "Điểm b",
                ),
                source_line_start=1,
                source_line_end=1,
            ),
        ],
        effective_from=date(2023, 9, 1),
        created_by="TT6-2023",
    )
    decisions = [
        KeywordAmendmentAgent().analyze(
            chunk,
            classification=classification,
            lookup=store,
        )
        for chunk in segmentation.chunks
    ]

    assert len(segmentation.chunks) == 2
    assert (
        segmentation.chunks[0].source_line_start
        == segmentation.chunks[1].source_line_start
    )
    assert [
        operation.target.clause_key
        for decision in decisions
        for operation in decision.operations
    ] == [
        "TT6-2023-D1-K8",
        "TT6-2023-D1-K9-B",
    ]


def test_full_corpus_versions_and_traces_every_amendment_article(
    pipeline_result: dict,
) -> None:
    summary = pipeline_result["summary"]

    assert summary["file_count"] == 19
    assert summary["amendment_article_chunk_count"] == 31
    assert summary["agent_decision_count"] == 31
    assert summary["application_counts"] == {
        "APPLIED": 102,
        "REVIEW_REQUIRED": 3,
    }
    for decision in pipeline_result["agent_decisions"]:
        assert decision["source_article_key"]
        lookup_keys = {
            lookup["clause_key"] for lookup in decision["lookups"]
        }
        assert {
            operation["target"]["clause_key"]
            for operation in decision["operations"]
        } <= lookup_keys


def test_one_amendment_chunk_can_emit_many_ordered_actions(
    pipeline_result: dict,
) -> None:
    decision = next(
        item
        for item in pipeline_result["agent_decisions"]
        if item["source_article_key"] == "TT6-2023-D1"
    )

    assert len(decision["operations"]) == 64
    assert [
        (
            item["operation"],
            item["target"]["clause_key"],
        )
        for item in decision["operations"][:3]
    ] == [
        ("AMEND", "TT39-2016-D2-K6-C"),
        ("ADD", "TT39-2016-D2-K12"),
        ("AMEND", "TT39-2016-D8"),
    ]


def test_resolution_walks_from_nested_point_to_first_existing_ancestor(
    pipeline_result: dict,
) -> None:
    decision = next(
        item
        for item in pipeline_result["agent_decisions"]
        if item["source_article_key"] == "TT12-2024-D1"
    )
    lookups = [
        item
        for item in decision["lookups"]
        if item["requested_clause_key"] == "TT39-2016-D22-K2-B-II"
    ]

    assert [
        (item["sequence"], item["clause_key"], item["found"], item["selected"])
        for item in lookups
    ] == [
        (1, "TT39-2016-D22-K2-B-II", False, False),
        (2, "TT39-2016-D22-K2-B", True, True),
    ]


def test_model_hub_rewrites_full_diem_from_current_version() -> None:
    store = InMemoryVersionStore()
    store.seed_nodes(
        [
            LegalNode(
                clause_key="TT39-2016-D22-K2-B",
                document_code="TT39-2016",
                node_type="DIEM",
                label="B",
                title="Điểm b",
                content=(
                    "(i) Nội dung giữ nguyên.\n"
                    "(ii) Nội dung cũ.\n"
                    "(iii) Nội dung cũng giữ nguyên."
                ),
                parent_key="TT39-2016-D22-K2",
                heading_path=(
                    "TT39-2016",
                    "Điều 22",
                    "Khoản 2",
                    "Điểm b",
                ),
                source_line_start=1,
                source_line_end=3,
            )
        ],
        effective_from=date(2017, 3, 15),
        created_by="TT39-2016",
    )
    hub = FakeModelHub(
        {
            "legal_unit_key": "TT39-2016-D22-K2-B",
            "full_new_content": (
                "(i) Nội dung giữ nguyên.\n"
                "(ii) Nội dung mới.\n"
                "(iii) Nội dung cũng giữ nguyên."
            ),
            "change_applied": True,
            "confidence": 0.97,
            "summary": "Đã sửa mục (ii), giữ nguyên phần còn lại.",
        }
    )
    operation = AmendmentOperation(
        operation=AmendmentType.AMEND,
        target=TargetRef("TT39-2016", "22", "2", "B-II"),
        created_by_document="TT12-2024",
        source_article_key="chunk:TT12-2024-D1:001",
        source_unit_key="TT12-2024-D1",
        effective_from=date(2024, 7, 1),
        instruction="Sửa đổi điểm b(ii) khoản 2 như sau:",
        new_content="(ii) Nội dung mới.",
        needs_review=True,
        resolved_clause_key="TT39-2016-D22-K2-B",
        resolution_level="DIEM",
    )

    rewritten, trace = LLMContentRewriter(hub).rewrite(
        operation,
        lookup=store,
    )
    application = store.apply_operations([rewritten])[0]

    prompt = hub.calls[0]["messages"][-1]["content"]
    assert "NỘI DUNG HIỆN HÀNH ĐẦY ĐỦ" in prompt
    assert "(i) Nội dung giữ nguyên." in prompt
    assert "Sửa đổi điểm b(ii)" in prompt
    assert rewritten.target.clause_key == "TT39-2016-D22-K2-B-II"
    assert rewritten.resolved_clause_key == "TT39-2016-D22-K2-B"
    assert rewritten.rewrite_method == "MODEL_HUB_FULL_UNIT"
    assert not rewritten.needs_review
    assert trace["original_version_id"] == "CV-TT39-2016-D22-K2-B-V1"
    assert application.status == "APPLIED"
    assert application.version_id == "CV-TT39-2016-D22-K2-B-V2"
    assert store.current("TT39-2016-D22-K2-B").content == (
        "(i) Nội dung giữ nguyên.\n"
        "(ii) Nội dung mới.\n"
        "(iii) Nội dung cũng giữ nguyên."
    )
    assert "TT39-2016-D22-K2-B-II" not in store.clauses


def test_full_unit_rewrite_retries_wrong_key_and_accepts_corrected_result() -> None:
    store = InMemoryVersionStore()
    store.seed_nodes(
        [
            LegalNode(
                clause_key="TT39-2016-D24-K2",
                document_code="TT39-2016",
                node_type="KHOAN",
                label="2",
                title="Khoản 2",
                content="Nội dung hiện hành.",
                parent_key="TT39-2016-D24",
                heading_path=("TT39-2016", "Điều 24", "Khoản 2"),
                source_line_start=1,
                source_line_end=1,
            )
        ],
        effective_from=date(2017, 3, 15),
        created_by="TT39-2016",
    )
    hub = FakeSequenceModelHub(
        [
            {
                "legal_unit_key": "TT39-2016-D24",
                "full_new_content": "Nội dung mới.",
                "change_applied": True,
                "confidence": 0.9,
                "summary": "",
            },
            {
                "legal_unit_key": "TT39-2016-D24-K2",
                "full_new_content": "Nội dung mới.",
                "change_applied": True,
                "confidence": 0.9,
                "summary": "",
            },
        ]
    )
    operation = AmendmentOperation(
        operation=AmendmentType.AMEND,
        target=TargetRef("TT39-2016", "24", "2"),
        created_by_document="TT6-2023",
        source_article_key="chunk:TT6-2023-D1:015",
        effective_from=date(2023, 9, 1),
        instruction="Sửa đổi Khoản 2 Điều 24 như sau:",
        new_content="Nội dung mới.",
        resolved_clause_key="TT39-2016-D24-K2",
        resolution_level="KHOAN",
    )

    rewritten, trace = LLMContentRewriter(hub).rewrite(
        operation,
        lookup=store,
    )

    assert len(hub.calls) == 2
    assert "legal_unit_key bắt buộc chính xác" in (
        hub.calls[1]["messages"][-1]["content"]
    )
    assert rewritten.rewrite_method == "MODEL_HUB_FULL_UNIT"
    assert trace["status"] == "REWRITTEN"


def test_identical_full_unit_content_is_no_change_not_review() -> None:
    store = InMemoryVersionStore()
    store.seed_nodes(
        [
            LegalNode(
                clause_key="TT39-2016-D8-K4",
                document_code="TT39-2016",
                node_type="KHOAN",
                label="4",
                title="Khoản 4",
                content="Để mua vàng miếng.",
                parent_key="TT39-2016-D8",
                heading_path=("TT39-2016", "Điều 8", "Khoản 4"),
                source_line_start=1,
                source_line_end=1,
            )
        ],
        effective_from=date(2017, 3, 15),
        created_by="TT39-2016",
    )
    hub = FakeModelHub({})
    operation = AmendmentOperation(
        operation=AmendmentType.AMEND,
        target=TargetRef("TT39-2016", "8", "4"),
        created_by_document="TT6-2023",
        source_article_key="chunk:TT6-2023-D1:004",
        effective_from=date(2023, 9, 1),
        instruction="Sửa đổi Điều 8 như sau:",
        new_content="4. Để mua vàng miếng.",
        resolved_clause_key="TT39-2016-D8-K4",
        resolution_level="KHOAN",
    )

    rewritten, trace = LLMContentRewriter(hub).rewrite(
        operation,
        lookup=store,
    )
    application = store.apply_operations([rewritten])[0]

    assert not hub.calls
    assert trace["status"] == "NO_CHANGE"
    assert application.status == "NO_CHANGE"
    assert len(store.versions["TT39-2016-D8-K4"]) == 1


def test_existing_add_is_compared_and_creates_new_version_when_different() -> None:
    store = InMemoryVersionStore()
    store.seed_nodes(
        [
            LegalNode(
                clause_key="TT39-2016-D26-K5",
                document_code="TT39-2016",
                node_type="KHOAN",
                label="5",
                title="Khoản 5",
                content="Nội dung hiện hành từ Thông tư 06.",
                parent_key="TT39-2016-D26",
                heading_path=("TT39-2016", "Điều 26", "Khoản 5"),
                source_line_start=1,
                source_line_end=1,
            )
        ],
        effective_from=date(2023, 9, 1),
        created_by="TT6-2023",
    )
    hub = FakeModelHub(
        {
            "legal_unit_key": "TT39-2016-D26-K5",
            "full_new_content": "Nội dung cập nhật theo Thông tư 12.",
            "change_applied": True,
            "confidence": 0.95,
            "summary": "Nội dung khác và đã được cập nhật.",
        }
    )
    operation = AmendmentOperation(
        operation=AmendmentType.ADD,
        target=TargetRef("TT39-2016", "26", "5"),
        created_by_document="TT12-2024",
        source_article_key="chunk:TT12-2024-D1:008",
        source_unit_key="TT12-2024-D1",
        effective_from=date(2024, 7, 1),
        instruction="Bổ sung Khoản 5 như sau:",
        new_content="Nội dung cập nhật theo Thông tư 12.",
        resolved_clause_key="TT39-2016-D26-K5",
        resolution_level="KHOAN",
    )

    rewritten, trace = LLMContentRewriter(hub).rewrite(
        operation,
        lookup=store,
    )
    application = store.apply_operations([rewritten])[0]

    assert "ACTION ĐANG THỰC HIỆN: ADD" in (
        hub.calls[0]["messages"][-1]["content"]
    )
    assert trace["status"] == "REWRITTEN"
    assert application.status == "APPLIED"
    assert application.version_id == "CV-TT39-2016-D26-K5-V2"
    assert store.current("TT39-2016-D26-K5").content == (
        "Nội dung cập nhật theo Thông tư 12."
    )


def test_amendment_creates_new_version_with_lineage(
    pipeline_result: dict,
) -> None:
    versions = [
        version
        for version in pipeline_result["store"]["versions"]
        if version["clause_key"] == "TT39-2016-D22-K3"
    ]

    assert [(item["version_no"], item["status"]) for item in versions] == [
        (1, "SUPERSEDED"),
        (2, "ACTIVE"),
    ]
    assert versions[1]["previous_version_id"] == versions[0]["version_id"]
    assert versions[1]["created_by_document"] == "TT52-2025"


def test_added_subtree_keeps_empty_structural_parent(
    pipeline_result: dict,
) -> None:
    clauses = {
        clause["clause_key"]: clause
        for clause in pipeline_result["store"]["clauses"]
    }

    assert clauses["TT39-2016-D32A"]["node_type"] == "DIEU"
    assert clauses["TT39-2016-D32A"]["content"] == ""
    assert clauses["TT39-2016-D32A-K1"]["parent_key"] == "TT39-2016-D32A"


def test_same_day_add_then_suspend_is_preserved_in_history(
    pipeline_result: dict,
) -> None:
    versions = [
        version
        for version in pipeline_result["store"]["versions"]
        if version["clause_key"] == "TT39-2016-D8-K8"
    ]

    assert len(versions) == 1
    assert versions[0]["created_by_document"] == "TT6-2023"
    assert versions[0]["status"] == "SUSPENDED"
    assert versions[0]["effective_from"] == versions[0]["effective_to"]


def test_ambiguous_targets_are_held_for_review(
    pipeline_result: dict,
) -> None:
    reviewed = {
        application["operation"]["target"]["clause_key"]: application["issue"]
        for application in pipeline_result["applications"]
        if application["status"] == "REVIEW_REQUIRED"
    }

    assert reviewed == {
        "TT39-2016-D22-K2-B-II": "AGENT_LOW_CONFIDENCE_OR_LOOKUP",
        "TT39-2016-D26-K5": "ADD_TARGET_ALREADY_EXISTS",
        "TT6-2023-D1-K8-B": "AGENT_LOW_CONFIDENCE_OR_LOOKUP",
    }
