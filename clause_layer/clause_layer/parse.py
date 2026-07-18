"""Parse tài liệu → text. .md/.txt đọc thẳng; .pdf/.docx qua MarkItDown."""
from __future__ import annotations

from pathlib import Path


def parse_document(path: str | Path) -> str:
    p = Path(path)
    if p.suffix.lower() in (".md", ".txt"):
        return p.read_text(encoding="utf-8")
    from markitdown import MarkItDown

    return MarkItDown().convert(str(p)).text_content
