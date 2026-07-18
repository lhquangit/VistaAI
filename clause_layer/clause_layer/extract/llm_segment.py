from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..classify import TT_CODE_RE, canonical_document_code
from ..models import AmendmentArticleChunk, DocumentClassification


class StructuredModelHub(Protocol):
    def complete_json(
        self,
        *,
        purpose: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
    ) -> dict[str, Any]: ...


SEGMENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "article_no": {"type": "string"},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action_index": {"type": "integer"},
                    "source_clause_no": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "source_point_no": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "start_line": {
                        "type": "integer",
                        "minimum": 1,
                    },
                    "end_line": {
                        "type": "integer",
                        "minimum": 1,
                    },
                    "context_line_numbers": {
                        "type": "array",
                        "items": {"type": "integer"},
                    },
                    "target_context_article_no": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "target_context_document_code": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "target_context_clause_no": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "target_context_point_no": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "shared_span_group": {
                        "anyOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    },
                    "reason": {"type": "string"},
                },
                "required": [
                    "action_index",
                    "source_clause_no",
                    "source_point_no",
                    "start_line",
                    "end_line",
                    "context_line_numbers",
                    "target_context_document_code",
                    "target_context_article_no",
                    "target_context_clause_no",
                    "target_context_point_no",
                    "shared_span_group",
                    "reason",
                ],
                "additionalProperties": False,
            },
        },
        "warnings": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": [
        "article_no",
        "actions",
        "warnings",
    ],
    "additionalProperties": False,
}


@dataclass
class SegmentationResult:
    chunks: list[AmendmentArticleChunk] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)


