# Track B — Versioning Core: Implementation Plan + TODO

> Track B là **đường găng của cả dự án**: schema + Effective Version Resolver + `/ask`.
> A ghi dữ liệu vào schema của B; C gọi API của B. **B chậm = cả nhóm chậm.**
> Nguồn: `specs/SPEC.md`, `TOPIC.md` (§9 DDL, §11 Resolver, §13 Conflict), `docs/api-contract.md`.
> Tập task (map sang `tasks/todo.md`): T0, T1, T2, T5, T6, T7, T10, T12, T14, T17 + 2 task API đọc.

## ⭐ TRỤC v2 — Gap Detection (đọc trước tiên)

Lõi đổi sang **phát hiện điểm lệch** thông tư mới ↔ nội bộ. Nền versioning (schema, Resolver, transaction) **tái dùng nguyên**, phục vụ so lệch + vòng re-check cấp điều khoản (QĐ-1). **`/ask` chatbot đóng băng.**

**ĐỔI:**
- **T14 Conflict Detector → G1 Gap Classifier** (nội-bộ ↔ thông-tư, 3 loại + severity).
- **Đường găng mới:** T2 schema → T6 Resolver → **G1 → G2** (thay cho T7 `/ask`).

**MỚI (Track B):**
- **G1 [P0][B] Gap Classifier core** ⭐ ✅ DONE — nhận provision-frame (từ A) của clause thông-tư + ứng viên nội-bộ → **code** so frame → CONTRADICTION/MISSING/STALE_REF + severity **bảng luật** (SPEC §0.10). **Precision-first** (QĐ-2): mơ hồ → `needs_review`. **10 unit test xanh** (quy đổi đơn vị thời gian, RATE→HIGH, STALE_REF ưu tiên, needs_review, xếp severity). Files: `clause_layer/clause_layer/{frames,gap}.py`, `tests/test_gap.py`. **Còn lại (G2):** cắm provision-frame thật (A-NEW2) + SAG multi sinh ứng viên + wrap vào `/analyze`.
- **G2 [P0][B] POST /analyze** — nạp thông tư mới → tách clause → mỗi clause: SAG `multi` sinh ứng viên + Resolver + G1 → danh sách gap xếp severity + `analysis_id`. Lưu `gap_analyses`+`gaps`. Files: `main.py`, `analyze.py`, migration `002_gaps.sql`.
- **G6 [P0][B] Remediation Generator** — LLM viết lại **văn bản điều khoản nội bộ** cho khớp thông tư (giữ số Điều/Khoản + văn phong, chỉ đổi chỗ lệch) → `remediation_text` (AC-G5). Files: `remediation.py`, `tests/test_remediation.py`.
- **G7 [P0][B] POST /recheck + gap status (cấp điều khoản, QĐ-1)** — upload bản nội bộ đã sửa → **tái ingest → tạo ClauseVersion mới** (tái dùng T5 versioning) → chạy lại gap, đối chiếu theo `gap_id` → OPEN/RESOLVED/NEW (AC-G6). Files: `main.py`, `recheck.py`.

**GIỮ tái dùng:** schema 3 bảng (T2), Effective Version Resolver (T6 ⭐ — chọn bản nội-bộ hiệu lực để so), Versioning transaction (T5 — dùng cho re-ingest bản sửa), read endpoints (T7b), cross-reference (T10 → STALE_REF). **Đóng băng:** `/ask` (T7). Xem `SPEC.md §0.5`.

---

## Architecture Decisions (Track B)
- **Code quyết định version, KHÔNG phải LLM.** Resolver là SQL thuần, deterministic (TOPIC.md §11).
- Mọi thao tác đổi version chạy trong **một transaction** (đóng version cũ + mở version mới nguyên tử).
- `/ask` phục vụ **cả 2 mode** (`standard` | `extended`) dùng **chung một bộ sinh answer** — chỉ khác lớp retrieval/resolver (Cách A, xem `docs/api-contract.md`).
- clause_layer là service FastAPI riêng; gọi SAG qua `zleap-sag DataEngine`/REST, **không sửa lõi SAG**.

## Hai "hợp đồng" B phải giữ (coordination)
1. **Tiêu thụ đầu ra của A** — JSON các operation trích xuất (`AMEND` / `REPLACE_TEXT` / `PARTIALLY_REPLACED` / `REFERENCES`).
   → Cùng A chốt `docs/extraction-contract.md` sáng D1; hai bên làm song song bằng **golden fixtures** (B không chờ A chạy LLM thật).
