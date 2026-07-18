# VistaAI — Compliance Gap Detection for Banking (VAIC 2026)

Hệ thống **phát hiện điểm lệch tuân thủ**: khi có một **thông tư/quy định mới**, đối chiếu với
**kho tài liệu nội bộ ngân hàng** (`raw_data/`) và chỉ ra các **điểm lệch** — mâu thuẫn giá trị,
thiếu sót, hoặc tham chiếu lỗi thời — kèm **đề xuất chỉnh sửa** và hiển thị trên **graph**.

> Chi tiết định hướng: `[specs/SPEC.md](specs/SPEC.md)` (§0). Lộ trình & trạng thái: `[tasks/ROADMAP.md](tasks/ROADMAP.md)`.

---

## 1. Kiến trúc

```
                 ┌─────────────── clause_layer (FastAPI, :8100) ───────────────┐
 Thông tư mới ──▶│ parse (markitdown) → tách Điều/Khoản/Điểm → clause_key       │
                 │ embed FPT Vietnamese_Embedding → tìm ứng viên nội bộ         │──▶ điểm lệch (JSON)
 raw_data/shb ──▶│ LLM (FPT DeepSeek) bóc provision-frame 2 phía → CODE so sánh │
                 └──────────────────────────────────────────────────────────────┘
                                          │
                                          ▼
                        UI React + cytoscape (:5173) — Gap Graph
```

**Nguyên tắc lõi:** LLM đọc/trích/giải thích; **code so sánh & quyết định điểm lệch** (tái lập, precision-first).

**Thành phần:**

- `clause_layer/` — service Python: parse, tách clause, embedding-retrieval, Gap Classifier, API `/analyze`.
- `ui/` — React + Vite + cytoscape: màn **Điểm lệch** (Gap Graph) + tab phụ.
- `raw_data/shb/` — tài liệu nội bộ SHB (Markdown, chuyển từ PDF/Word). `data/new_regulations/` — thông tư mẫu.

---

## 2. Yêu cầu

- **Python 3.12+**, **Node 20+**
- **API key FPT AI Inference** (chat + embedding) — [https://ai-docs.fptcloud.com/fpt-ai-inference/fpt-ai-inference/quickstart](https://ai-docs.fptcloud.com/fpt-ai-inference/fpt-ai-inference/quickstart)
- Docker (chỉ khi chạy Cách B — Docker Compose)

---

## 3. Cấu hình khóa FPT

```bash
cp clause_layer/.env.example clause_layer/.env
```

Điền `clause_layer/.env`:

```ini
FPT_API_KEY=<khóa của bạn>
FPT_BASE_URL=https://mkp-api.fptcloud.com
FPT_MODEL=DeepSeek-V4-Flash
FPT_EMBEDDING_MODEL=Vietnamese_Embedding
```

---

## 4. Chạy hệ thống

### Cách A — Demo gap detection (tối thiểu, KHÔNG cần Docker)

Chỉ cần `clause_layer` + `ui` + khóa FPT.

**4A.1 — clause_layer API (:8100)**

```bash
# Postgres + pgvector (bắt buộc — lưu clause + embedding, không dùng RAM)
docker run -d --name vaic-pg -p 5433:5432 \
  -e POSTGRES_USER=vistaai -e POSTGRES_PASSWORD=vistaai -e POSTGRES_DB=vistaai \
  pgvector/pgvector:pg16

cd clause_layer
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="postgresql://vistaai:vistaai@localhost:5433/vistaai"
uvicorn clause_layer.main:app --port 8100
```

Lần đầu: seed điều khoản `raw_data/shb/*.md` vào Postgres (log `seed N clause vào Postgres`); các lần sau **không seed lại** (dữ liệu bền).
Kiểm tra: `curl http://localhost:8100/health` → `{"database":true, ...}`

**4A.2 — UI (:5173)** — terminal khác

```bash
cd ui
npm install
VITE_USE_MOCK=false npm run dev
```

Mở [http://localhost:5173](http://localhost:5173) → tab **Điểm lệch** → bấm **① Phân tích thông tư mới** →
xem điểm lệch trên graph, click cạnh để xem nội bộ ↔ thông tư + đề xuất + trích dẫn.

> Nạp thông tư của bạn: dùng nút upload (PDF/Word/MD) — hoặc mặc định dùng `data/new_regulations/tt-mau-2026.md`.

**Chạy UI ở chế độ mock** (không cần backend/khóa, chỉ xem giao diện): bỏ `VITE_USE_MOCK=false` (mặc định `true`).

### Cách B — Triển khai bằng Docker Compose (1 lệnh)

Đóng gói **Postgres/pgvector + MinIO + clause_layer + UI**. Clause+embedding lưu Postgres, file gốc lưu MinIO.

```bash
cp .env.example .env          # điền FPT_API_KEY + POSTGRES_PASSWORD + MINIO_ROOT_PASSWORD
docker compose up -d --build
```

- **UI:** [http://localhost:8080](http://localhost:8080) (nginx phục vụ build + proxy `/api` → clause_layer)
- **clause_layer API:** [http://localhost:8100](http://localhost:8100)
- **MinIO Console:** [http://localhost:9001](http://localhost:9001) (đăng nhập bằng `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD` — xem/tải bản gốc)

Tài liệu gốc lưu trong bucket `documents`: `internal/` (nội bộ), `regulations/` (thông tư upload), `revised/` (bản đã sửa).
Dừng: `docker compose down` (thêm `-v` để xoá dữ liệu MinIO).

---

## 5. Kiểm thử

```bash
# clause_layer (Gap Classifier, extractor, retrieval, frame)
cd clause_layer && . .venv/bin/activate && pytest -q      # 22 test

# UI build (typecheck + vite)
cd ui && npm run build

# Benchmark (mock)
cd benchmark && python3.12 -m venv .venv && . .venv/bin/activate && pip install pyyaml requests pytest
python -m benchmark.run --config both --mock --out reports/
```

---

## 6. Cấu trúc thư mục

```
clause_layer/          # service Python (API + lõi gap detection)
  clause_layer/
    parse.py           # PDF/Word/MD → text (markitdown)
    extract/clause.py  # tách Điều–Khoản–Điểm → clause_key
    extract/frame.py   # LLM bóc provision-frame (A-NEW2)
    frames.py          # data model ProvisionFrame / ConstraintType
    store.py           # embedding-retrieval cấp clause (FPT Vietnamese_Embedding)
    gap.py             # G1 Gap Classifier (code so sánh, severity)
    analyze.py         # pipeline: retrieval → frame → gap
    db.py              # lớp lưu clause (Postgres + pgvector, tùy chọn)
    storage.py         # object storage MinIO (bản gốc tài liệu)
    llm.py             # client FPT AI Inference (chat + embed)
    main.py            # FastAPI: POST /analyze + index nội bộ lúc khởi động
  tests/               # 22 unit test
ui/                    # React + Vite + cytoscape (Gap Graph)
benchmark/             # harness đo P/R/F1
raw_data/shb/          # tài liệu nội bộ SHB (Markdown, chuyển từ PDF/Word)
data/internal_docs.json # manifest tài liệu nội bộ (đọc lúc khởi động)
data/new_regulations/  # thông tư mẫu
specs/SPEC.md          # spec (trục v2 = gap detection ở §0)
tasks/ROADMAP.md       # lộ trình M0–M8 + trạng thái
docs/                  # architecture, api-contract, extraction-contract, giải pháp
```

---

