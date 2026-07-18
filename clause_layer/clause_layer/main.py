"""G2 — FastAPI clause_layer: POST /analyze (phát hiện điểm lệch thông tư ↔ nội bộ).

Khởi động: index toàn bộ điều khoản nội bộ SHB (raw_data/shb) vào ClauseStore.
/analyze: nhận thông tư mới (upload file, hoặc dùng mẫu mặc định) → gaps (api-contract §3c).
"""
from __future__ import annotations

import tempfile
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from . import llm
from .analyze import analyze
from .extract import frame as frame_mod
from .extract.clause import Clause, extract_clauses
from .extract.doctype import AMENDMENT, classify_doc
from .gap import Gap
from .modelhub import get_hub
from .parse import ParseError, parse_document, safe_parse
from .store import ClauseStore


def _bound_frame(model_id: str | None):
    """Provision-frame extractor bound to the chosen chat model (runtime picker)."""
    if not model_id:
        return frame_mod.extract_frame
    return partial(frame_mod.extract_frame,
                   chat_json=lambda s, u: llm.chat_json(s, u, model=model_id))

ROOT = Path(__file__).resolve().parents[2]  # vaic-2026/
SHB_DIR = ROOT / "raw_data" / "shb"
DEFAULT_NEW_REG = ROOT / "data" / "new_regulations" / "tt-mau-2026.md"

# Đăng ký tài liệu nội bộ: file → (doc_slug, tên hiển thị)
INTERNAL_DOCS = [
    ("Quy-định-về-tiền-gửi-có-kỳ-hạn-dành-cho-KHTC-tại-SHB.pdf", "SHB-TGKH", "Quy định tiền gửi có kỳ hạn KHTC tại SHB"),
    ("Quy-định-về-tiền-gửi-có-kỳ-hạn-dành-cho-KHTC-trên-Ngân-hàng-điện-tử.pdf", "SHB-TGKH-NHDT", "Quy định tiền gửi có kỳ hạn KHTC trên Ngân hàng điện tử"),
    ("BAN-DIEU-KIEN-DIEU-KHOAN-MO-VA-SU-DUNG-DICH-VU-TKTT-TAI-SHB-1.pdf", "SHB-TKTT", "Điều kiện mở và sử dụng dịch vụ TKTT tại SHB"),
]

DOC_NAME: dict[str, str] = {}   # doc_slug → tên hiển thị
CLAUSE_DOC: dict[str, str] = {}  # clause_key → doc_slug


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = ClauseStore()
    all_clauses: list[Clause] = []
    for fname, slug, name in INTERNAL_DOCS:
        path = SHB_DIR / fname
        if not path.exists():
            continue
        DOC_NAME[slug] = name
        clauses = extract_clauses(parse_document(path), slug)
        for c in clauses:
            CLAUSE_DOC[c.clause_key] = slug
        all_clauses += clauses
    store.index(all_clauses)
    app.state.store = store
    app.state.clauses = all_clauses          # giữ để phục vụ GET /clauses
    # ASCII-only: avoid UnicodeEncodeError on a Windows cp1252 console at startup.
    print(f"[startup] indexed {len(store._keys)} internal clauses from {len(DOC_NAME)} docs")
    yield