2. **Cung cấp API cho C** — `POST /ask` (có `mode`), `GET /clauses`, `GET /graph`, `GET /timeline/{clause_key}`.
   → Shape đã có ở `docs/api-contract.md` (C viết). **B tick xác nhận + implement đúng shape** (đặc biệt `evidence[]`, `warnings[]`).

## Dependency graph (Track B)
```
B0 repo init ─┐
B1 SAG chạy ──┤
B2 schema ⭐ ──┼─► unblock A (ghi clause) + C (đọc clause)
              │
B3 versioning(AMEND) ─► B4 Resolver ⭐ ─► B5 /ask v0 (+mode) ─► unblock C chạy live
                                    │
B6 read endpoints (/clauses,/graph,/timeline) ─► unblock C bỏ mock
                                    │
B7 reference-following ─┬─ B8 partial supersession ─┬─ B9 conflict ─► B10 resolver edge-cases ─► B11 rerank+citation
   (cần A: reference)   │  (cần A: amendment ops)   │  (dùng SAG retrieval)
```
**Bất khả xâm phạm:** B2 → B4 → B5. Xong 3 cái này là mở khóa gần hết việc của A và C.

---

## Phase 1 — Foundation (Ngày 1): mở khóa cả nhóm

### B0: Khởi tạo repo VistaAI  (T0)
**Description:** `git init`, remote origin, `.gitignore` (đã có), `.env.example`, push commit đầu.
**Acceptance:**
- [ ] `git remote -v` = https://github.com/rablyubvi/VistaAI.git; `.env` KHÔNG bị track.
- [ ] `.env.example` có `FPT_API_KEY=`, `FPT_MODEL=`, `DATABASE_URL=`.
- [ ] Push commit đầu (TOPIC.md + specs + tasks + docs + ui + benchmark).
**Verification:** clone lại về máy khác thấy đủ file; `git status` sạch.
**Dependencies:** None
**Files:** `.gitignore` (có sẵn), `.env.example`, `README.md`
**Scope:** S

### B1: Dựng lại SAG trên Postgres/pgvector  (T1)
**Description:** `docker compose up` SAG với Postgres+pgvector; ingest thử 1 file tiếng Việt.
**Acceptance:**
- [ ] web :3000 + api :8000 chạy; DB là Postgres+pgvector (không SQLite/LanceDB).
- [ ] **Cấu hình embedding = FPT `Vietnamese_Embedding`** qua env SAG (đã verify `core/config.py` hỗ trợ, OpenAI-compatible): `SAG_EMBEDDING_MODEL=Vietnamese_Embedding`, `SAG_EMBEDDING_BASE_URL=https://mkp-api.fptcloud.com` (⚠️ KHÔNG `/v1`), `SAG_EMBEDDING_API_KEY=<fpt>`, tùy chọn `SAG_EMBEDDING_DIMENSIONS`. Cũng nên trỏ **SAG LLM** (`SAG_LLM_*`) sang FPT cho ingest extraction. Thử 1 lượt để chắc endpoint.
- [ ] Ingest 1 file tiếng Việt → retrieval `multi` trả chunk có `source_chunk_id`.
**Verification:** gọi API search SAG trả ≥1 chunk; xem trên web.
**Dependencies:** None (song song B0)
**Files:** `SAG/.env`, `SAG/docker-compose.yml`
**Scope:** M · ⚠️ rủi ro cấu hình tiếng Việt + embedding model

### B2: Migrations 3 bảng + kết nối DB  ⭐ (T2) — MỞ KHÓA A & C
**Description:** Tạo `clauses`, `clause_versions`, `clause_relations` đúng DDL TOPIC.md §9.
**Acceptance:**
- [ ] 3 bảng đúng cột + constraints (UNIQUE clause_key, CHECK effective_to>from, enum status/change_type/relation_type).
- [ ] `db.py` (pool) + `models.py` (dataclass/ORM) chèn-đọc được 1 clause + 2 version.
**Verification:** `psql \dt` thấy 3 bảng; script chèn/đọc chạy OK.
**Dependencies:** B0
**Files:** `clause_layer/migrations/001_init.sql`, `clause_layer/clause_layer/db.py`, `models.py`
**Scope:** M
> **Làm SỚM nhất có thể** — A cần để ghi clause, C cần để đọc.

