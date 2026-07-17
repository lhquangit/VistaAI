# Plan: 3 ngày dựng Advanced RAG Banking (VAIC 2026)

Nguồn: `specs/SPEC.md`. Ưu tiên #1 = **benchmark thắng standard RAG**; #2 (ngang) = **demo + graph**.
Chiến lược = **Hero dataset kép**: cùng bộ data nuôi cả benchmark lẫn graph.

## Nguyên tắc phân bổ

- **Đường găng (critical path):** Hero dataset → Clause schema → Extractor → Resolver → Benchmark. Mọi thứ khác bám quanh.
- Rủi ro lớn nhất KHÔNG phải SAG (đã chạy được) mà là **chất lượng extraction tiếng Việt** và **soạn dữ liệu có versioning nhất quán**. Dồn người giỏi vào đây sớm.
- Kết thúc mỗi ngày phải có 1 lát cắt *chạy end-to-end được*, không để tích hợp dồn ngày cuối.

## Ba track song song (giả định nhóm 3 người — điều chỉnh nếu khác)

- **Track A — Data & Extraction:** hero dataset, Clause/Reference/Amendment extractor, SAG ingest tiếng Việt.
- **Track B — Versioning core:** schema, versioning transaction, Effective Version Resolver, Conflict Detector, answer.
- **Track C — Demo & Benchmark:** graph+timeline UI, benchmark harness, báo cáo, quay demo.

---

## NGÀY 1 — Nền tảng chạy được end-to-end (thô)

**Mục tiêu cuối ngày:** hỏi 1 câu → SAG retrieval → resolver lọc → Claude trả lời kèm citation, trên 1 clause có 2 version.


| Giờ       | A (Data)                                                                                                            | B (Core)                                                                                             | C (Demo/Bench)                                               |
| --------- | ------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| Sáng      | Dựng lại SAG (docker, Postgres/pgvector), verify ingest 1 file tiếng Việt                                           | Viết migrations 3 bảng §9; `db.py`, `models.py`                                                      | Scaffold `ui/` (Vite+cytoscape) + skeleton benchmark harness |
| Chiều     | Soạn **2 văn bản hero đầu** (gốc + sửa đổi 1 khoản); viết Clause Extractor (regex Điều-Khoản-Điểm + LLM structured) | `versioning.py` (AMEND: đóng version cũ, mở mới trong 1 transaction) + `**resolver.py` + unit test** | Kết nối UI đọc bảng clause (list clause + version thô)       |
| Cuối ngày | ingest 2 văn bản → clause_versions có dữ liệu                                                                       | `answer.py` v0: bằng chứng đã resolve → Claude → citation                                            | Chốt schema `questions.yaml` (4 nhóm)                        |


**Checkpoint D1:** AC-03 (resolver) có unit test xanh; 1 câu hỏi end-to-end trả đúng phiên bản mới.

---

## NGÀY 2 — Điểm khác biệt: reference, partial supersession, conflict, benchmark

**Mục tiêu cuối ngày:** đủ 4 nhóm nghiệp vụ chạy được + benchmark cho ra bảng số đầu tiên.


| Giờ       | A (Data)                                                                                         | B (Core)                                                                                          | C (Demo/Bench)                                                                          |
| --------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Sáng      | Soạn **văn bản hero còn lại**: 1 partial-replace (điểm b), 1 cặp cross-reference, 1 cặp conflict | Reference Extractor → ghi `clause_relations (REFERENCES)`; đi theo REFERENCES khi trả lời (AC-02) | Viết **benchmark metrics**: Recall@K, citation, effective-version, superseded-exclusion |
| Chiều     | Amendment/Supersession Extractor (AMEND/REPLACE_TEXT/PARTIALLY_REPLACED) + golden fixtures       | Partial supersession (AC-04) + test; `conflict.py` (LLM compare → cảnh báo)                       | Chạy benchmark 2 cấu hình lần 1 → bảng số nháp                                          |
| Cuối ngày | Toàn bộ 4-6 văn bản đã ingest sạch                                                               | Conflict test (AC-05) xanh                                                                        | **Graph**: node Clause/Version + cạnh REFERENCES/AMENDS/SUPERSEDES, màu theo status     |


**Checkpoint D2:** AC-02/04/05 có test xanh; `reports/benchmark.md` v1 cho thấy SAG-extended > standard RAG ở effective-version.

---

## NGÀY 3 — Hoàn thiện, timeline, đánh bóng demo, báo cáo

**Mục tiêu cuối ngày:** demo mượt + báo cáo benchmark thuyết phục + repo sạch.


| Giờ       | A (Data)                                                                        | B (Core)                                                                            | C (Demo/Bench)                                                |
| --------- | ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| Sáng      | Rà chất lượng extraction, sửa case sai; bổ sung câu hỏi benchmark cho đủ ~24-40 | Xử lý bất thường resolver (§11.3: no-version, VERSION_CONFLICT, PENDING) + cảnh báo | **Clause Version Timeline** UI (AC-06)                        |
| Chiều     | Freeze dataset + gold answers                                                   | Rerank + siết citation format (AC-01)                                               | Chạy benchmark **final** → biểu đồ + phân tích "vì sao thắng" |
| Cuối ngày | —                                                                               | Buffer sửa lỗi tích hợp                                                             | **README + push repo VistaAI**, rồi **slide (việc cuối)**; video optional |


**Checkpoint D3 (Definition of Done):** cả 7 AC đạt; `reports/benchmark.md` final; demo graph+timeline+chatbot chạy; repo README reproducible.

---

## Rủi ro & giảm thiểu


| Rủi ro                              | Mức | Giảm thiểu                                                                                                |
| ----------------------------------- | --- | --------------------------------------------------------------------------------------------------------- |
| Extraction tiếng Việt sai cấu trúc  | Cao | Regex làm khung + LLM structured output; golden fixtures; dữ liệu hero soạn *sạch, chuẩn* để giảm biến số |
| SAG không map được chunk→clause_key | Cao | Ghi `source_chunk_id` khi ingest; nếu bí, ingest song song và join theo nội dung/offset                   |
| Sa lầy sửa frontend SAG             | TB  | KHÔNG sửa; graph là trang React độc lập đọc Postgres                                                      |
| Benchmark chênh lệch không rõ       | TB  | Thiết kế câu hỏi *cố tình* dính bẫy version (standard RAG chắc chắn trả bản cũ)                           |
| Hết giờ ngày 3                      | Cao | Conflict/timeline là P1 — nếu kẹt, giữ mức tối thiểu; benchmark + resolver là bất khả xâm phạm            |


## Thứ tự bất khả xâm phạm (nếu phải cắt)

1. (P0) SAG chạy lại + Clause schema + Extractor + **Resolver** + Benchmark → **không bao giờ cắt**.
2. (P1) Cross-reference following + Partial supersession → giữ.
3. (P1) Conflict Detector (tối thiểu) + Timeline → cắt xuống mức tối thiểu nếu kẹt giờ.
4. (P2) Tùy biến màu graph, mở rộng dashboard → bỏ trước tiên.

