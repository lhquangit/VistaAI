# VistaAI — Compliance Gap Detection for Banking (VAIC 2026)

Hệ thống **phát hiện điểm lệch tuân thủ**: khi có một **thông tư/quy định mới**, đối chiếu với
**kho tài liệu nội bộ ngân hàng** (`raw_data/`) và chỉ ra các **điểm lệch** — mâu thuẫn giá trị,
thiếu sót, hoặc tham chiếu lỗi thời — kèm **đề xuất chỉnh sửa** và hiển thị trên **graph**.

> Chi tiết định hướng: [`specs/SPEC.md`](specs/SPEC.md) (§0). Lộ trình & trạng thái: [`tasks/ROADMAP.md`](tasks/ROADMAP.md).

---

## 1. Kiến trúc

```
                 ┌─────────────── clause_layer (FastAPI, :8100) ───────────────┐
 Thông tư mới ──▶│ parse → tách Điều/Khoản/Điểm → clause_key → resolver hiệu lực │
                 │ embed → tìm ứng viên nội bộ                                  │──▶ điểm lệch (JSON)
 raw_data/shb ──▶│ LLM (Model-hub: FPT/OpenAI/Anthropic/local) bóc frame → CODE so sánh │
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

## 3. Cấu hình khóa + chọn model (Model-hub)

Model không còn hard-code FPT — hệ dùng **Model-hub**: danh mục model khai báo ở
`clause_layer/config/models.yaml`, **secrets để ở env**. Doanh nghiệp triển khai tự
thêm/đổi model (API hoặc local); người dùng cuối chọn model **chat** ngay trên UI
lúc chạy.

```bash
cp clause_layer/.env.example clause_layer/.env
```
Điền các khóa cần dùng vào `clause_layer/.env` (mỗi entry trong `models.yaml` trỏ tới
một biến env qua `api_key_env`):
```ini
FPT_API_KEY=<khóa FPT>
# OPENAI_API_KEY=<...>          # nếu bật entry openai
# ANTHROPIC_API_KEY=<...>       # nếu bật entry anthropic
# OLLAMA_API_KEY=local          # local server bỏ qua giá trị này

# DB dùng chung với SAG cho amendment flow (versioning/analysis). Bỏ qua nếu chỉ demo /analyze.
# CLAUSE_DATABASE_URL=postgresql://sag:<pass>@localhost:55432/sag
```

**`config/models.yaml`** (rút gọn) — thêm model local chỉ cần đổi `base_url`:
```yaml
default_chat: fpt-deepseek        # model chat mặc định khi request không chọn
default_embedding: fpt-embed      # CỐ ĐỊNH lúc deploy (đổi phải re-index store)
models:
  - id: fpt-deepseek        # FPT (API)
    provider: openai_compatible
    base_url: https://mkp-api.fptcloud.com
    api_key_env: FPT_API_KEY
    chat_model: DeepSeek-V4-Flash
  - id: ollama-local        # Local (Ollama /v1) — không cần khóa
    provider: openai_compatible
    base_url: http://localhost:11434/v1
    api_key_env: OLLAMA_API_KEY
    chat_model: qwen2.5
  # + openai-gpt4o, anthropic-sonnet, fpt-embed …
```
- **Một adapter `openai_compatible`** phủ FPT / OpenAI / **Ollama · vLLM · LM Studio (local)** / Groq / Together — API hay local chỉ khác `base_url`.
- **Adapter `anthropic`** (chat, không embedding). Gemini: dùng entry `openai_compatible` trỏ base_url OpenAI-compat của Google, hoặc viết adapter mới.
- **Runtime picker chỉ đổi model CHAT.** Embedding cố định lúc deploy vì store index theo đúng một không gian embedding — đổi embedder ⇒ phải index lại.
- `GET /models` liệt kê model (không lộ secret) cho UI; request `/analyze`·`/ingest` gửi kèm `model_id`.

> `FPT_MODEL` / `FPT_EMBEDDING_MODEL` cũ **không còn dùng** — đã chuyển vào `models.yaml`.

---

## 4. Chạy hệ thống

### Cách 0 — Một lệnh chạy cả backend + UI (dev)

Sau khi đã tạo `clause_layer/.venv` (cài `requirements.txt`), `ui` đã `npm install`,
và điền `clause_layer/.env`:
```bash
npm install      # 1 lần, ở thư mục gốc — lấy concurrently
npm run dev      # chạy API (:8100) + UI (:5173) cùng lúc; Ctrl+C tắt cả hai
```
> `dev:api` dùng đường dẫn venv Windows (`.venv\Scripts\python.exe`). Trên macOS/Linux
> đổi thành `.venv/bin/python` trong `package.json`.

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

## 4b. Nạp văn bản luật: Thông tư thường vs Thông tư sửa đổi (`POST /ingest`)

`/ingest` tự **phân loại** văn bản upload rồi định tuyến (cần `CLAUSE_DATABASE_URL`):

- **Thông tư thường (REGULAR)** → lưu điều khoản thành clause/version + đối chiếu nội
  bộ → điểm lệch (flag) + ghi lại lần phân tích.
- **Thông tư sửa đổi, bổ sung (AMENDMENT)** → tìm **Thông tư gốc** đã nạp:
  - chưa nạp gốc → **BLOCKED "cần nạp Thông tư gốc trước"** (không đoán);
  - đã nạp nhưng nội bộ chưa đối chiếu xong (còn điểm lệch OPEN) → **BLOCKED**;
  - hợp lệ → trích delta (`Sửa đổi/Bổ sung/Bãi bỏ Khoản X Điều Y`), **áp vào gốc** qua
    versioning (đóng bản cũ + mở bản mới, ghi `AMENDS`/`SUPERSEDES`), rồi **so lại CHỈ
    các điều khoản bị đụng** với nội bộ hiện hành → flag mới cần xử lý.

Ranh giới giữ nguyên: **code/SQL quyết định version** (`versioning` + `resolver`), **LLM
chỉ đọc** (trích delta có fallback, provision-frame). Bảng amendment: `clause_documents`,
`clause_analyses`, `clause_analysis_gaps` (namespaced, migration `002`, không đụng SAG).

---

## 5. Kiểm thử

```bash
# clause_layer — offline (không cần DB/khóa): classifier, extractor, gap, model-hub…
cd clause_layer && . .venv/bin/activate && pytest -q -k "not resolver and not versioning and not store_db and not circular and not amend"