### B3: Versioning transaction (AMEND)  (T5)
**Description:** Áp amendment: đóng version cũ + mở version mới trong 1 transaction, ghi quan hệ.
**Acceptance:**
- [ ] Đặt `effective_to` + `SUPERSEDED` cho version cũ; tạo version mới `ACTIVE`; ghi `AMENDS`/`SUPERSEDES`.
- [ ] Rollback nếu bất kỳ bước nào lỗi (nguyên tử).
**Verification:** `pytest tests/test_versioning.py` khớp bảng §10.2 (5 ngày→SUPERSEDED, 3 ngày→ACTIVE).
**Dependencies:** B2
**Files:** `clause_layer/clause_layer/versioning.py`, `tests/test_versioning.py`
**Scope:** M

### B4: Effective Version Resolver + test  ⭐ (T6) — LÕI ĂN ĐIỂM
**Description:** Chọn version hiệu lực theo `as_of_date` bằng SQL thuần (TOPIC.md §11.1).
**Acceptance:**
- [ ] SQL: `effective_from <= as_of AND (effective_to IS NULL OR as_of < effective_to) AND status NOT IN (...)`.
- [ ] SUPERSEDED quá khứ vẫn hợp lệ; loại PENDING/INVALID/CANCELLED.
- [ ] ≥2 version cùng hiệu lực → raise `VERSION_CONFLICT` (KHÔNG tự chọn số lớn hơn).
**Verification:** `pytest tests/test_resolver.py` phủ ≥5 mốc thời gian, xanh 100%.
**Dependencies:** B2
**Files:** `clause_layer/clause_layer/resolver.py`, `tests/test_resolver.py`
**Scope:** M

### B5: answer.py + POST /ask (2 mode) + citation  (T7) — MỞ KHÓA C LIVE
**Description:** `/ask` nhận `{question, as_of_date, mode}`; extended = SAG multi → group clause_key → resolver → LLM; standard = SAG vector thô (bỏ resolver). Chung bộ sinh answer.
**Acceptance:**
- [ ] Response đúng shape `docs/api-contract.md`: `answer, citations[], warnings[], evidence[], mode`.
- [ ] `mode=extended` trả version hiệu lực; `mode=standard` trả chunk thô (có thể là bản cũ).
- [ ] Citation có tên văn bản + Điều/Khoản/Điểm + chunk_id (AC-01).
**Verification:** `curl POST /ask` cả 2 mode; C đổi `VITE_USE_MOCK=false` gọi được.
**Dependencies:** B4 (+ B1 SAG, + A có ≥1 clause để trả)
**Files:** `clause_layer/clause_layer/answer.py`, `main.py`
**Scope:** M

### ✅ Checkpoint P1 (cuối Ngày 1)
- [ ] B2/B4 test xanh; `/ask` trả đúng shape; C gọi live được 1 câu. **A & C không còn bị B chặn.**

---

## Phase 2 — Điểm khác biệt (Ngày 2)

### B6: Read endpoints /clauses, /graph, /timeline  (T7b trong todo.md chung)
**Description:** 3 endpoint đọc cho UI của C (query thẳng 3 bảng).
**Acceptance:**
- [ ] `GET /clauses` (+filter document), `GET /graph` (nodes/edges REFERENCES/AMENDS/SUPERSEDES + status), `GET /timeline/{clause_key}` — đúng shape api-contract.
**Verification:** C bật `USE_MOCK=false` render được cả 3 tab từ dữ liệu thật.
**Dependencies:** B2 (+ A data để có nội dung)
**Files:** `clause_layer/clause_layer/main.py`, `queries.py`
**Scope:** M

### B6b: POST /ingest — orchestrate SAG ingest + clause pipeline  (mới, cho Upload UI)
**Description:** Endpoint nhận tệp → chạy SAG ingest **và** Clause Extractor + versioning; trả cấu trúc tách được + operations + issues (shape `api-contract.md §3b`).
**Acceptance:**
- [ ] Nhận multipart `file` + `document_code` + `effective_from`; chạy cả 2 pipeline; trả `clauses_extracted[]`, `operations[]`, `issues[]`.
- [ ] KHÔNG chỉ gọi SAG ingest (nếu chỉ SAG thì bảng clause không được điền).
**Verification:** upload 1 file hero → clause_versions tăng; UI Upload (live) hiện cấu trúc.
**Dependencies:** B2, A extractors (T3/T9/T11), B3/B4 versioning
**Files:** `clause_layer/clause_layer/main.py`, `ingest.py`
**Scope:** M

### B7: Reference-following trong /ask  (T10)
**Description:** Clause A dẫn chiếu B → đi theo `REFERENCES` → resolve version hiệu lực của B → đưa vào evidence + citation cả hai.
**Acceptance:**
- [ ] Evidence chứa cả clause nguồn và clause đích ở đúng version hiệu lực (AC-02).
**Verification:** `pytest tests/test_cross_ref.py`; benchmark `reference_following` tăng.
**Dependencies:** B5, A(T9) ghi quan hệ `REFERENCES`
**Files:** `clause_layer/clause_layer/answer.py`, `tests/test_cross_ref.py`
**Scope:** M

