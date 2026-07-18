# TODO: VistaAI — Compliance Gap Detection (VAIC 2026)

Nguồn: `specs/SPEC.md` (§0 trục v2) + `tasks/plan.md`. Task xếp theo **phụ thuộc**.
Ký hiệu: **[P0]** bắt buộc · **[P1]** hoàn thiện · **[P2]** đánh bóng · Track **A**/**B**/**C**.
Nhãn mỗi task: `[ưu-tiên][track]`, vd `T6 [P0][B]` = P0, track B.

## ⭐ TRỤC v2 — Gap Detection khép kín (đọc trước tiên)

Lõi mới = quy trình **khép kín 3 bước**: **phát hiện điểm lệch** (thông tư mới ↔ `raw_data`) → **đề xuất sửa** (văn bản điều khoản sửa sẵn) → **kiểm tra lại** (upload bản sửa → trạng thái từng điểm lệch). **Graph là màn chính. Bỏ chatbot.** Phần lớn task cũ **tái dùng**; dưới đây là phần **đổi + mới**:

**Task ĐỔI (giữ ID, đổi nội dung/điểm nhấn):**
- **T13 → dùng `raw_data`**: bỏ hero tự chế; **ingest 3 PDF SHB thật** + soạn 1–2 **thông tư mới** cố tình lệch để test.
- **T14 [B] Conflict Detector → Gap Classifier**: so clause thông-tư ↔ clause nội-bộ, phân loại CONTRADICTION/MISSING/STALE_REF + severity + `gap_id`.
- **T15/T19 [C] Benchmark → Gap metrics**: **Precision/Recall/F1 phát hiện điểm lệch** vs baseline RAG.
- **T16 [C] Graph → MÀN CHÍNH**: cạnh **GAP** clause nội-bộ ↔ clause thông-tư, màu theo loại/severity/**trạng thái** (OPEN/RESOLVED/NEW).
- **T8b/C5b Chatbot → BỎ** khỏi phạm vi (giữ code cũ, không phát triển, không tính demo/benchmark).

**Task MỚI (G-series):**
- **G1 [P0][B] Gap Classifier core** — LLM structured so 1 clause thông-tư với clause nội-bộ (đã resolve hiệu lực) → `{gap_id, gap_type, severity, new_value, internal_value, reason, citations}` (SPEC §0.4). Fixtures. Files: `clause_layer/clause_layer/gap.py`, `tests/test_gap.py`.
- **G2 [P0][B] POST /analyze** — nhận thông tư mới → tách clause → mỗi clause: retrieval nội bộ + resolver + G1 → danh sách gap xếp severity + `analysis_id`. Files: `main.py`, `analyze.py`.
- **G6 [P0][B] Remediation Generator** — LLM viết lại **văn bản điều khoản nội bộ** cho khớp thông tư → `remediation_text` mỗi gap (AC-G5). Files: `clause_layer/clause_layer/remediation.py`, `tests/test_remediation.py`.
- **G7 [P0][B] POST /recheck + gap status tracking** — upload bản nội bộ đã sửa + `analysis_id` → chạy lại, đối chiếu theo `gap_id`, cập nhật OPEN/RESOLVED/NEW (AC-G6). Files: `main.py`, `recheck.py`, lưu trạng thái gap.
- **G3 [P0][C] Gap Graph UI** (MÀN CHÍNH) — nạp thông tư mới → điểm lệch hiện **trên graph** (cạnh GAP, màu theo loại/severity/trạng thái); click cạnh → panel: nội bộ vs thông-tư side-by-side + `remediation_text` (copy được) + trích dẫn. Nút upload bản sửa → gọi /recheck → graph đổi màu trạng thái. Files: `ui/src/GapGraph.tsx`, `ui/src/GapPanel.tsx`, mock `ui/src/mocks/{analyze,recheck}.json`.
- **G4 [P0][A/C] Gold điểm lệch** — với 1 thông-tư test + `raw_data`, chuyên gia gắn nhãn tập điểm lệch đúng → `benchmark/gaps.yaml` cho P/R/F1.
- **G5 [P0][A] Ingest raw_data + clause-aligned chunking** — parse 3 PDF SHB thật; **Clause Extractor xuất Markdown heading-per-clause** + đặt SAG `document_chunk_mode=heading_strict` (đã verify khả thi, SPEC §0.9) → chunk trùng ranh giới clause, `source_chunk_id ↔ clause_key` 1-1 (gộp sub-chunk nếu Khoản vượt `max_tokens`). Files: `SAG/.env` (chunk_mode), `clause_layer/clause_layer/extract/{clause,chunking}.py`, `ingest_hooks.py`.

**Bản đồ tái dùng vs đổi:** xem `SPEC.md §0.5`. Effective Version Resolver (T6), Clause Extractor (T3), cross-reference (T9), schema (T2), read endpoints (T7b) — **giữ nguyên**, phục vụ Gap Detection. `/ask` chatbot (T7) — **đóng băng**.

---


## Phân công theo track (index)


| Track                     | Người phụ trách | Task                                       |
| ------------------------- | --------------- | ------------------------------------------ |
| **A — Data & Extraction** | (tên)           | T3, T4, T4b, T4c, T9, T11, T13, T13b, T18b |
| **B — Versioning Core**   | (tên)           | T0, T1, T2, T5, T6, T7, T7b, T7c, T10, T12, T14, T17 |
| **C — Demo & Benchmark**  | (tên)           | T8, T15, T16, T18, T19, T20, T21, T22      |


> Xem chi tiết Acceptance/Verify/Files ở từng task bên dưới. Task in-đậm ⭐ = lõi ăn điểm (T6, T12).

## Ngày 1 — Nền tảng end-to-end

- **T0 [P0][B] Khởi tạo repo VistaAI**
  - Acceptance: `git init`, remote `origin` = [https://github.com/rablyubvi/VistaAI.git](https://github.com/rablyubvi/VistaAI.git); `.gitignore` chứa `.env`, `.venv`, `node_modules`, `SAG/`(hoặc submodule); `.env.example` có `FPT_API_KEY=` + `FPT_MODEL=`; push commit đầu (TOPIC.md + specs + tasks).
  - Verify: `git remote -v` đúng; `git push` thành công; `.env` KHÔNG bị track.
  - Files: `.gitignore`, `.env.example`, `README.md` (skeleton)
- **T1 [P0][B] Dựng lại SAG trên Postgres/pgvector**
  - Acceptance: `docker compose up` chạy web :3000 + api :8000; ingest 1 file tiếng Việt thành công, retrieval `multi` trả chunk.
  - Verify: gọi API search trả ≥1 chunk có `source_chunk_id`; xem chunk trên web.
  - Files: `SAG/.env`, `SAG/docker-compose.yml`
- **T2 [P0][B] Migrations 3 bảng + kết nối DB**
  - Acceptance: `clauses`, `clause_versions`, `clause_relations` tạo đúng DDL §9 (constraints, CHECK effective_to>from, enum status/change_type/relation_type).
  - Verify: `psql` liệt kê 3 bảng; chèn/đọc thử 1 clause + 2 version qua `models.py`.
  - Files: `clause_layer/migrations/001_init.sql`, `clause_layer/clause_layer/db.py`, `models.py`
- **T3 [P0][A] Clause Extractor (Điều–Khoản–Điểm → clause_key)**
  - Acceptance: input 1 văn bản chuẩn → ra danh sách clause với `clause_key` đúng (`TT10-2024-D8-K2-B`), giữ parent–child; regex làm khung, LLM structured cho bố cục khó.
  - Verify: golden fixture `data/hero/doc1` → JSON kỳ vọng khớp; unit test.
  - Files: `clause_layer/clause_layer/extract/clause.py`, `tests/test_clause_extract.py`
- **T4 [P0][A] Soạn 2 văn bản hero đầu (gốc + sửa đổi 1 khoản)**
  - Acceptance: doc gốc + doc sửa đổi có `effective_from` tường minh, cùng target `clause_key`.
  - Verify: ingest → có 2 version cho 1 clause.
  - Files: `data/hero/doc1_original.md`, `data/hero/doc2_amend.md`
- **T4b [P0][A] SAG ingest tiếng Việt** (map: A3)
  - Acceptance: cấu hình SAG parse/embedding tiếng Việt (SAG mặc định `en`); ingest hero không lỗi; chunk trả về có `source_chunk_id` để nối clause↔chunk.
  - Verify: search SAG 1 câu tiếng Việt trả chunk đúng; Clause Extractor map được chunk→clause.
  - Files: `SAG/.env`, `clause_layer/clause_layer/extract/ingest_hooks.py` · ⚠️ rủi ro cao
- **T4c [P0][A] Effective-date Extractor (regex + LLM)** (map: A7)
  - Acceptance: trích `effective_from` từ "có hiệu lực từ…/kể từ…" → ISO; thiếu → `null` (B đặt PENDING).
  - Verify: `pytest tests/test_effective_date.py` các mẫu ngày.
  - Files: `clause_layer/clause_layer/extract/dates.py`, `tests/test_effective_date.py`
- **T5 [P0][B] Versioning transaction (AMEND)**
  - Acceptance: áp amendment → đóng version cũ (`effective_to`, `SUPERSEDED`) + tạo version mới `ACTIVE`, ghi quan hệ `AMENDS`/`SUPERSEDES`, tất cả trong 1 transaction; rollback nếu lỗi.
  - Verify: test khớp bảng kết quả §10.2 (5 ngày→SUPERSEDED, 3 ngày→ACTIVE).
  - Files: `clause_layer/clause_layer/versioning.py`, `tests/test_versioning.py`
- **T6 [P0][B] Effective Version Resolver + unit test (AC-03)** ⭐ lõi ăn điểm
  - Acceptance: SQL §11.1 chọn đúng version theo `as_of_date`; SUPERSEDED quá khứ vẫn hợp lệ; loại PENDING/INVALID; ≥2 version cùng hiệu lực → raise `VERSION_CONFLICT` (không tự chọn số lớn).
  - Verify: `pytest tests/test_resolver.py` phủ ≥5 mốc thời gian, xanh 100%.
  - Files: `clause_layer/clause_layer/resolver.py`, `tests/test_resolver.py`
- **T7 [P0][B] answer.py v0 + citation (AC-01)**
  - Acceptance: nhận bằng chứng *đã resolve* → Claude sinh câu trả lời kèm ≥1 citation (tên văn bản + Điều/Khoản/Điểm + chunk gốc).
  - Verify: hỏi "quy định hiện hành?" → trả bản mới, citation đúng vị trí.
  - Files: `clause_layer/clause_layer/answer.py`, `main.py` (`POST /ask`)
- **T7b [P0][B] Read endpoints: `/clauses`, `/graph`, `/timeline`** — MỞ KHÓA C bỏ mock
  - Acceptance: 3 endpoint query thẳng 3 bảng, trả đúng shape `docs/api-contract.md` (graph có nodes/edges REFERENCES/AMENDS/SUPERSEDES + status; timeline theo `clause_key`).
  - Verify: C bật `VITE_USE_MOCK=false` render được cả 3 tab từ dữ liệu thật.
  - Files: `clause_layer/clause_layer/main.py`, `queries.py`
- **T7c [P1][B] `POST /ingest`: SAG ingest + clause pipeline** — cho tab Upload
  - Acceptance: nhận tệp + document_code + effective_from → chạy SAG ingest VÀ Clause Extractor+versioning; trả `clauses_extracted[]`, `operations[]`, `issues[]` (shape §3b). KHÔNG chỉ SAG.
  - Verify: upload 1 file hero → clause_versions tăng; UI Upload (live) hiện cấu trúc.
  - Files: `clause_layer/clause_layer/main.py`, `ingest.py`
- **T8 [P0][C] Scaffold UI + skeleton benchmark**
  - Acceptance: `ui/` chạy (Vite+cytoscape) hiển thị list clause/version từ API; `benchmark/questions.yaml` có schema 4 nhóm + gold field.
  - Verify: `npm run dev` mở trang; `questions.yaml` parse được.
  - Files: `ui/`*, `benchmark/questions.yaml`, `benchmark/run.py` (skeleton)

## Ngày 2 — Điểm khác biệt + benchmark

- **T9 [P0][A] Reference Extractor → clause_relations(REFERENCES)**
  - Acceptance: câu "theo Điều 8 Quy định B" → JSON `{source, REFERENCES, target_document, target_article}`; ghi quan hệ.
  - Verify: golden fixture; hàng `REFERENCES` xuất hiện trong DB.
  - Files: `clause_layer/clause_layer/extract/reference.py`, `tests/test_reference.py`
- **T10 [P0][B] Reference-following khi trả lời (AC-02)**
  - Acceptance: clause A dẫn chiếu B → resolve phiên bản hiệu lực của B → đưa B vào bằng chứng + citation cả hai.
  - Verify: integration test cross-reference case.
  - Files: `clause_layer/clause_layer/answer.py`, `tests/test_cross_ref.py`
- **T11 [P0][A] Amendment/Supersession + Partial-replace extractor**
  - Acceptance: nhận AMEND / REPLACE_TEXT / PARTIALLY_REPLACED; REPLACE_TEXT khớp `old_text` (0 hoặc >1 lần → đánh dấu cần kiểm tra, không tự áp).
  - Verify: golden fixtures cho từng operation.
  - Files: `clause_layer/clause_layer/extract/amendment.py`, `tests/test_amendment.py`
- **T12 [P0][B] Partial supersession ở cấp điểm (AC-04)** ⭐
  - Acceptance: thay điểm b → chỉ tạo version mới cho `...-K2-B`; điểm a/c giữ nguyên; nội dung b cũ KHÔNG vào câu trả lời hiện tại.
  - Verify: `tests/test_partial.py` assert bằng chứng gồm a/c mới-nhất + b mới, loại b cũ.
  - Files: `clause_layer/clause_layer/versioning.py`, `tests/test_partial.py`
- **T13 [P0][A] Soạn nốt hero: cross-ref + conflict + partial**
  - Acceptance: đủ 4-6 văn bản cho cả 4 nhóm benchmark; 1 cặp cố tình mâu thuẫn (5 ngày vs 3 ngày).
  - Verify: ingest toàn bộ không lỗi; graph hiện đủ quan hệ.
  - Files: `data/hero/*.md`
- **T13b [P0][A] Golden fixtures đủ 4 nhóm** (map: A8) — ranh giới A↔B
  - Acceptance: mỗi nhóm ≥1 cặp `*.input.txt`/`*.expected.json` (clause/reference/amendment/partial) theo `extraction-contract.md`; B versioning test đọc được `expected.json`.
  - Verify: `pytest` cả A (extractor) và B (versioning) xanh trên fixtures.
  - Files: `clause_layer/tests/fixtures/extract/*`
- **T14 [P1][B] Conflict Detector (AC-05)**
  - Acceptance: SAG tìm clause cùng chủ đề → Claude so sánh → `{conflict, clause_a, clause_b, reason}`; chatbot hiện cảnh báo + 2 nguồn. Chỉ cảnh báo, không phán quyết.
  - Verify: `tests/test_conflict.py` phát hiện đúng cặp mâu thuẫn, không báo nhầm cặp không mâu thuẫn.
  - Files: `clause_layer/clause_layer/conflict.py`, `tests/test_conflict.py`
- **T15 [P0][C] Benchmark metrics + chạy lần 1 (AC-07)**
  - Acceptance: chạy 2 cấu hình (standard RAG = SAG `vector` thô; SAG-extended = multi+resolver+ref+conflict) trên cùng data/câu hỏi; tính Recall@K, citation acc, effective-version acc, superseded-exclusion acc, conflict P/R/F1.
  - Verify: `reports/benchmark.md` v1 in bảng so sánh; SAG-extended thắng effective-version.
  - Files: `benchmark/run.py`, `benchmark/metrics.py`, `reports/`
- **T16 [P1][C] Graph: node Clause/Version + cạnh quan hệ**
  - Acceptance: cytoscape hiện Document/Clause/Version + cạnh REFERENCES/AMENDS/SUPERSEDES, màu theo status (ACTIVE/SUPERSEDED), click mở nội dung+nguồn.
  - Verify: mở graph trên hero clause thấy đúng chuỗi sửa đổi.
  - Files: `ui/src/Graph.tsx`, `main.py` (`GET /graph`)

## Ngày 3 — Hoàn thiện & đánh bóng

- **T17 [P1][B] Xử lý bất thường resolver (§11.3)**
  - Acceptance: no-effective-version → thông báo rõ; VERSION_CONFLICT → cảnh báo; PENDING (ban hành chưa hiệu lực) → không chọn trước `effective_from`.
  - Verify: `tests/test_resolver_edgecases.py` xanh.
  - Files: `clause_layer/clause_layer/resolver.py`, `answer.py`
- **T18 [P1][C] Clause Version Timeline (AC-06)**
  - Acceptance: hiện thứ tự version, `effective_from/to`, status, văn bản gây thay đổi; click mở nội dung từng version.
  - Verify: timeline của clause hero khớp bảng §10.2.
  - Files: `ui/src/Timeline.tsx`, `main.py` (`GET /timeline/{clause_key}`)
- **T18b [P1][A] Rà chất lượng extraction + sửa case sai** (map: A10)
  - Acceptance: chạy extractor trên toàn hero, không còn clause tách sai cấu trúc; op nhận diện đúng; tinh chỉnh prompt/regex.
  - Verify: review tay + golden fixtures xanh.
  - Files: `clause_layer/clause_layer/extract/*`
- **T19 [P0][C] Benchmark final + phân tích**
  - Acceptance: ~24-40 câu, gold answers freeze (cùng A); báo cáo có biểu đồ + đoạn "vì sao SAG-extended thắng".
  - Verify: `reports/benchmark.md` final; SAG-extended thắng ≥5/6 chỉ số.
  - Files: `benchmark/questions.yaml`, `reports/benchmark.md`
- **T20 [P0][C] README reproducible + push repo**
  - Acceptance: README dựng lại từ đầu được (setup SAG + clause_layer + ui + benchmark); repo VistaAI có đủ code, `.env` không bị track.
  - Verify: người ngoài nhóm chạy theo README ra được kết quả; `git push` sạch.
  - Files: `README.md`, `docs/demo.md`
- **T21 [P2][C] Đánh bóng graph/timeline (màu, filter, UX chatbot)**
  - Acceptance: filter theo loại quan hệ, màu trạng thái, citation dễ đọc.
  - Verify: review demo.
  - Files: `ui/src/`*
- **T22 [P0][C] Slide thuyết trình (LÀM CUỐI CÙNG)**
  - Acceptance: slide gồm bài toán → điểm khác biệt (versioning/reference/conflict) → kiến trúc SAG+Clause → **kết quả benchmark** (biểu đồ thắng standard RAG) → demo screenshot (graph/timeline). Video demo: nice-to-have.
  - Verify: trình thử 5 phút, khớp báo cáo benchmark.
  - Files: `docs/slides.`*

## Cổng kiểm tra (không vượt nếu chưa đạt)

- **Sau D1:** T6 (resolver) test xanh + 1 câu end-to-end đúng version.
- **Sau D2:** T10/T12/T14 xanh + benchmark v1 cho thấy chênh lệch.
- **Sau D3 (DoD):** 7/7 AC đạt · benchmark final SAG-extended thắng · demo + README reproducible.

