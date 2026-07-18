"""Parse tài liệu → text. .md/.txt đọc thẳng; .pdf/.docx qua MarkItDown."""
from __future__ import annotations

from pathlib import Path


def parse_document(path: str | Path) -> str:
    p = Path(path)
    if p.suffix.lower() in (".md", ".txt"):
        return p.read_text(encoding="utf-8")
    from markitdown import MarkItDown

    return MarkItDown().convert(str(p)).text_content


class ParseError(Exception):
    """Không đọc được nội dung file (định dạng lạ, thiếu dependency, PDF scan…)."""


def safe_parse(path: str | Path) -> str:
    """parse_document nhưng gói lỗi thành ParseError để endpoint trả sạch (không 500)."""
    try:
        return parse_document(path)
    except Exception as exc:  # markitdown ném FileConversionException, v.v.
        raise ParseError(str(exc)) from exc
