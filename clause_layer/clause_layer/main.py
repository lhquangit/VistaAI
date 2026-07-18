"""G2 — FastAPI clause_layer: POST /analyze (phát hiện điểm lệch thông tư ↔ nội bộ).

Khởi động: index toàn bộ điều khoản nội bộ SHB (raw_data/shb) vào ClauseStore.
/analyze: nhận thông tư mới (upload file, hoặc dùng mẫu mặc định) → gaps (api-contract §3c).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unicodedata
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from . import db, storage
from .analyze import analyze
from .extract.clause import extract_clauses
from .gap import Gap
from .parse import parse_document
from .store import PgStore

ROOT = Path(__file__).resolve().parents[2]  # vaic-2026/
# Cấu hình qua env (docker/triển khai), có mặc định hợp lý.
SHB_DIR = Path(os.getenv("INTERNAL_DOCS_DIR", str(ROOT / "raw_data" / "shb")))
INTERNAL_MANIFEST = Path(os.getenv("INTERNAL_DOCS_MANIFEST", str(ROOT / "data" / "internal_docs.json")))
DEFAULT_NEW_REG = Path(os.getenv("DEFAULT_NEW_REG", str(ROOT / "data" / "new_regulations" / "tt-mau-2026.md")))
_PARSE_EXTS = (".md", ".txt")   # tạm thời chỉ md/txt

def _auto_slug(filename: str) -> str:
    """Sinh doc_slug ASCII, ngắn, ổn định từ tên file (khi không có trong manifest)."""
    base = Path(filename).stem
    ascii_ = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    return (re.sub(r"[^A-Za-z0-9]+", "-", ascii_).strip("-").upper()[:24]) or "DOC"


def discover_internal_docs() -> list[tuple[Path, str, str]]:
    """Tự quét thư mục tài liệu nội bộ; slug/tên lấy từ manifest, thiếu thì tự sinh.
    Trả (path, doc_slug, display_name). Không hard-code danh sách file."""
    manifest: dict[str, dict] = {}
    if INTERNAL_MANIFEST.exists():
        for e in json.loads(INTERNAL_MANIFEST.read_text(encoding="utf-8")):
            manifest[e["file"]] = e
    docs: list[tuple[Path, str, str]] = []
    for path in sorted(p for p in SHB_DIR.glob("*") if p.suffix.lower() in _PARSE_EXTS):
        m = manifest.get(path.name, {})
        slug = m.get("slug") or _auto_slug(path.name)
        name = m.get("name") or path.stem
        docs.append((path, slug, name))
    return docs


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not db.enabled():
        raise RuntimeError("Thiếu DATABASE_URL — hệ yêu cầu Postgres (không lưu RAM).")
    db.init_schema()
    store = PgStore()
    app.state.store = store

    # Seed 1 lần: nếu DB rỗng → nạp tài liệu nội bộ vào Postgres + MinIO (bền qua restart)
    if db.count_clauses() == 0:
        if storage.enabled():
            storage.ensure_bucket()
        for path, slug, name in discover_internal_docs():
            clauses = extract_clauses(parse_document(path), slug)
            store.add(clauses, name, kind="internal")     # → Postgres + pgvector
            if storage.enabled():
                storage.put("internal", path.name, path.read_bytes())  # → MinIO bản gốc
        print(f"[startup] seed {db.count_clauses()} clause vào Postgres")
    else:
        print(f"[startup] DB đã có {db.count_clauses()} clause (không seed lại)")
    yield


app = FastAPI(title="VistaAI clause_layer", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ValueError)
async def _value_error(_request, exc: ValueError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=400, content={"detail": str(exc)})


def _doc_of(clause_key: str | None) -> str | None:
    if not clause_key:
        return None
    return db.doc_name_of(clause_key) or "Nội bộ"


def _serialize(g: Gap, new_doc: str) -> dict:
    cits = []
    if g.internal_clause_key:
        cits.append({"side": "internal", "document": _doc_of(g.internal_clause_key),
                     "clause_key": g.internal_clause_key})
    cits.append({"side": "new_regulation", "document": new_doc, "clause_key": g.new_reg_clause_key})
    return {
        "gap_id": g.gap_id, "gap_type": g.gap_type, "severity": g.severity, "status": g.status,
        "new_reg_clause_key": g.new_reg_clause_key, "internal_clause_key": g.internal_clause_key,
        "new_value": g.new_value, "internal_value": g.internal_value,
        "reason": g.reason, "remediation_text": g.remediation_text,
        "needs_review": g.needs_review, "citations": cits,
    }


@app.post("/analyze")
async def analyze_endpoint(
    file: UploadFile | None = File(default=None),
    document_code: str = Form(default="Thông tư mẫu 2026"),
):
    # nguồn thông tư mới: file upload hoặc mẫu mặc định
    if file is not None:
        data = await file.read()
        storage.put("regulations", file.filename or "reg.pdf", data)   # lưu bản gốc thông tư
        suffix = Path(file.filename or "reg.pdf").suffix or ".pdf"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(data)
            src = tmp.name
    else:
        src = str(DEFAULT_NEW_REG)

    new_slug = "".join(ch if ch.isalnum() else "-" for ch in document_code.upper())[:24].strip("-") or "TT-MOI"
    parsed_text = parse_document(src)
    new_clauses = extract_clauses(parsed_text, new_slug)
    analyzable = [c for c in new_clauses if c.content.strip() and c.level != "article"]
    gaps = analyze(new_clauses, app.state.store, limit=20)

    sev = Counter(g.severity for g in gaps)
    return {
        "new_document": document_code,
        "analysis_id": f"an-{uuid.uuid4().hex[:12]}",
        "parsed_chars": len(parsed_text),
        "new_clauses_parsed": len(new_clauses),
        "new_clauses_analyzed": len(analyzable),
        "internal_clauses": db.count_clauses(),
        "summary": {"total": len(gaps), "HIGH": sev["HIGH"], "MEDIUM": sev["MEDIUM"], "LOW": sev["LOW"]},
        "gaps": [_serialize(g, document_code) for g in gaps],
    }


@app.get("/clauses")
async def clauses_endpoint():
    """Kho tài liệu gốc (đọc từ Postgres): gom điều khoản theo tài liệu nguồn."""
    return db.list_grouped()


@app.post("/ingest")
async def ingest_endpoint(
    file: UploadFile = File(...),
    document_code: str = Form(...),
):
    """Nạp tài liệu GỐC nội bộ: lưu bản gốc lên MinIO + tách clause + thêm vào kho đối chiếu (live)."""
    data = await file.read()
    fname = file.filename or "doc.pdf"
    storage.put("internal", fname, data)                       # lưu bản gốc

    slug = _auto_slug(document_code) or _auto_slug(fname)
    suffix = Path(fname).suffix or ".pdf"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(data)
        src = tmp.name
    text = parse_document(src)
    clauses = extract_clauses(text, slug)

    # thêm vào kho đối chiếu → GHI POSTGRES + pgvector (bền)
    app.state.store.add(clauses, document_code or fname, kind="internal")

    issues = [] if text.strip() else [{
        "clause_key": "-", "type": "DATA_NEEDS_REVIEW",
        "detail": "Không đọc được nội dung (có thể là PDF scan/ảnh — cần OCR).",
    }]
    return {
        "document_code": document_code,
        "status": "DONE" if clauses else "ERROR",
        "stored_key": f"internal/{fname}" if storage.enabled() else None,
        "clauses_extracted": [{
            "clause_key": c.clause_key, "article_no": c.article_no, "clause_no": c.clause_no,
            "point_no": c.point_no, "content": c.content, "status": "ACTIVE",
        } for c in clauses if c.content.strip()][:300],
        "operations": [],
        "issues": issues,
    }


@app.get("/documents")
async def documents_endpoint():
    """Danh sách bản gốc trong storage (theo loại)."""
    return {"enabled": storage.enabled(), "keys": storage.list_keys()}


@app.get("/documents/file")
async def document_file(key: str):
    """Tải bản gốc từ storage."""
    return Response(content=storage.get(key), media_type="application/octet-stream")


@app.get("/health")
async def health():
    return {"ok": True, "internal_clauses": db.count_clauses(),
            "database": db.enabled(), "storage": storage.enabled()}