# clause_layer — đầy đủ (cần Postgres/pgvector): thêm resolver/versioning/amendment
export CLAUSE_DATABASE_URL=postgresql://sag:<pass>@localhost:55432/sag
pytest -q          # toàn bộ ~96 test

# UI build (typecheck + vite)
cd ui && npm run build

# Benchmark (mock)
cd benchmark && python3.12 -m venv .venv && . .venv/bin/activate && pip install pyyaml requests pytest
python -m benchmark.run --config both --mock --out reports/
```

---

## 6. Cấu trúc thư mục

```
clause_layer/          # service Python (API + lõi gap detection + amendment)
  clause_layer/
    parse.py           # PDF/MD → text (markitdown)
    extract/clause.py  # tách Điều–Khoản–Điểm → clause_key
    extract/frame.py   # LLM bóc provision-frame (A-NEW2)
    extract/doctype.py # phân loại REGULAR vs AMENDMENT + mã Thông tư gốc
    extract/amendment.py # trích delta AMEND/ADD/REPEAL từ Thông tư sửa đổi
    store.py           # embedding-retrieval cấp clause
    store_db.py        # persist documents + lịch sử analysis (migration 002)
    circular.py        # lưu Thông tư thành clause/version khi nạp
    amend.py           # điều phối amendment: guard gốc → áp delta → so lại
    gap.py             # G1 Gap Classifier (code so sánh, severity)
    resolver.py        # ⭐ Effective Version Resolver (SQL, deterministic)
    versioning.py      # transaction AMEND (đóng bản cũ + mở bản mới)
    db.py / models.py  # kết nối Postgres/pgvector + dataclass 3 bảng
    analyze.py         # pipeline: retrieval → resolver → frame → gap
    llm.py             # facade → Model-hub (chat + embed)
    modelhub/          # provider adapters + registry + hub (chọn model)
    main.py            # FastAPI: /analyze /ingest /models /clauses /health
  config/models.yaml   # danh mục model (secrets ở env)
  migrations/          # 001_init (3 bảng clause) · 002_amend (documents/analyses)
  tests/               # ~96 test (offline + DB vs pgvector)
ui/                    # React + Vite + cytoscape (Gap Graph + model picker)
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

- ✅ **Gap detection end-to-end** trên **dữ liệu SHB thật** (258 điều khoản), hiển thị trên UI.
- ✅ **Effective Version Resolver** (SQL, deterministic) + versioning transaction — test xanh vs pgvector; đã **cắm vào pipeline** gap (`analyze.py`).
- ✅ **Amendment flow** — `/ingest` phân loại REGULAR/AMENDMENT, áp delta vào Thông tư gốc, so lại điều khoản bị đụng (guard "cần nạp gốc").
- ✅ **Model-hub** — chọn model (FPT/OpenAI/Anthropic/local Ollama…) qua `models.yaml` + picker trên UI.
- ⏳ **Chưa xong:** đề xuất chỉnh sửa tự động (`remediation_text` = G6), vòng `/recheck` cập nhật OPEN/RESOLVED (G7 — cần cho "đã đối chiếu gốc" thực thụ), read endpoints `/graph`·`/timeline` từ DB, benchmark P/R/F1 thật, slide.
- ⚠️ **PDF NHNN** trong `raw_data/nhanuoc/` là bản scan/ký số — text OCR hỏng, chưa dùng được (cần OCR/MinerU). Demo dùng thông tư mẫu sạch.
- ⚠️ Quy định SHB nhiều điều khoản **định tính** → hệ **precision-first** trả "cần rà" thay vì bịa mâu thuẫn cứng.
- ⚠️ **Embedding cố định lúc deploy** (`default_embedding`) — đổi embedder phải index lại store; runtime picker chỉ đổi model chat.
