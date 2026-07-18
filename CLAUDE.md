# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Trạng thái dự án

**VistaAI** — bản dự thi VAIC 2026: Advanced RAG Knowledge Base cho tài liệu ngân hàng (SHB). Deadline **3 ngày**, nhóm 3 người.

Hiện repo mới ở **giai đoạn planning, CHƯA có code**. Nguồn sự thật, đọc theo thứ tự:
- `TOPIC.md` — đề bài gốc (bất biến).
- `specs/SPEC.md` — spec thi hành (kiến trúc, tech stack, boundaries, 7 Acceptance Criteria).
- `tasks/plan.md` — kế hoạch 3 ngày, 3 track song song, checkpoint.
- `tasks/todo.md` — 23 task (T0–T22) xếp theo phụ thuộc, mỗi task có Acceptance/Verify/Files.

Khi implement, **theo đúng thứ tự task trong `todo.md`** và cập nhật spec nếu quyết định đổi.

## Ý tưởng cốt lõi (phải hiểu trước khi sửa gì)

Đây là một **lớp mỏng "Clause Versioning" đặt trên SAG**, không phải hệ RAG mới. Ranh giới trách nhiệm là bất biến:

> **SAG** tìm đủ bằng chứng liên quan (multi-hop retrieval). **Clause Versioning Layer** quyết định bằng chứng nào *có hiệu lực*. **LLM (Claude)** chỉ nhận bằng chứng đã lọc để tổng hợp + giải thích.

Hệ quả thiết kế **không được vi phạm**:
- **Việc chọn phiên bản hiệu lực là của CODE/SQL, không phải LLM** — vì ngày ban hành ≠ ngày hiệu lực. Xem `Effective Version Resolver` (`resolver.py`, quy tắc SQL ở `SPEC.md §8` / `TOPIC.md §11`).
- LLM chỉ dùng để **đọc/trích xuất** (structured output qua tool-use) và **sinh câu trả lời** — không dùng để quyết định version, không parse free-text.
- Thay thế **một phần** chỉ tạo version mới cho đúng clause con (vd điểm `b`), **không** đánh dấu cả Khoản/văn bản hết hiệu lực.
- Conflict Detector chỉ **cảnh báo**, không tự phán quyết pháp lý.

## Kiến trúc tích hợp (cần đọc nhiều file mới hiểu)

Hai hệ chạy cạnh nhau, **dùng chung một Postgres/pgvector**:

1. **SAG** (`SAG/`, chạy nguyên bản qua Docker) — Next.js web + FastAPI, engine `zleap-sag` (`DataEngine`). Cung cấp ingest (chunk+event+entity), retrieval 2 chế độ `vector`/`multi`, citation, graph. **Không sửa lõi SAG.**
2. **Clause Layer** (`clause_layer/`, FastAPI riêng) — của chúng ta. Gọi SAG qua `DataEngine`/REST rồi hậu xử lý.

Luồng query (điểm khác biệt nằm ở đây):
```
Câu hỏi + as_of_date
 → SAG retrieval (multi) lấy top 30-50 chunk (mỗi chunk có source_chunk_id)
 → map chunk → clause_key → nhóm theo clause
 → Effective Version Resolver lọc theo hiệu lực   ← lõi ăn điểm
 → đi theo REFERENCES lấy clause đích (resolve tiếp)
 → Conflict Detector (LLM compare) trên clause cùng chủ đề
 → rerank → top 5-10 bằng chứng hợp lệ → Claude sinh answer + citation + cảnh báo
```
Mô hình dữ liệu = 3 bảng `clauses` / `clause_versions` / `clause_relations` (DDL đầy đủ ở `TOPIC.md §9`). Mọi thao tác đổi version chạy trong **một transaction**.

**Standard-RAG baseline** (để benchmark) = SAG `vector` mode thô, KHÔNG resolver/reference — cố tình để nó trả bản cũ.

## Chiến lược "Hero dataset kép"

Một bộ dữ liệu duy nhất (`data/hero/*.md`, 4–6 văn bản mô phỏng) vừa là **câu hỏi benchmark** (4 nhóm: cross-reference, amendment, partial-supersession, conflict) vừa là thứ hiện trên **graph demo**. Số (benchmark) và hình (graph) chứng minh cùng một điều. Ưu tiên #1 của cả dự án = **benchmark thắng standard RAG**, đặc biệt ở *effective-version accuracy* và *superseded-exclusion accuracy*.

## Commands (theo `SPEC.md §3` — chạy khi code đã có)

```bash
# SAG foundation (Postgres+pgvector, api :8000, web :3000)
cd SAG && docker compose up -d --build

# Clause layer service (:8100)
cd clause_layer && python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
uvicorn clause_layer.main:app --reload --port 8100

# Ingest hero dataset (clause extraction + versioning)
python -m clause_layer.ingest --dir data/hero

# Benchmark: standard RAG vs SAG-extended
python -m benchmark.run --config both --questions benchmark/questions.yaml --out reports/

# Demo UI (graph + timeline, :5173)
cd ui && npm install && npm run dev

# Tests
cd clause_layer && pytest -q
cd clause_layer && pytest tests/test_resolver.py -q      # chạy 1 file test
cd clause_layer && pytest tests/test_resolver.py::test_superseded_past -q  # chạy 1 test
```

## Tech stack

Python 3.11 (FastAPI, `zleap-sag`, pytest) · PostgreSQL 16 + pgvector · LLM = **FPT AI Inference** (OpenAI-compatible, base `https://mkp-api.fptcloud.com`, `openai` SDK, model qua `FPT_MODEL`; structured output = prompt JSON + `llm.parse_json`) · React + Vite + cytoscape.js. `FPT_API_KEY` để trong `.env` (đã gitignore).

## Boundaries

- **Ask first:** đổi schema 3 bảng khỏi `TOPIC.md §9`; thêm dependency nặng; sửa lõi retrieval/frontend SAG (mặc định KHÔNG).
- **Testing ưu tiên:** lõi `resolver`/`versioning` phải xanh 100% (đây là chỗ ăn điểm), mục tiêu ~90% coverage; extractor test bằng golden fixtures + mock LLM; UI chỉ demo-grade.
- Tài liệu tiếng Việt → cấu hình prompt/parse tiếng Việt (SAG mặc định `en`).
