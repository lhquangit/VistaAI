# Track A — Data & Extraction: Implementation Plan + TODO

> Track A là **đầu nguồn dữ liệu**: soạn hero dataset + trích xuất Điều–Khoản–Điểm, sửa đổi, tham chiếu.
> Chất lượng ở đây quyết định benchmark thắng/thua và mọi thứ hiển thị trên graph/timeline.
> A **sinh JSON**, B **tiêu thụ** — ranh giới là `docs/extraction-contract.md` + golden fixtures.
> Nguồn: `specs/SPEC.md`, `TOPIC.md` (§5 Điều-Khoản-Điểm, §10 pipeline, §12 reference, §14 phân vai LLM/code).
> Tập task (map `tasks/todo.md`): T3, T4, T9, T11, T13 + effective-date & fixtures.

## ⭐ TRỤC v2 — Gap Detection (đọc trước tiên)

Lõi đổi sang **phát hiện điểm lệch** thông tư mới ↔ kho nội bộ SHB (`raw_data`). Track A giờ lo **dữ liệu THẬT + trích xuất phục vụ so lệch**, không còn hero tự chế.

**ĐỔI:**
- **T13 → BỎ hero tự chế.** Thay bằng dùng `raw_data` (3 PDF SHB thật).
- **T4b SAG ingest → G5** (xem dưới): thêm **clause-aligned chunking** (`heading_strict`, SPEC §0.9 — đã verify).

**MỚI (Track A):**
- **G5 [P0][A] Ingest raw_data + clause-aligned chunking** — parse 3 PDF SHB thật; Clause Extractor **xuất Markdown heading-per-clause** + đặt SAG `document_chunk_mode=heading_strict` → chunk trùng ranh giới clause, `source_chunk_id ↔ clause_key` 1-1 (gộp sub-chunk nếu Khoản vượt `max_tokens`). ⚠️ **rủi ro #1 mới**: bố cục PDF tiếng Việt. Files: `SAG/.env`, `clause_layer/clause_layer/extract/{clause,chunking}.py`, `ingest_hooks.py`.
- **A-NEW1 [P0][A] Soạn 1–2 THÔNG TƯ MỚI test** — văn bản cố tình lệch với `raw_data` đủ 3 loại (CONTRADICTION giá trị, MISSING yêu cầu mới, STALE_REF dẫn chiếu cũ). Là input cho `/analyze` + benchmark. Files: `data/new_regulations/*.md`.
- **A-NEW2 [P0][A] Provision-frame Extractor** ✅ DONE (offline) — LLM (FPT AI Inference) bóc `{subject, obligation, constraint_type, value, unit, direction, references}` từ 1 clause → `ProvisionFrame`; code chuẩn hoá/validate. `chat_json` **injectable** → **4 test offline xanh** (map field, sanitize giá trị xấu, parse JSON có fences). Feed G1. Files: `clause_layer/clause_layer/extract/frame.py`, `clause_layer/clause_layer/llm.py`, `tests/test_frame.py`. **Còn lại:** chạy live cần `FPT_API_KEY`+`FPT_MODEL`.
- **G4 [P0][A+C] Gold điểm lệch** — cùng C gắn nhãn tập điểm lệch đúng cho (thông-tư test ↔ `raw_data`) → `benchmark/gaps.yaml` cho P/R/F1.

**GIỮ tái dùng:** Clause Extractor (T3, nay xuất thêm heading), Reference Extractor (T9 → dùng cho STALE_REF), Amendment Extractor (T11 → dùng khi re-ingest bản sửa), Effective-date (T4c), golden fixtures (T13b). Xem `SPEC.md §0.5`.

---

## Architecture Decisions (Track A)
- **LLM đọc/trích, KHÔNG quyết định version.** A chỉ *đề xuất* operation JSON; B ghi DB & chọn hiệu lực.
- **Regex làm khung + LLM structured cho bố cục khó** (TOPIC.md §14): tách Điều-Khoản-Điểm chuẩn bằng regex; văn bản rối → Claude structured output (tool-use).
- **Dữ liệu hero soạn SẠCH, CHUẨN** để giảm biến số extraction — đây là bài thi, không phải xử lý mọi văn bản phi chuẩn (ngoài phạm vi MVP).
- **Fixtures-first:** mỗi extractor có `*.input.txt` + `*.expected.json`; A test độc lập, B tiêu thụ `expected.json` — hai bên không chờ nhau.

## Hợp đồng A phải giữ (coordination)
1. **Sinh đúng shape cho B** — `docs/extraction-contract.md` (Clause / AMEND / REPLACE_TEXT / PARTIALLY_REPLACE / REPEAL / REFERENCE). A tick xác nhận + code cho khớp.
2. **Cung cấp gold cho C** — cùng C soạn `benchmark/questions.yaml` gold answers dựa trên hero dataset A tạo (để benchmark chấm đúng).

