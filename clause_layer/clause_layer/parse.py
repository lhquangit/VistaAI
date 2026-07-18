"""Parse tài liệu → text. .md/.txt đọc thẳng; .pdf/.docx qua MarkItDown."""
from __future__ import annotations

from pathlib import Path


SUPPORTED = (".md", ".txt")


def parse_document(path: str | Path) -> str:
    """Tạm thời CHỈ hỗ trợ .md/.txt (chunking đáng tin trên text sạch).
    PDF/Word: chuyển sang Markdown trước (tránh nhiễu/scan)."""
    p = Path(path)
    if p.suffix.lower() in SUPPORTED:
        return p.read_text(encoding="utf-8")
    raise ValueError(
        f"Hiện chỉ hỗ trợ {SUPPORTED} (nhận '{p.suffix}'). "
        f"Vui lòng chuyển tài liệu sang Markdown (.md) trước khi nạp."
    )