app = FastAPI(title="VistaAI clause_layer", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _doc_of(clause_key: str | None) -> str | None:
    if not clause_key:
        return None
    return DOC_NAME.get(CLAUSE_DOC.get(clause_key, ""), "Nội bộ SHB")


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


@app.get("/models")
async def models_endpoint():
    """Registered models for the runtime picker (no secrets)."""
    hub = get_hub()
    return {"default_chat": hub.default_chat_id,
            "default_embedding": hub.default_embedding_id,
            "models": hub.list_models()}


@app.post("/analyze")
async def analyze_endpoint(
    file: UploadFile | None = File(default=None),
    document_code: str = Form(default="Thông tư mẫu 2026"),
    model_id: str | None = Form(default=None),
):
    if model_id and not get_hub().has(model_id):
        return {"status": "ERROR", "reason": f"model_id không có trong registry: {model_id}"}
    # nguồn thông tư mới: file upload hoặc mẫu mặc định
    if file is not None:
        suffix = Path(file.filename or "reg.pdf").suffix or ".pdf"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(await file.read())
            src = tmp.name
    else:
        src = str(DEFAULT_NEW_REG)

    new_slug = "".join(ch if ch.isalnum() else "-" for ch in document_code.upper())[:24].strip("-") or "TT-MOI"
    try:
        parsed_text = safe_parse(src)
    except ParseError as exc:
        # Trả shape GapAnalysis rỗng → UI hiện EmptyState "không đọc được", không 500.
        return {"new_document": document_code, "analysis_id": "err",
                "summary": {"total": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}, "gaps": [],
                "parsed_chars": 0, "new_clauses_parsed": 0, "new_clauses_analyzed": 0,
                "error": f"Không đọc được nội dung file: {exc}"}
    new_clauses = extract_clauses(parsed_text, new_slug)
    analyzable = [c for c in new_clauses if c.content.strip() and c.level != "article"]
    gaps = analyze(new_clauses, app.state.store, limit=20, extract_frame=_bound_frame(model_id))

    sev = Counter(g.severity for g in gaps)
    return {
        "new_document": document_code,
        "analysis_id": f"an-{uuid.uuid4().hex[:12]}",
        "parsed_chars": len(parsed_text),
        "new_clauses_parsed": len(new_clauses),
        "new_clauses_analyzed": len(analyzable),
        "internal_clauses": len(app.state.store._keys),
        "summary": {"total": len(gaps), "HIGH": sev["HIGH"], "MEDIUM": sev["MEDIUM"], "LOW": sev["LOW"]},
        "gaps": [_serialize(g, document_code) for g in gaps],
    }


def _parse_date(s: str | None):
    from datetime import date, datetime
    if not s:
        return date.today()
    try:
        return datetime.strptime(s.strip(), "%Y-%m-%d").date()
    except ValueError:
        return date.today()


@app.post("/ingest")
async def ingest_endpoint(
    file: UploadFile | None = File(default=None),
    document_code: str = Form(default="Thông tư mới"),
    effective_from: str | None = Form(default=None),
    model_id: str | None = Form(default=None),
):
    """Route an uploaded circular by type: REGULAR (compare vs internal) vs
    AMENDMENT ("sửa đổi, bổ sung" → find parent, apply delta, re-compare).

    DB modules are imported lazily so the in-memory demo (/analyze) still runs
    without psycopg. Requires CLAUSE_DATABASE_URL for the DB-backed paths.
    """
    if file is not None:
        suffix = Path(file.filename or "reg.pdf").suffix or ".pdf"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(await file.read())
            src = tmp.name
    else:
        src = str(DEFAULT_NEW_REG)

    if model_id and not get_hub().has(model_id):
        return {"status": "ERROR", "reason": f"model_id không có trong registry: {model_id}"}
    try:
        text = safe_parse(src)
    except ParseError as exc:
        return {"status": "ERROR", "reason": f"Không đọc được nội dung file: {exc}"}
    cls = classify_doc(text)  # regex-first classification (no LLM needed)
    eff = _parse_date(effective_from)
    bound_frame = _bound_frame(model_id)

    try:
        from . import amend, circular, db, store_db
    except ImportError as exc:  # psycopg missing → DB paths unavailable
        return {"status": "ERROR", "reason": f"DB layer chưa sẵn sàng: {exc}"}

    if cls.doc_type == AMENDMENT:
        if cls.needs_review or not cls.parent_code:
            return {"status": "BLOCKED", "doc_type": AMENDMENT,
                    "reason": cls.reason or "Không xác định được Thông tư gốc — cần rà."}
        amend_clauses = extract_clauses(text, "TT-SD")
        blocks = [c.content for c in amend_clauses
                  if c.level in ("article", "clause", "point") and c.content.strip()]
        with db.get_conn() as conn:
            res = amend.process_amendment(
                conn, parent_code=cls.parent_code, amendment_doc_code=document_code,
                amendment_blocks=blocks, internal_store=app.state.store, effective_from=eff,
                extract_frame=bound_frame)
        res["doc_type"] = AMENDMENT
        if res.get("gaps"):
            res["gaps"] = [_serialize(g, document_code) for g in res["gaps"]]
        return res

    # REGULAR: persist the circular + gap analysis, and record the run.
    slug = cls.own_code or document_code
    reg_clauses = extract_clauses(text, "".join(ch if ch.isalnum() else "-" for ch in slug.upper())[:24].strip("-") or "TT-MOI")
    with db.get_conn() as conn:
        circular.persist_circular(conn, slug, reg_clauses, title=document_code, effective_from=eff)
        gaps = analyze(reg_clauses, app.state.store, limit=20, extract_frame=bound_frame)
        doc_id = store_db.get_document_by_code(conn, slug)["id"]
        sev = Counter(g.severity for g in gaps)
        summary = {"total": len(gaps), "HIGH": sev["HIGH"], "MEDIUM": sev["MEDIUM"], "LOW": sev["LOW"]}
        analysis_id = store_db.insert_analysis(conn, doc_id, eff, summary, gaps=gaps)
    return {
        "status": "OK", "doc_type": "REGULAR", "doc_code": slug,
        "document_code": document_code,
        "analysis_id": analysis_id, "summary": summary,
        "gaps": [_serialize(g, document_code) for g in gaps],
        # Upload tab (Nạp tài liệu) shape — cấu trúc điều khoản đã trích + cảnh báo.
        "clauses_extracted": [
            {"clause_key": c.clause_key, "article_no": c.article_no,
             "clause_no": c.clause_no, "point_no": c.point_no,
             "content": c.content, "status": "ACTIVE"}
            for c in reg_clauses if c.content.strip()
        ],
        "operations": [],
        "issues": [
            {"clause_key": g.new_reg_clause_key, "type": "DATA_NEEDS_REVIEW", "detail": g.reason}
            for g in gaps if g.needs_review
        ],
    }


@app.get("/clauses")
async def clauses_endpoint():
    """Kho tài liệu gốc: gom điều khoản theo tài liệu nguồn (map clause → document)."""
    groups: dict[str, dict] = {}
    for c in app.state.clauses:
        doc = DOC_NAME.get(c.doc_slug, c.doc_slug)
        g = groups.setdefault(c.doc_slug, {"doc_slug": c.doc_slug, "document": doc, "clauses": []})
        g["clauses"].append({
            "clause_key": c.clause_key, "document": doc, "doc_slug": c.doc_slug,
            "article_no": c.article_no, "clause_no": c.clause_no, "point_no": c.point_no,
            "level": c.level, "content": c.content,
        })
    docs = list(groups.values())
    for d in docs:
        d["clause_count"] = len(d["clauses"])
    return docs


@app.get("/health")
async def health():
    return {"ok": True, "internal_clauses": len(app.state.store._keys)}
