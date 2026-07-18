from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path

from .models import DocumentClassification, DocumentKind


TT_CODE_RE = re.compile(r"\b(\d{1,3})\s*/\s*(\d{4})\s*/\s*TT-NHNN\b", re.I)
VBHN_CODE_RE = re.compile(r"\b(\d{1,3})\s*/\s*VBHN-NHNN\b", re.I)
ARTICLE_HEADING_RE = re.compile(r"^#{1,6}\s+Điều\s+\d+", re.I | re.M)
VI_DATE_RE = re.compile(
    r"(?P<day>\d{1,2})\s*tháng\s*(?P<month>\d{1,2})\s*năm\s*(?P<year>\d{4})",
    re.I,
)
SLASH_DATE_RE = re.compile(
    r"\b(?P<day>\d{1,2})\s*/\s*(?P<month>\d{1,2})\s*/\s*(?P<year>\d{4})\b"
)


def canonical_document_code(value: str, *, fallback_name: str = "") -> str:
    normalized = unicodedata.normalize("NFKC", value)
    match = TT_CODE_RE.search(normalized)
    if match:
        return f"TT{int(match.group(1))}-{match.group(2)}"
    match = re.search(
        r"thong[_ -]*tu[_ -]*(\d{1,3})[_ -]*(\d{4})",
        unicodedata.normalize("NFKD", fallback_name)
        .encode("ascii", "ignore")
        .decode()
        .lower(),
    )
    if match:
        return f"TT{int(match.group(1))}-{match.group(2)}"
    match = re.search(r"\b(\d{1,3})[-_.](\d{4})[-_.]TT", fallback_name, re.I)
    if match:
        return f"TT{int(match.group(1))}-{match.group(2)}"
    match = VBHN_CODE_RE.search(normalized)
    year_match = re.search(r"\b(20\d{2})\b", fallback_name)
    if match:
        year = year_match.group(1) if year_match else "UNKNOWN"
        return f"VBHN{int(match.group(1))}-{year}"
    return re.sub(r"[^A-Z0-9]+", "-", fallback_name.upper()).strip("-")


def _parse_date(text: str) -> date | None:
    for pattern in (VI_DATE_RE, SLASH_DATE_RE):
        match = pattern.search(text)
        if not match:
            continue
        try:
            return date(
                int(match.group("year")),
                int(match.group("month")),
                int(match.group("day")),
            )
        except ValueError:
            continue
    return None


def effective_date(markdown: str) -> date | None:
    explicit_patterns = (
        r"effective_date\s*:\s*[\"']?([^\"'\n]+)",
        r"\|\s*Ngày có hiệu lực\s*\|\s*([^|\n]+)",
        r"có hiệu lực thi hành (?:kể )?từ ngày\s+([^\n.|]+)",
    )
    for pattern in explicit_patterns:
        match = re.search(pattern, markdown, re.I)
        if match and (parsed := _parse_date(match.group(1))):
            return parsed
    return None


def _clean_title_line(value: str) -> str:
    value = re.sub(r"^\s*#{1,6}\s+", "", value.strip())
    return value.strip().strip("*_` ").strip()


def _document_title(markdown: str) -> str | None:
    lines = markdown.splitlines()
    heading_index = next(
        (
            index
            for index, line in enumerate(lines)
            if re.match(r"^\s*#\s+\S", line)
        ),
        None,
    )
    if heading_index is None:
        return None
    title_parts = [_clean_title_line(lines[heading_index])]
    for line in lines[heading_index + 1 : heading_index + 8]:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("**") and stripped.endswith("**"):
            title_parts.append(_clean_title_line(stripped))
        break
    return " — ".join(item for item in title_parts if item)


def _target_references(
    preamble: str,
    target_codes: list[str],
) -> tuple[str, ...]:
    cleaned_lines = [
        _clean_title_line(line)
        for line in preamble.splitlines()
        if line.strip()
    ]
    references: list[str] = []
    for code in target_codes:
        matches = [
            line
            for line in cleaned_lines
            if canonical_document_code(line) == code
            and len(line) > len(code)
        ]
        references.append(
            max(matches, key=len)[:1500] if matches else code
        )
    return tuple(references)


def classify_document(path: Path) -> DocumentClassification:
    markdown = path.read_text(encoding="utf-8")
    first_article = ARTICLE_HEADING_RE.search(markdown)
    preamble = markdown[: first_article.start() if first_article else min(6000, len(markdown))]
    preamble_folded = preamble.casefold()
    evidence: list[str] = []

    if (
        "document_type: \"văn bản hợp nhất\"" in preamble_folded
        or "văn bản hợp nhất số" in preamble_folded
        or "vbhn-nhnn" in path.name.casefold()
    ):
        kind = DocumentKind.CONSOLIDATED
        subtype = "CONSOLIDATED_SNAPSHOT"
        evidence.append("preamble: văn bản hợp nhất")
        vbhn = VBHN_CODE_RE.search(preamble)
        year = re.search(r"\b(20\d{2})\b", path.stem)
        own_code = (
            f"VBHN{int(vbhn.group(1))}-{year.group(1) if year else 'UNKNOWN'}"
            if vbhn
            else canonical_document_code("", fallback_name=path.stem)
        )
    else:
        own_code = canonical_document_code(
            markdown[:4000], fallback_name=path.stem
        )
        suspension = "ngưng hiệu lực thi hành" in preamble_folded
        amendment = bool(
            re.search(
                r"(?:tên văn bản.{0,80}|ban hành thông tư.{0,40}|^\s*\*\*)"
                r"(?:sửa đổi|bổ sung|bãi bỏ|ngưng hiệu lực)",
                preamble_folded,
                re.I | re.M | re.S,
            )
        )
        if suspension or amendment:
            kind = DocumentKind.AMENDMENT
            subtype = "SUSPENSION" if suspension else "AMENDING_CIRCULAR"
            evidence.append(
                "preamble: ngưng hiệu lực"
                if suspension
                else "preamble/title: sửa đổi, bổ sung hoặc bãi bỏ"
            )
        else:
            kind = DocumentKind.ORIGINAL
            subtype = "NEW_CIRCULAR"
            evidence.append("enactment: thông tư quy định/hướng dẫn")

    referenced_codes: list[str] = []
    for number, year in TT_CODE_RE.findall(preamble):
        code = f"TT{int(number)}-{year}"
        if code != own_code and code not in referenced_codes:
            referenced_codes.append(code)

    return DocumentClassification(
        path=str(path),
        document_code=own_code,
        kind=kind,
        subtype=subtype,
        effective_from=effective_date(markdown),
        target_document_codes=tuple(referenced_codes),
        document_title=_document_title(markdown),
        target_document_references=_target_references(
            preamble,
            referenced_codes,
        ),
        evidence=tuple(evidence),
    )
