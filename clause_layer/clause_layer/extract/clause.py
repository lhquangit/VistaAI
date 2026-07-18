from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..models import LegalNode


ATX_RE = re.compile(r"^(?P<marks>#{1,6})\s+(?P<title>.+?)\s*$")
ARTICLE_RE = re.compile(
    r"^Điều\s+(?P<label>\d+[A-Za-zĐđ]?)\b"
    r"(?:\s*[.:\-–—]\s*|\s+)?(?P<title>.*)$",
    re.I,
)
CLAUSE_HEADING_RE = re.compile(
    r"^Khoản\s+(?P<label>\d+[A-Za-z]?)\b"
    r"(?:\s*[.:\-–—]\s*|\s+)?(?P<title>.*)$",
    re.I,
)
POINT_HEADING_RE = re.compile(
    r"^Điểm\s+(?P<label>[A-Za-zĐđ](?:\([ivxlcdm]+\))?)\b"
    r"(?:\s*[.:\-–—]\s*|\s+)?(?P<title>.*)$",
    re.I,
)
CLAUSE_MARKER_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?P<label>\d+[A-Za-z]?)"
    r"(?:\*\*)?\s*[.)]\s*(?P<content>.*)$"
)
POINT_MARKER_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?P<label>[A-Za-zĐđ])"
    r"(?:\*\*)?\s*[.)]\s*(?P<content>.*)$",
    re.I,
)


def _clean_markup(value: str) -> str:
    value = value.strip().lstrip(">").strip()
    value = value.strip("“”\"'")
    value = re.sub(r"^\*{1,3}|\*{1,3}$", "", value).strip()
    return value


def _point_key_label(value: str) -> str:
    value = value.upper().replace("Đ", "D")
    value = re.sub(r"[()]+", "-", value)
    return value.strip("-")


def _legal_label(value: str) -> str:
    return value.upper().replace("Đ", "D")


@dataclass
class _NodeState:
    node: LegalNode
    content_lines: list[str] = field(default_factory=list)

    def append(self, line: str, line_no: int) -> None:
        self.content_lines.append(line.rstrip())
        self.node.source_line_end = line_no

    def finish(self) -> LegalNode:
        self.node.content = "\n".join(self.content_lines).strip()
        return self.node


def extract_legal_nodes(markdown: str, *, document_code: str) -> list[LegalNode]:
    """Split a new circular into Document → Article → Clause → Point.

    Existing ATX legal headings are authoritative. For source Markdown that
    only marks articles, leading legal paragraph markers (``1.``, ``a)``) are
    promoted deterministically. Other numbers/letters are never split.
    """

    lines = markdown.splitlines()
    states: dict[str, _NodeState] = {}
    order: list[str] = []
    root = LegalNode(
        clause_key=document_code,
        document_code=document_code,
        node_type="THONG_TU",
        label=None,
        title=document_code,
        content="",
        parent_key=None,
        heading_path=(document_code,),
        source_line_start=1,
        source_line_end=max(1, len(lines)),
    )
    states[root.clause_key] = _NodeState(root)
    order.append(root.clause_key)

    current_article: str | None = None
    current_clause: str | None = None
    current_point: str | None = None
    article_heading_level: int | None = None
    context_titles: list[tuple[int, str]] = []

    def create(
        *,
        key: str,
        node_type: str,
        label: str,
        title: str,
        parent: str,
        line_no: int,
    ) -> str:
        if key in states:
            return key
        parent_path = states[parent].node.heading_path
        node = LegalNode(
            clause_key=key,
            document_code=document_code,
            node_type=node_type,
            label=label,
            title=title,
            content="",
            parent_key=parent,
            heading_path=parent_path + (title,),
            source_line_start=line_no,
            source_line_end=line_no,
        )
        states[key] = _NodeState(node)
        order.append(key)
        return key

    for line_no, raw in enumerate(lines, start=1):
        heading_match = ATX_RE.match(raw)
        if heading_match:
            level = len(heading_match.group("marks"))
            title = _clean_markup(heading_match.group("title"))
            article_match = ARTICLE_RE.match(title)
            clause_match = CLAUSE_HEADING_RE.match(title)
            point_match = POINT_HEADING_RE.match(title)

            if article_match:
                article = _legal_label(article_match.group("label"))
                key = f"{document_code}-D{article}"
                current_article = create(
                    key=key,
                    node_type="DIEU",
                    label=article,
                    title=title,
                    parent=document_code,
                    line_no=line_no,
                )
                current_clause = None
                current_point = None
                article_heading_level = level
                continue

            if clause_match and current_article:
                label = _legal_label(clause_match.group("label"))
                key = f"{current_article}-K{label}"
                current_clause = create(
                    key=key,
                    node_type="KHOAN",
                    label=label,
                    title=title,
                    parent=current_article,
                    line_no=line_no,
                )
                current_point = None
                continue

            if point_match and current_clause:
                label = _point_key_label(point_match.group("label"))
                key = f"{current_clause}-{label}"
                current_point = create(
                    key=key,
                    node_type="DIEM",
                    label=label,
                    title=title,
                    parent=current_clause,
                    line_no=line_no,
                )
                continue

            while context_titles and context_titles[-1][0] >= level:
                context_titles.pop()
            context_titles.append((level, title))
            if article_heading_level is not None and level <= article_heading_level:
                current_article = current_clause = current_point = None
                article_heading_level = None
            states[document_code].append(raw, line_no)
            continue

        if current_article and raw.strip() and not raw.lstrip().startswith("|"):
            clause_marker = CLAUSE_MARKER_RE.match(raw)
            point_marker = POINT_MARKER_RE.match(raw)
            if clause_marker:
                label = _legal_label(clause_marker.group("label"))
                expected = f"{current_article}-K{label}"
                if current_clause != expected:
                    current_clause = create(
                        key=expected,
                        node_type="KHOAN",
                        label=label,
                        title=f"Khoản {label}",
                        parent=current_article,
                        line_no=line_no,
                    )
                current_point = None
                states[current_clause].append(raw, line_no)
                continue
            if point_marker and current_clause:
                label = _point_key_label(point_marker.group("label"))
                expected = f"{current_clause}-{label}"
                if current_point != expected:
                    current_point = create(
                        key=expected,
                        node_type="DIEM",
                        label=label,
                        title=f"Điểm {label.lower()}",
                        parent=current_clause,
                        line_no=line_no,
                    )
                states[current_point].append(raw, line_no)
                continue

        target = current_point or current_clause or current_article or document_code
        states[target].append(raw, line_no)

    return [states[key].finish() for key in order]
