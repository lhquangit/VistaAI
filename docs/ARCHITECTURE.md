## 0. Tổng quan

```
UI (React :5173/:8080) ──/api/analyze──► clause_layer (FastAPI :8100) ──► FPT AI Inference
                                              │  (LLM chat + embedding)
                                              ├──► MinIO (:9000)        — FILE GỐC
                                              └──► Postgres + pgvector  — CLAUSE + EMBEDDING (bền)
```

---

## 1. Giải pháp Chunking

**File:** `extract/clause.py` · **Input:** chỉ `.md`/`.txt` (`parse.py` chặn định dạng khác → HTTP 400).

- **Đơn vị chunk = 1 điều khoản nhỏ nhất** (1 chunk = 1 `clause_key`), KHÔNG dùng fixed-size.
- **Regex bám cấu trúc pháp lý VN:**
  - `Điều N.` → article · `N.` (số + chấm) → clause (Khoản) · `a)` → point (Điểm).
  - Xử lý **Điểm trực tiếp dưới Điều** (không qua Khoản) → tách riêng (`D3-A` thay vì dồn vào cục).
- `**clause_key = <doc_slug>-D<Điều>[-K<Khoản>][-<Điểm HOA>]`** (vd `SHB-TGKH-D8-K2-B`). Sinh bằng code, deterministic.
- Giữ **đường dẫn cha** (parent) + **level** (article/clause/point).
- Chuẩn hoá khoảng trắng, gộp dòng bị wrap.

**Hạn chế (chưa làm):** gạch đầu dòng "-"/điểm con lồng sâu chưa tách (một số clause còn dài ~2000 ký tự); Chương/Mục của thông tư dài chưa xử lý; PDF scan cần OCR.

---

## 2. Lưu dữ liệu trong database — ✅ Postgres THẬT (`db.py`)

> Dữ liệu clause lưu trong **PostgreSQL**, không RAM. Bền qua restart.

**Bảng:**

- `documents(doc_slug PK, name, kind, created_at)` — tài liệu (kind = internal | regulation).
- `clauses(clause_key PK, doc_slug FK, article/clause/point_no, level, content, parent_key, embedding vector(1024))`.


| Dữ liệu                          | Lưu ở đâu                                                                        | Ghi chú           |
| -------------------------------- | -------------------------------------------------------------------------------- | ----------------- |
| **File gốc** (.md)               | ✅ **MinIO** `documents/`: `internal/`, `regulations/`, `revised/` (`storage.py`) | Tải lại được      |
| **Clause + nội dung + metadata** | ✅ **Postgres** bảng `clauses`/`documents`                                        | Bền, truy vấn SQL |
| **Embedding**                    | ✅ **Postgres pgvector** cột `embedding`                                          | (xem §3)          |


**Startup:** nếu bảng `clauses` **rỗng** → parse `raw_data/shb/*.md` (theo manifest `data/internal_docs.json`) → tách clause → embed → **ghi Postgres + MinIO** (seed 1 lần). Nếu **đã có** → **không seed lại** → khởi động ~3s, dữ liệu giữ nguyên.

**Chưa làm:** bảng `clause_versions`/`clause_relations`/`gaps` (versioning, lịch sử recheck) — SPEC §9, chưa tạo.

---

## 3. Lưu dữ liệu trong vector database — ✅ pgvector THẬT (`store.py::PgStore` + `db.py`)

> Vector lưu trong **Postgres/pgvector**, không RAM.

- Mỗi clause → text nhúng = **đường dẫn cha + nội dung** (`clause_embed_text`) → **FPT `Vietnamese_Embedding`** (dim **1024**) → lưu cột `embedding vector(1024)`.
- **Index:** HNSW `vector_cosine_ops`.
- **Search:** embed câu truy vấn → SQL pgvector `ORDER BY embedding <=> :q LIMIT k` (toán tử `<=>` = cosine distance), join `documents` để lọc `kind='internal'`.
- `PgStore.add()` — ghi thêm tài liệu (upsert document + insert clause+vector) khi upload nội bộ live.

*(`ClauseStore` numpy in-memory vẫn còn nhưng chỉ dùng cho unit test — inject embed giả, không cần DB.)*

---

## 4. Luồng: Upload thông tư → Tìm điểm lệch

**Endpoint:** `POST /analyze` (`main.py`) · **Orchestrate:** `analyze.py`

```
[1] UI (tab Điểm lệch) chọn .md thông tư → POST /api/analyze (multipart: file + document_code)
      → nginx/vite proxy → clause_layer :8100

[2] /analyze:
      - storage.put("regulations", file) → LƯU BẢN GỐC lên MinIO
      - parse_document(file)  → text (md)               [chặn nếu không phải .md → 400]
      - extract_clauses(text) → danh sách clause thông tư (+ clause_key)

[3] Với MỖI clause thông tư (analyze.py, bỏ cấp 'article'):
      - store.best(clause) : embed (FPT) → cosine → clause NỘI BỘ gần nhất + score
      - nếu score < ngưỡng (0.40) → GAP loại MISSING (nội bộ chưa có)
      - nếu có ứng viên:
          extract_frame(new)  + extract_frame(internal)   ← LLM (FPT) bóc {đối tượng, giá trị, đơn vị...}
          gap.classify(...) → CONTRADICTION | STALE_REF | (needs_review) + severity (bảng luật)

[4] Serialize (api-contract §3c): { summary, gaps[] }
      mỗi gap: gap_id, gap_type, severity, status, new/internal_clause_key,
               new/internal_value, reason, remediation_text, citations[2 phía],
      + parsed_chars, new_clauses_analyzed, internal_clauses  (để UI báo "không đọc được" vs "không lệch")

[5] UI GapGraph: vẽ node thông-tư ↔ node nội-bộ, cạnh = điểm lệch (màu theo severity/status);
      click cạnh → panel: 2 phía side-by-side + trích dẫn + (đề xuất sửa).
```

**Các endpoint liên quan:**

- `POST /ingest` — nạp tài liệu NỘI BỘ: lưu MinIO `internal/` + tách clause + `store.add` (kho đối chiếu live).
- `GET /clauses` — kho tài liệu gốc (gom theo document, map clause→tài liệu).
- `GET /documents`, `GET /documents/file?key=` — liệt kê / tải bản gốc từ MinIO.
- `POST /recheck` — (thiết kế) upload bản đã sửa → so trạng thái; **hiện mock, chưa backend**.

---