class LLMAmendmentSegmenter:
    """Split each amending Article into validated, source-keyed actions."""

    def __init__(
        self,
        hub: StructuredModelHub,
        *,
        max_workers: int = 4,
    ) -> None:
        self.hub = hub
        self.max_workers = max_workers

    def segment_document(
        self,
        articles: list[AmendmentArticleChunk],
        *,
        classification: DocumentClassification,
        document_catalog: dict[str, str] | None = None,
    ) -> SegmentationResult:
        document_catalog = document_catalog or {}
        article_lines: dict[str, list[str]] = {}
        article_targets: dict[str, dict[str, str]] = {}
        for article in articles:
            lines = [article.title, *article.content.splitlines()]
            article_lines[article.article_no] = lines
            article_targets[article.article_no] = self._target_candidates(
                article,
                classification,
                document_catalog,
            )
        responses: dict[str, dict[str, Any]] = {}
        request_errors: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_articles = {
                executor.submit(
                    self._request_article,
                    article,
                    article_lines[article.article_no],
                    classification,
                    article_targets[article.article_no],
                ): article
                for article in articles
            }
            for future in as_completed(future_articles):
                article = future_articles[future]
                try:
                    responses[article.article_no] = future.result()
                except Exception as error:
                    request_errors[article.article_no] = str(error)

        trace_entries = {
            article.article_no: {
                "article_no": article.article_no,
                "model_response": responses.get(article.article_no),
                "request_error": request_errors.get(article.article_no),
                "repair_response": None,
                "repair_error": None,
            }
            for article in articles
        }
        result = SegmentationResult(
            trace={
                "document_code": classification.document_code,
                "article_responses": [
                    trace_entries[article.article_no]
                    for article in articles
                ],
            },
        )
        for article in articles:
            payload = responses.get(article.article_no)
            if payload is None:
                result.warnings.append(
                    f"{article.clause_key}: Model Hub request failed: "
                    f"{request_errors.get(article.article_no, 'no response')}"
                )
                result.chunks.append(article)
                continue
            result.warnings.extend(
                str(item) for item in payload.get("warnings", [])
            )
            actions = payload.get("actions")
            if not isinstance(actions, list):
                # JSON-object fallback models occasionally rename the array
                # despite the prompt. Accept the alias, then run all normal
                # span/key validation before trusting it.
                actions = payload.get(
                    "action_chunks",
                    payload.get("segments", []),
                )
            try:
                chunks = self._validate_and_build(
                    article,
                    article_lines[article.article_no],
                    actions,
                    allowed_target_codes=set(
                        article_targets[article.article_no]
                    ),
                )
            except (KeyError, TypeError, ValueError) as error:
                try:
                    repaired = self._request_article(
                        article,
                        article_lines[article.article_no],
                        classification,
                        article_targets[article.article_no],
                        repair_feedback={
                            "validation_error": str(error),
                            "previous_response": payload,
                        },
                    )
                    trace_entries[article.article_no][
                        "repair_response"
                    ] = repaired
                    repaired_actions = repaired.get("actions")
                    if not isinstance(repaired_actions, list):
                        repaired_actions = repaired.get(
                            "action_chunks",
                            repaired.get("segments", []),
                        )
                    chunks = self._validate_and_build(
                        article,
                        article_lines[article.article_no],
                        repaired_actions,
                        allowed_target_codes=set(
                            article_targets[article.article_no]
                        ),
                    )
                except Exception as repair_error:
                    trace_entries[article.article_no][
                        "repair_error"
                    ] = str(repair_error)
                    result.warnings.append(
                        f"{article.clause_key}: LLM action chunking invalid "
                        f"after repair: {repair_error}"
                    )
                    chunks = [article]
            result.chunks.extend(chunks or [article])
        return result

    def _request_article(
        self,
        article: AmendmentArticleChunk,
        lines: list[str],
        classification: DocumentClassification,
        target_candidates: dict[str, str],
        repair_feedback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        numbered = "\n".join(
            f"[L{index:03d}] {line}"
            for index, line in enumerate(lines, start=1)
            if line.strip()
        )
        target_envelope = "\n".join(
            f"- code={code}; tên/dẫn chiếu={reference}"
            for code, reference in target_candidates.items()
        )
        if not target_envelope:
            target_envelope = "- chưa xác định"
        prompt = (
            "Đọc MỘT chunk cấp Điều của văn bản sửa đổi Việt Nam và trả các "
            "chunk nhỏ, MỖI CHUNK CHỈ CHỨA MỘT ACTION pháp lý.\n\n"
            "Phân biệt cấu trúc nguồn của chính văn bản sửa đổi với "
            "Điều/Khoản/Điểm đích và số trong nội dung thay thế.\n\n"
            "Ví dụ:\n"
            "[L001] Điều 1. Sửa đổi một số điều\n"
            "[L002] **1.** Sửa đổi khoản 2 Điều 1 như sau:\n"
            "[L003] > **2.** Nội dung mới của khoản bị sửa.\n"
            "[L004] **2.** Bổ sung khoản 3 Điều 3 như sau:\n"
            "[L005] > **3.** Nội dung mới của khoản được bổ sung.\n"
            "Kết quả đúng: action 1 có source_clause_no=1, span L002-L003; "
            "action 2 có source_clause_no=2, span L004-L005. L003 không mở "
            "Khoản nguồn 2.\n\n"
            "Ví dụ lồng nhau:\n"
            "[L002] 1. Sửa điểm c khoản 6 và bổ sung khoản 12 Điều 2:\n"
            "[L003] a) Sửa điểm c khoản 6 như sau:\n"
            "[L004] > c) Nội dung mới.\n"
            "[L005] b) Bổ sung khoản 12 như sau:\n"
            "[L006] > 12. Nội dung mới.\n"
            "Phải trả 2 action: K1-A span L003-L004 và K1-B span L005-L006. "
            "L002 là context_line_numbers=[2]; cả hai action kế thừa "
            "target_context_article_no=2; action A kế thừa clause=6.\n\n"
            "Quy tắc:\n"
            "- L001 là tiêu đề Điều. Nếu phần sau 'Điều N.' chính là câu lệnh "
            "sửa đổi/bổ sung/thay thế/bãi bỏ/ngưng hiệu lực trực tiếp thì "
            "action span phải bắt đầu từ L001 và source_clause_no=null.\n"
            "- Nếu L001 chỉ là tiêu đề bao quát và các action nằm trong Khoản "
            "nguồn 1., 2. bên dưới thì action span bắt đầu từ các dòng đó.\n"
            "- Một action span bắt đầu ở chính câu lệnh sửa/bổ sung/thay thế/"
            "bãi bỏ/ngưng hiệu lực và gồm phần nội dung tương ứng.\n"
            "- Input không hiển thị dòng trắng. start_line bắt buộc là một "
            "nhãn Lxxx đang xuất hiện và chứa chính câu lệnh action; không "
            "được chọn quote/nội dung mới làm start_line.\n"
            "- Nếu action nằm ở điểm a), b) của Khoản nguồn, trả cả "
            "source_clause_no và source_point_no. Nếu dòng start bắt đầu bằng "
            "`a)`, `b)`... thì source_point_no bắt buộc đúng chính marker đó.\n"
            "- Nếu Điều chỉ có một action trực tiếp, source_clause_no và "
            "source_point_no đều null.\n"
            "- target_context_* chứa target kế thừa từ câu cha khi câu action "
            "con không nhắc lại; không dùng target làm source.\n"
            "- target_context_document_code BẮT BUỘC dùng code trong envelope "
            "thông tư đích dưới đây; không dùng code của thông tư nguồn.\n"
            "- Cụm 'đã được sửa đổi/bổ sung bởi Khoản ... Điều ... Thông tư "
            "...' chỉ mô tả lịch sử/provenance của đích đứng trước; KHÔNG tạo "
            "thêm action bãi bỏ/sửa đổi cho Khoản, Điều, Thông tư nằm sau "
            "cụm 'đã được'.\n"
            "- context_line_numbers chứa các dòng cha cần để hiểu action "
            "nhưng không đưa vào span action.\n"
            "- Một câu có thể chứa nhiều action độc lập. Ví dụ "
            "'Bãi bỏ khoản 8, điểm b khoản 9 Điều 1' phải trả 2 action: "
            "action 1 target Khoản 8; action 2 target Điểm b Khoản 9. Hai "
            "action được phép dùng cùng start_line/end_line và cùng nguyên "
            "văn nguồn. Với action 2, trả target_context_clause_no=9 và "
            "target_context_point_no=B. Cả hai action phải có cùng "
            "shared_span_group, ví dụ 'repeal-L002'. Action không dùng chung "
            "span trả shared_span_group=null.\n"
            "- Hợp của action spans và context_line_numbers phải bao phủ mọi "
            "dòng không rỗng L002..Ln; L001 cũng phải nằm trong span nếu chính "
            "tiêu đề Điều là action trực tiếp. Action spans được phép chồng "
            "lấn khi một đoạn nguồn chứa nhiều action.\n"
            "- Không viết lại hoặc tóm tắt nội dung.\n\n"
            "Chỉ trả JSON đúng dạng: "
            '{"article_no":"1","actions":[{"action_index":1,'
            '"source_clause_no":"1","source_point_no":null,'
            '"start_line":2,"end_line":3,"context_line_numbers":[],'
            '"target_context_document_code":"TT1-2020",'
            '"target_context_article_no":"1",'
            '"target_context_clause_no":"2",'
            '"target_context_point_no":null,'
            '"shared_span_group":null,"reason":"..."}],'
            '"warnings":[]}.\n\n'
            "DOCUMENT ENVELOPE:\n"
            f"- thông tư nguồn code: {classification.document_code}\n"
            f"- tên thông tư nguồn: {classification.document_title or ''}\n"
            "- thông tư đích được sửa đổi/bổ sung/bãi bỏ:\n"
            f"{target_envelope}\n\n"
            f"Điều: {article.article_no}\n\n{numbered}"
        )
        if repair_feedback:
            prompt += (
                "\n\nREPAIR REQUIRED:\n"
                f"- validation_error: "
                f"{repair_feedback['validation_error']}\n"
                "- previous_response:\n"
                f"{json.dumps(repair_feedback['previous_response'], ensure_ascii=False)}\n"
                "Trả lại toàn bộ JSON đã sửa, không giải thích."
            )
        return self.hub.complete_json(
            purpose="legal_amendment_segmentation",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Bạn là legal document segmentation engine. "
                        "Phân biệt tuyệt đối số thứ tự nguồn, target citation "
                        "và số nằm trong quoted replacement. Chỉ trả JSON."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            schema=SEGMENT_SCHEMA,
        )

    @staticmethod
    def _validate_and_build(
        article: AmendmentArticleChunk,
        lines: list[str],
        actions: list[dict[str, Any]],
        *,
        allowed_target_codes: set[str],
    ) -> list[AmendmentArticleChunk]:
        if not actions:
            return [article]
        ordered = sorted(
            actions,
            key=lambda item: (
                LLMAmendmentSegmenter._line_number(item["start_line"]),
                int(item["action_index"]),
            ),
        )
        starts = [
            LLMAmendmentSegmenter._line_number(item["start_line"])
            for item in ordered
        ]
        for position, start in enumerate(starts):
            if 1 <= start <= len(lines) and lines[start - 1].strip():
                continue
            next_nonblank = next(
                (
                    line_no
                    for line_no in range(max(1, start + 1), len(lines) + 1)
                    if lines[line_no - 1].strip()
                ),
                None,
            )
            previous_nonblank = next(
                (
                    line_no
                    for line_no in range(min(start - 1, len(lines)), 0, -1)
                    if lines[line_no - 1].strip()
                ),
                None,
            )
            replacement = next_nonblank or previous_nonblank
            if replacement is None:
                raise ValueError(f"no nonblank line near action start {start}")
            starts[position] = replacement
        shared_groups = [
            str(item["shared_span_group"]).strip()
            for item in ordered
            if item.get("shared_span_group")
        ]
        singleton_groups = sorted(
            {
                group
                for group in shared_groups
                if shared_groups.count(group) < 2
            }
        )
        if singleton_groups:
            raise ValueError(
                "shared_span_group must contain at least two actions: "
                f"{singleton_groups}"
            )
        for group in set(shared_groups):
            group_spans = {
                (
                    LLMAmendmentSegmenter._line_number(
                        item["start_line"]
                    ),
                    LLMAmendmentSegmenter._line_number(
                        item["end_line"]
                    ),
                )
                for item in ordered
                if str(item.get("shared_span_group") or "").strip()
                == group
            }
            if len(group_spans) != 1:
                raise ValueError(
                    f"shared_span_group {group!r} must use one span"
                )
        chunks: list[AmendmentArticleChunk] = []
        seen_action_indices: set[int] = set()
        previous_start = -1
        covered: set[int] = set()
        context_covered: set[int] = set()
        for position, action in enumerate(ordered):
            action_index = int(action["action_index"])
            if action_index < 1 or action_index in seen_action_indices:
                raise ValueError(f"invalid action_index {action_index}")
            if action_index != len(chunks) + 1:
                raise ValueError(
                    "action_index does not follow source order: "
                    f"{action_index}"
                )
            seen_action_indices.add(action_index)
            start = starts[position]
            end = LLMAmendmentSegmenter._line_number(
                action["end_line"]
            )
            if end < start:
                end = start
            if start < 1 or end < start or end > len(lines):
                raise ValueError(f"invalid span {start}-{end}")
            if start < previous_start:
                raise ValueError(f"out-of-order action start {start}")
            previous_start = start
            # Extend to the next distinct action start. Actions sharing the
            # same source span intentionally receive the same full text.
            next_distinct_start = next(
                (
                    candidate
                    for candidate in starts[position + 1 :]
                    if candidate > start
                ),
                None,
            )
            if next_distinct_start is None:
                end = max(end, len(lines))
            else:
                end = max(end, next_distinct_start - 1)
            covered.update(range(start, end + 1))
            for value in action.get("context_line_numbers", []):
                line_no = LLMAmendmentSegmenter._line_number(value)
                if line_no < 2 or line_no > len(lines):
                    raise ValueError(f"invalid context line {line_no}")
                context_covered.add(line_no)
            source_clause_raw = action.get("source_clause_no")
            source_clause = (
                str(source_clause_raw).strip().upper()
                if source_clause_raw is not None
                else None
            )
            source_point_raw = action.get("source_point_no")
            source_point = (
                str(source_point_raw).strip().upper()
                if source_point_raw is not None
                else None
            )
            if source_clause and not re.fullmatch(
                r"\d{1,3}[A-Z]?",
                source_clause,
            ):
                source_clause = None
            if source_point and not re.fullmatch(
                r"[A-ZĐ](?:-[IVXLCDM]+)?",
                source_point,
            ):
                source_point = None
            if source_point and not source_clause:
                source_point = None
            source_marker = re.match(
                r"^\s*(?:[-*]\s*)?(?:\*\*)?"
                r"([A-Za-zĐđ])\s*[.)](?:\*\*)?",
                lines[start - 1],
            )
            if source_marker and source_clause:
                expected_point = (
                    source_marker.group(1).upper().replace("Đ", "D")
                )
                if source_point != expected_point:
                    raise ValueError(
                        "source_point_no does not match start marker: "
                        f"expected {expected_point}, got {source_point}"
                    )
            action_chunk_key = (
                f"chunk:{article.clause_key}:{action_index:03d}"
            )
            selected = lines[start - 1 : end]
            target_document_raw = action.get(
                "target_context_document_code"
            )
            target_document = (
                LLMAmendmentSegmenter._normalize_document_code(
                    target_document_raw
                )
                if target_document_raw is not None
                else None
            )
            if target_document is None and len(allowed_target_codes) == 1:
                target_document = next(iter(allowed_target_codes))
            if (
                target_document is not None
                and target_document not in allowed_target_codes
            ):
                raise ValueError(
                    "target document is outside document envelope: "
                    f"{target_document}"
                )
            chunks.append(
                AmendmentArticleChunk(
                    clause_key=article.clause_key,
                    document_code=article.document_code,
                    article_no=article.article_no,
                    clause_no=source_clause,
                    point_no=source_point,
                    action_index=action_index,
                    target_context_article_no=(
                        str(action["target_context_article_no"]).strip()
                        if action.get("target_context_article_no") is not None
                        else None
                    ),
                    target_context_clause_no=(
                        str(action["target_context_clause_no"]).strip()
                        if action.get("target_context_clause_no") is not None
                        else None
                    ),
                    target_context_point_no=(
                        str(action["target_context_point_no"]).strip().upper()
                        if action.get("target_context_point_no") is not None
                        else None
                    ),
                    target_context_document_code=target_document,
                    action_chunk_key=action_chunk_key,
                    shared_span_group=(
                        str(action["shared_span_group"]).strip()
                        if action.get("shared_span_group") is not None
                        else None
                    ),
                    title=selected[0],
                    content="\n".join(selected[1:]).strip(),
                    source_path=article.source_path,
                    source_line_start=article.source_line_start + start - 1,
                    source_line_end=article.source_line_start + end - 1,
                )
            )
        uncovered_nonblank = [
            line_no
            for line_no, value in enumerate(lines, start=1)
            if line_no not in covered
            and line_no not in context_covered
            and value.strip()
            and line_no != 1
        ]
        if uncovered_nonblank:
            sample = ",".join(str(value) for value in uncovered_nonblank[:5])
            raise ValueError(f"uncovered nonblank lines: {sample}")
        expected_indices = set(range(1, len(actions) + 1))
        if seen_action_indices != expected_indices:
            raise ValueError(
                "action_index must be contiguous from 1: "
                f"{sorted(seen_action_indices)}"
            )
        return chunks

    @staticmethod
    def _target_candidates(
        article: AmendmentArticleChunk,
        classification: DocumentClassification,
        document_catalog: dict[str, str],
    ) -> dict[str, str]:
        candidates = {
            code: reference
            for code, reference in zip(
                classification.target_document_codes,
                classification.target_document_references,
                strict=False,
            )
        }
        article_text = f"{article.title}\n{article.content}"
        article_lines = article_text.splitlines()
        for number, year in TT_CODE_RE.findall(article_text):
            code = f"TT{int(number)}-{year}"
            if code == classification.document_code:
                continue
            line_matches = [
                line.strip().strip("*_` ")
                for line in article_lines
                if f"{number}/{year}/TT-NHNN" in line.replace(" ", "")
            ]
            article_reference = (
                max(line_matches, key=len)[:1500]
                if line_matches
                else ""
            )
            candidates[code] = (
                article_reference
                or document_catalog.get(code)
                or candidates.get(code)
                or code
            )
        for code in list(candidates):
            if candidates[code] == code and document_catalog.get(code):
                candidates[code] = document_catalog[code]
        return candidates

    @staticmethod
    def _line_number(value: Any) -> int:
        if isinstance(value, int):
            return value
        match = re.search(r"L(\d+)$", str(value).strip(), re.IGNORECASE)
        if match:
            return int(match.group(1))
        return int(value)

    @staticmethod
    def _normalize_document_code(value: Any) -> str:
        raw = str(value).strip().upper()
        canonical_match = re.fullmatch(r"TT(\d{1,3})-(\d{4})", raw)
        if canonical_match:
            return f"TT{int(canonical_match.group(1))}-{canonical_match.group(2)}"
        return canonical_document_code(raw)
