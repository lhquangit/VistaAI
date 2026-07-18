# VistaAI — Compliance Gap Detection for Banking (VAIC 2026)

Hệ thống **phát hiện điểm lệch tuân thủ**: khi có một **thông tư/quy định mới**, đối chiếu với
**kho tài liệu nội bộ ngân hàng** (`raw_data/`) và chỉ ra các **điểm lệch** — mâu thuẫn giá trị,
thiếu sót, hoặc tham chiếu lỗi thời — kèm **đề xuất chỉnh sửa** và hiển thị trên **graph**.

> Chi tiết định hướng: [`specs/SPEC.md`](specs/SPEC.md) (§0). Lộ trình & trạng thái: [`tasks/ROADMAP.md`](tasks/ROADMAP.md).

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

 SAG (Docker :8000/:3000) — TÙY CHỌN: parse nâng cao + baseline RAG cho benchmark + tab Graph/Timeline phụ
```

**Nguyên tắc lõi:** LLM đọc/trích/giải thích; **code so sánh & quyết định điểm lệch** (tái lập, precision-first).

**Thành phần:**
- `clause_layer/` — service Python: parse, tách clause, embedding-retrieval, Gap Classifier, API `/analyze`.
- `ui/` — React + Vite + cytoscape: màn **Điểm lệch** (Gap Graph) + tab phụ.
- `SAG/` — nền retrieval (Zleap-AI), chạy Docker; **tùy chọn** cho demo lõi.
- `raw_data/shb/` — tài liệu nội bộ SHB thật (PDF). `data/new_regulations/` — thông tư mẫu.

---

## 2. Yêu cầu

- **Python 3.12+**, **Node 20+**
- **API key FPT AI Inference** (chat + embedding) — https://ai-docs.fptcloud.com/fpt-ai-inference/fpt-ai-inference/quickstart
- Docker (chỉ khi chạy SAG — cách đầy đủ)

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

### Cách A — Demo gap detection (tối thiểu, KHÔNG cần Docker/SAG)

Chỉ cần `clause_layer` + `ui` + khóa FPT.

**4A.1 — clause_layer API (:8100)**
```bash
cd clause_layer
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn clause_layer.main:app --port 8100
```
Khởi động sẽ index toàn bộ điều khoản trong `raw_data/shb/` (log: `indexed N clause nội bộ từ 3 tài liệu`).
Kiểm tra: `curl http://localhost:8100/health`

**4A.2 — UI (:5173)** — terminal khác
```bash
cd ui
npm install
VITE_USE_MOCK=false npm run dev
```
Mở http://localhost:5173 → tab **Điểm lệch** → bấm **① Phân tích thông tư mới** →
xem điểm lệch trên graph, click cạnh để xem nội bộ ↔ thông tư + đề xuất + trích dẫn.

> Nạp thông tư của bạn: dùng nút upload (PDF/Word/MD) — hoặc mặc định dùng `data/new_regulations/tt-mau-2026.md`.

**Chạy UI ở chế độ mock** (không cần backend/khóa, chỉ xem giao diện): bỏ `VITE_USE_MOCK=false` (mặc định `true`).

### Cách B — Đầy đủ (thêm SAG)

Chạy Cách A trước, rồi thêm SAG cho baseline benchmark + tab Graph/Timeline:

```bash
# cấu hình SAG/.env: LLM + embedding trỏ FPT (xem tasks/track-b-todo.md B1)
#   SAG_EMBEDDING_MODEL=Vietnamese_Embedding
#   SAG_EMBEDDING_BASE_URL=https://mkp-api.fptcloud.com   (KHÔNG /v1)
#   SAG_EMBEDDING_API_KEY / SAG_LLM_* = khóa FPT
cd SAG
docker compose -f compose.yaml up -d --build     # SQLite + LanceDB (mặc định, đã kiểm chứng)
```
Web SAG: http://localhost:3000 · API: http://localhost:8000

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
    parse.py           # PDF/MD → text (markitdown)
    extract/clause.py  # tách Điều–Khoản–Điểm → clause_key
    extract/frame.py   # LLM bóc provision-frame (A-NEW2)
    store.py           # embedding-retrieval cấp clause (FPT Vietnamese_Embedding)
    gap.py             # G1 Gap Classifier (code so sánh, severity)
    analyze.py         # pipeline: retrieval → frame → gap
    llm.py             # client FPT AI Inference (chat + embed)
    main.py            # FastAPI: POST /analyze
  tests/               # 22 unit test
ui/                    # React + Vite + cytoscape (Gap Graph)
SAG/                   # nền retrieval (Docker) — tùy chọn
benchmark/             # harness đo P/R/F1
raw_data/shb/          # tài liệu nội bộ SHB (PDF)
data/new_regulations/  # thông tư mẫu
specs/SPEC.md          # spec (trục v2 = gap detection ở §0)
tasks/ROADMAP.md       # lộ trình M0–M8 + trạng thái
docs/                  # api-contract.md, extraction-contract.md
```

---

## 7. Trạng thái & giới hạn (thẳng thắn)

- ✅ **Chạy được (M0–M5):** phát hiện điểm lệch end-to-end trên **dữ liệu SHB thật** (258 điều khoản), hiển thị trên UI.
- ⏳ **Chưa xong:** đề xuất chỉnh sửa tự động (`remediation_text`), vòng `/recheck` (đã-sửa/chưa), benchmark P/R/F1 thật, slide.
- ⚠️ **PDF NHNN** trong `raw_data/nhanuoc/` là bản scan/ký số — text OCR hỏng, chưa dùng được (cần OCR/MinerU). Demo dùng thông tư mẫu sạch.
- ⚠️ Quy định SHB nhiều điều khoản **định tính** → hệ **precision-first** trả "cần rà" thay vì bịa mâu thuẫn cứng.