### B8: Partial supersession ở cấp điểm  (T12)
**Description:** Thay điểm b → chỉ tạo version mới cho `...-K2-B`; điểm a/c giữ nguyên; bản b cũ không vào câu trả lời.
**Acceptance:**
- [ ] Evidence gồm a/c (mới nhất) + b (mới), loại b cũ (AC-04). Không đánh dấu cả Khoản/văn bản.
**Verification:** `pytest tests/test_partial.py`.
**Dependencies:** B3, A(T11) op `PARTIALLY_REPLACED`
**Files:** `clause_layer/clause_layer/versioning.py`, `tests/test_partial.py`
**Scope:** M

### B9: Conflict Detector  (T14)
**Description:** SAG tìm clause cùng chủ đề → Claude so sánh → `{conflict, clause_a, clause_b, reason}`; đẩy vào `warnings[]` của `/ask`.
**Acceptance:**
- [ ] Phát hiện đúng cặp mâu thuẫn, không báo nhầm cặp không mâu thuẫn; chỉ cảnh báo (không phán quyết).
**Verification:** `pytest tests/test_conflict.py`; benchmark `conflict_f1` tăng.
**Dependencies:** B5
**Files:** `clause_layer/clause_layer/conflict.py`, `tests/test_conflict.py`
**Scope:** M

### ✅ Checkpoint P2 (cuối Ngày 2)
- [ ] AC-02/04/05 test xanh; C chạy benchmark LIVE (C6) thấy extended > standard.

---

## Phase 3 — Hoàn thiện (Ngày 3)

### B10: Xử lý bất thường resolver §11.3  (T17)
**Description:** no-effective-version → thông báo; VERSION_CONFLICT → cảnh báo; PENDING (ban hành chưa hiệu lực) → không chọn trước `effective_from`.
**Acceptance:**
- [ ] 3 case trả `warnings[]` đúng loại; `/ask` không crash.
**Verification:** `pytest tests/test_resolver_edgecases.py`.
**Dependencies:** B4
**Files:** `clause_layer/clause_layer/resolver.py`, `answer.py`
**Scope:** S

### B11: Rerank + siết citation format  (góp cho AC-01/T19)
**Description:** Rerank bằng chứng còn lại, chuẩn hoá citation (tên văn bản + vị trí điều khoản đầy đủ).
**Acceptance:**
- [ ] Top 5–10 evidence gửi LLM; citation nhất quán, không chỉ tên file.
**Verification:** review 5 câu; benchmark citation_accuracy ổn định.
**Dependencies:** B5
**Files:** `clause_layer/clause_layer/answer.py`
**Scope:** S

### ✅ Checkpoint P3 (DoD Track B)
- [ ] AC-01/02/03/04/05 đạt; `/ask` + 3 read endpoint ổn định; toàn bộ test clause_layer xanh.

---

## Rủi ro Track B
| Risk | Impact | Mitigation |
|---|---|---|
| B là đường găng, chậm là cả nhóm chậm | High | Ưu tiên tuyệt đối B2→B4→B5 trong ngày 1; không nhận việc phụ |
| SAG map chunk→clause_key khó | High | Ghi `source_chunk_id` lúc ingest; nếu bí, join theo nội dung/offset |
| Chờ A cho reference/amendment ops | Med | Golden fixtures theo `extraction-contract.md`; B code trước, cắm data A sau |
| Resolver sai logic thời gian | High | Test ≥5 mốc gồm quá khứ/PENDING/biên; SQL thuần, không giao LLM |
| LLM structured output lỗi định dạng | Med | Dùng tool-use (schema ép), validate trước khi ghi DB |

## Việc làm SỚM để mở khóa cả nhóm (ưu tiên tuyệt đối)
1. **B2 schema** (mở khóa A ghi + C đọc).
2. **B4 resolver** (lõi ăn điểm + C benchmark cần).
3. **B5 /ask** (mở khóa C chạy live).
→ Xong 3 cái này trong ngày 1, A và C hết bị chặn.

## Open Questions
- Dùng ORM (SQLAlchemy) hay SQL thuần + psycopg? (khuyến nghị: psycopg + SQL thuần cho resolver để kiểm soát chính xác truy vấn thời gian.)
- `zleap-sag DataEngine` gọi in-process hay qua REST của SAG api :8000? (ảnh hưởng B5/B6.)