## Dependency graph (Track A)
```
A0 chốt extraction-contract + dựng fixtures ─┐
A1 hero batch-1 (gốc + sửa đổi) ─────────────┤
                                              ├─► A2 Clause Extractor ─► (feed B ingest)
A7 Effective-date extractor ──────────────────┘
A2 ─► A4 Reference Extractor ─┐
   ─► A5 Amendment/Partial Extractor ─┼─► A6 hero batch-2 (cross-ref/conflict/partial)
                                      └─► A8 golden fixtures đủ 4 nhóm
A6 ─► A9 freeze dataset + gold answers (cùng C) ─► hỗ trợ C benchmark LIVE
```
**Ưu tiên:** A1+A2 sớm (B cần clause để test ingest; C cần data để bỏ mock). A6 phải xong trước khi C chạy benchmark thật.

---

## Phase 1 — Nền dữ liệu + clause (Ngày 1)

### A0: Chốt extraction-contract + dựng khung fixtures
**Description:** Tick xác nhận `docs/extraction-contract.md`; tạo thư mục fixtures + 1 mẫu mỗi loại.
**Acceptance:**
- [ ] Tick "A xác nhận" trong `extraction-contract.md`.
- [ ] `clause_layer/tests/fixtures/extract/` có ≥1 cặp `*.input.txt`/`*.expected.json` mẫu.
**Verification:** B đọc fixtures parse được; shape khớp contract.
**Dependencies:** None
**Files:** `docs/extraction-contract.md`, `clause_layer/tests/fixtures/extract/*`
**Scope:** S

### A1: Soạn hero batch-1 (văn bản gốc + văn bản sửa đổi 1 khoản)  (T4)
**Description:** 2 văn bản `.md` mô phỏng thông tư ngân hàng: doc gốc (Điều 8 Khoản 2 = "5 ngày") + doc sửa đổi ("3 ngày", hiệu lực 2026-07-01).
**Acceptance:**
- [ ] Cấu trúc Điều–Khoản–Điểm rõ ràng; ngày hiệu lực tường minh; cùng target `clause_key`.
- [ ] Nội dung tiếng Việt tự nhiên, sát văn phong pháp lý.
**Verification:** đọc tay thấy đúng kịch bản amendment; A2 tách ra 1 clause 2 version.
**Dependencies:** None
**Files:** `data/hero/doc1_original.md`, `data/hero/doc2_amend.md`
**Scope:** S

### A2: Clause Extractor (Điều–Khoản–Điểm → clause_key)  ⭐ (T3)
**Description:** Regex tách Điều/Khoản/Điểm + giữ parent–child; bố cục khó → Claude structured output. Trả JSON `clauses[]` theo contract §1.
**Acceptance:**
- [ ] Tách đúng `article_no/clause_no/point_no` + `content` + `parent` + `source_chunk_id`.
- [ ] `confidence` cho mỗi clause; bố cục chuẩn dùng regex (không tốn LLM).
**Verification:** `pytest tests/test_clause_extract.py` khớp golden fixture của A1.
**Dependencies:** A0, A1
**Files:** `clause_layer/clause_layer/extract/clause.py`, `tests/test_clause_extract.py`
**Scope:** M

### A3: SAG ingest tiếng Việt
**Description:** Cấu hình SAG parse + embedding cho tiếng Việt; ingest hero batch-1; lấy `source_chunk_id` để nối clause↔chunk.
**Acceptance:**
- [ ] Ingest doc tiếng Việt không lỗi; chunk trả về có `source_chunk_id` dùng được cho A2.
- [ ] Prompt/ngôn ngữ cấu hình VI (SAG mặc định `en`).
**Verification:** search SAG 1 câu tiếng Việt trả chunk đúng; A2 map được chunk→clause.
**Dependencies:** B1 (SAG chạy), A1
**Files:** `SAG/.env` (cấu hình), `clause_layer/clause_layer/extract/ingest_hooks.py`
**Scope:** M · ⚠️ rủi ro cao (embedding/parse tiếng Việt)

### A7: Effective-date Extractor (regex + LLM)
**Description:** Trích `effective_from` từ câu "có hiệu lực từ ngày…"/"kể từ…"; chuẩn hoá ISO.
**Acceptance:**
- [ ] Bắt các mẫu ngày phổ biến; thiếu → trả `null` (B đặt PENDING).
**Verification:** `pytest tests/test_effective_date.py` các mẫu ngày.
**Dependencies:** A0
**Files:** `clause_layer/clause_layer/extract/dates.py`, `tests/test_effective_date.py`
**Scope:** S

### ✅ Checkpoint P1 (cuối Ngày 1)
- [ ] A2 tách đúng batch-1 (test xanh); B ingest được clause; C có data thật cho tab list.

---

## Phase 2 — Sửa đổi, tham chiếu, phần còn lại của hero (Ngày 2)

### A4: Reference Extractor → JSON `REFERENCE`  (T9)
**Description:** Trích quan hệ "theo Điều X Quy định Y" → JSON contract §3.
**Acceptance:**
- [ ] Trả `{operation:REFERENCE, source_clause, target, confidence}`; nhận diện được dẫn chiếu liên văn bản.
**Verification:** `pytest tests/test_reference.py` khớp fixture; B ghi `REFERENCES`.
**Dependencies:** A2
**Files:** `clause_layer/clause_layer/extract/reference.py`, `tests/test_reference.py`
**Scope:** M

### A5: Amendment / Supersession / Partial-replace Extractor  (T11)
**Description:** Nhận diện `AMEND` / `REPLACE_TEXT` / `PARTIALLY_REPLACE` / `REPEAL` → JSON contract §2.
**Acceptance:**
- [ ] Mỗi op trả đúng field; `REPLACE_TEXT` có `old_text`/`new_text`.
- [ ] Guardrail: `old_text` khớp 0/>1 lần → set `needs_review` (không tự áp).
**Verification:** golden fixtures cho từng op (`tests/test_amendment.py`).
**Dependencies:** A2
**Files:** `clause_layer/clause_layer/extract/amendment.py`, `tests/test_amendment.py`
**Scope:** M

### A6: Soạn hero batch-2 (cross-ref + conflict + partial)  (T13)
**Description:** Bổ sung để đủ 4 nhóm benchmark: 1 partial-replace (điểm b), 1 cặp cross-reference, 1 cặp **cố tình mâu thuẫn** (5 ngày vs 3 ngày).
**Acceptance:**
- [ ] Tổng 4–6 văn bản phủ đủ 4 nhóm; ingest sạch; graph hiện đủ REFERENCES/AMENDS/SUPERSEDES/CONFLICT.
**Verification:** ingest toàn bộ không lỗi; C thấy đủ quan hệ trên graph.
**Dependencies:** A1, A5
**Files:** `data/hero/*.md`
**Scope:** M

### A8: Golden fixtures đủ 4 nhóm
**Description:** Hoàn thiện bộ `*.input.txt`/`*.expected.json` cho clause/reference/amendment/partial để A & B test độc lập.
**Acceptance:**
- [ ] Mỗi nhóm ≥1 fixture; B versioning test đọc được `expected.json`.
**Verification:** `pytest` cả A và B (versioning) xanh trên fixtures.
**Dependencies:** A2, A4, A5
**Files:** `clause_layer/tests/fixtures/extract/*`
**Scope:** S

### ✅ Checkpoint P2 (cuối Ngày 2)
- [ ] Toàn bộ hero ingest sạch; 4 extractor test xanh; C chạy benchmark LIVE thấy extended > standard.

---

## Phase 3 — Freeze & chất lượng (Ngày 3)

### A9: Freeze dataset + gold answers (cùng C)
**Description:** Chốt hero dataset; cùng C soạn ~24–40 câu `questions.yaml` với gold (clause kỳ vọng, version hiệu lực, must_exclude, is_conflict).
**Acceptance:**
- [ ] ≥24 câu chia đều 4 nhóm; gold khớp dữ liệu thật; dataset không đổi sau mốc freeze.
**Verification:** C chạy benchmark final ổn định; số không nhảy do dữ liệu đổi.
**Dependencies:** A6
**Files:** `data/hero/*` (freeze), `benchmark/questions.yaml` (cùng C)
**Scope:** M

### A10: Rà chất lượng extraction + sửa case sai
**Description:** Chạy extractor trên toàn hero, soi case tách sai/nhầm op, tinh chỉnh prompt/regex.
**Acceptance:**
- [ ] Không còn clause tách sai cấu trúc trên hero; op nhận diện đúng.
**Verification:** review tay + fixtures xanh.
**Dependencies:** A2, A4, A5
**Files:** `clause_layer/clause_layer/extract/*`
**Scope:** S

### ✅ Checkpoint P3 (DoD Track A)
- [ ] Hero freeze; mọi extractor test xanh; gold answers khớp; C benchmark final chạy trên dữ liệu A.

---

## Rủi ro Track A
| Risk | Impact | Mitigation |
|---|---|---|
| Extraction tiếng Việt tách sai cấu trúc | **Cao (rủi ro #1 dự án)** | Regex làm khung + LLM structured; hero soạn sạch chuẩn để giảm biến số; golden fixtures |
| SAG parse/embedding tiếng Việt kém | Cao | Thử sớm ở A3; nếu kém, cân nhắc model embedding đa ngữ |
| Hero dataset không phản ánh 4 nhóm | Cao | A6 thiết kế có chủ đích từng nhóm; C review gold sớm |
| A↔B lệch shape | Med | `extraction-contract.md` + fixtures là ranh giới cứng |
| Chờ B schema để ghi DB | Thấp | A sinh JSON + fixtures độc lập; B cắm sau |

## Việc làm SỚM để mở khóa
1. **A1 hero batch-1 + A2 Clause Extractor** → B test ingest, C bỏ mock cho tab list.
2. **A6 hero batch-2** → điều kiện tiên quyết để C chạy benchmark LIVE (C6).

## Open Questions
- Dùng embedding model nào cho tiếng Việt trong SAG? (mặc định của SAG có đủ tốt không → thử ở A3.)
- Hero dataset mô phỏng hoàn toàn hay dựa trên văn bản NHNN thật (rút gọn)? (khuyến nghị: mô phỏng — kiểm soát được kịch bản 4 nhóm.)
