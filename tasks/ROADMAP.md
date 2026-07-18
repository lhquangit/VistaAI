# ROADMAP — VistaAI Compliance Gap Detection (một đường thẳng)

> Đây là **con đường duy nhất, theo thứ tự**. Làm từ trên xuống, không nhảy cóc.
> Mỗi mốc có "Done when" rõ ràng. Nguồn chi tiết: `specs/SPEC.md §0`, `tasks/todo.md`.

## Đã xong (nền + mock) ✅

- G1 Gap Classifier (code so lệch) + 10 test · A-NEW2 Provision-frame Extractor + FPT LLM client + 4 test.
- Gap Graph UI chạy trên mock (analyze + recheck) · toàn bộ SPEC/contract/todo trục v2.
- Verify: SAG hỗ trợ embedding `Vietnamese_Embedding` qua env; chunking `heading_strict` khả thi.

**→ Tất cả phần trên là bộ khung. Từ M0 trở đi là ghép thành hệ CHẠY THẬT trên dữ liệu SHB.**

---

## M0 — Môi trường FPT  ✅ DONE

- `FPT_API_KEY` + `FPT_MODEL=DeepSeek-V4-Flash` trong `clause_layer/.env`; `llm.py` tự nạp `.env`.
- Test thật: `chat` OK; `extract_frame` bóc đúng frame tiếng Việt (`TIMEFRAME, 1 tháng, min`).
- Pipeline lõi chạy thật: 2 điều khoản → LLM frame → G1 → `CONTRADICTION [MEDIUM] 1 tháng vs 2 tuần`.
- **Done.** ✅ LLM + core gap loop đã chạy thật trên tiếng Việt.

## M1 — SAG chạy + tiếng Việt  ✅ DONE  · Track B
- SAG chạy Docker ở **chế độ mặc định SQLite + LanceDB** (đường Postgres của SAG thiếu bước init schema engine → `source_config does not exist`; dùng default cho nhanh, tránh sa lầy). clause_layer giữ **Postgres riêng** cho bảng clause/gap; tích hợp qua **API SAG**.
- Env SAG: LLM = FPT `DeepSeek-V4-Flash`, **embedding = FPT `Vietnamese_Embedding`** (dim 1024, verify HTTP 200), parser = MarkItDown, language = en, `SAG_ALLOW_REGISTRATION=true`.
- Ingest thật `raw_data/shb/Quy-định…tại-SHB.pdf` → status ready; search tiếng Việt trả đúng nội dung SHB (kỳ hạn/lãi suất/rút trước hạn).
- **Done.** ✅ FPT Vietnamese embedding + SAG retrieval chạy trên dữ liệu SHB thật.

## M2 — Tài liệu nội bộ → clause  ✅ DONE (lõi, real data)  · Track A
- **Clause Extractor** (`extract/clause.py`) tách Điều–Khoản–Điểm từ markdown SAG-parse → `clause_key` + parent + level. Chạy PDF SHB thật: **58 clause (9 Điều/24 Khoản/25 Điểm)**. 5 test.
- **Clause-level retrieval** (`store.py`) embed từng clause qua FPT `Vietnamese_Embedding` (dim 1024) → cosine top-K. Demo thật: truy vấn tiếng Việt trả đúng `clause_key`. 3 test.
- `llm.embed()` thêm vào client FPT. **22 test tổng xanh.**
- **Nhận thức kiến trúc:** retrieval gap-detection giờ **tự chứa trong clause_layer** (clause-level embedding) → candidate `clause_key` sạch, không cần map chunk SAG. SAG còn vai: parse PDF + baseline chunk cho benchmark.
- **Còn lại (gộp vào M4):** index cả 3 PDF nội bộ (mới parse 1) — làm khi wire `/analyze`.
- **Done (lõi).** ✅ Extractor + retrieval cấp clause chạy trên dữ liệu SHB thật.

## M3 — Thông tư mới để test  ⏱️ ~2h  · Track A  (A-NEW1)

- Soạn 1 thông tư mới **cố tình lệch** với `raw_data`: ≥1 CONTRADICTION (giá trị), ≥1 MISSING, ≥1 STALE_REF.
- **Done when:** có file thông tư test + biết trước các điểm lệch mong đợi (mầm cho gold M7).

## M4 — /analyze end-to-end THẬT  ⭐  · Track B  (G2)
- ✅ **Pipeline lõi chạy thật** (`analyze.py`): index 58 clause SHB (embed FPT) + thông tư mẫu → mỗi khoản: `store.best` ứng viên → `extract_frame` 2 phía → `classify`. Ra 3 điểm lệch: MISSING (2FA không có trong SHB, đúng) + 2 CONTRADICTION→needs_review (SHB định tính, precision-first đúng).
- ✅ `parse.py` (markitdown/md), `analyze.py`, ngưỡng `TOPIC_MATCH_MIN=0.40` (hiệu chỉnh theo cosine thực). 22 test xanh.
- ⚠️ **NHNN PDF (`raw_data/nhanuoc/`) scan/OCR hỏng** → không extract được; dùng thông tư mẫu sạch (`data/new_regulations/tt-mau-2026.md`). Muốn thông tư thật cần OCR (MinerU+key).
- ⚠️ SHB clause hay định tính → ít CONTRADICTION cứng; M7 cần chọn/soạn điều khoản có SỐ để demo mâu thuẫn cứng.
- ✅ **`POST /analyze` (FastAPI `main.py`, :8100)** — startup index **258 clause** từ 3 PDF SHB; nhận thông tư (upload/mẫu) → gaps JSON đúng `api-contract §3c` (citations 2 phía). CORS mở cho UI.
- **Done.** ✅ Gap detection phục vụ qua HTTP trên dữ liệu SHB thật.

## M5 — UI chạy dữ liệu thật  ✅ DONE (wire-verified)  · Track C
- `VITE_USE_MOCK=false` → UI proxy `/api/analyze` → clause_layer :8100. Verify: POST qua `:5173/api/analyze` trả gaps thật (3 gap từ 258 clause SHB).
- Chạy demo: `cd ui && VITE_USE_MOCK=false npm run dev` → tab "Điểm lệch" → ① Phân tích.
- **Done (wire).** ✅ Còn lại: xem trực quan trên trình duyệt (mắt người).

> **⛳ ĐÂY LÀ MVP DEMO ĐƯỢC.** Nếu cạn thời gian, dừng ở M5 vẫn có sản phẩm trình diễn.

## M6 — Đề xuất sửa + vòng khép kín  ⏱️ ~0.5 ngày  · Track B  (G6 + G7)

- G6: sinh `remediation_text` cho mỗi gap (LLM viết lại clause).
- G7: `POST /recheck` — re-ingest bản sửa → tạo ClauseVersion mới → so `gap_id` → OPEN/RESOLVED/NEW.
- **Done when:** upload bản sửa → UI đổi trạng thái điểm lệch (đã sửa/chưa).

## M7 — Benchmark (tiêu chí #1)  ⏱️ ~0.5 ngày  · Track A+C  (G4 + T15/T19)

- Gold điểm lệch cho (thông tư test ↔ raw_data) → `benchmark/gaps.yaml`.
- Đo **Precision/Recall/F1** phát hiện lệch: Gap Detector vs baseline RAG thuần.
- **Done when:** `reports/benchmark.md` cho thấy Gap Detector thắng.

## M8 — Đóng gói  ⏱️ ~0.5 ngày  · Track C

- README reproducible + push repo VistaAI.
- Slide (bài toán → kiến trúc tái dùng SAG → demo → benchmark).
- **Done when:** người ngoài chạy được theo README; slide xong.

---

## Ưu tiên nếu thiếu thời gian

1. **Bất khả xâm phạm:** M0 → M1 → M2 → M4 → M5 (analyze thật + UI) + M7 (benchmark).
2. **Nên có:** M6 (vòng khép kín — điểm "wow" của demo).
3. **Cắt trước tiên:** đánh bóng UI, timeline, tính năng phụ.

## Phân công song song (khi M1–M2 xong)

- **Track A:** M2 (clause từ PDF) → M3 (thông tư test) → M7 gold.
- **Track B:** M1 (SAG) → M4 (/analyze) → M6 (remediation+recheck).
- **Track C:** M5 (UI live) → M7 benchmark harness → M8 slide.

## Con trỏ hiện tại: **M6** (remediation `remediation_text` + `/recheck` vòng khép kín).
> ⛳ **MVP demo được (M0–M5) đã chạy end-to-end trên dữ liệu SHB thật.**
> Servers: SAG :8000/:3000 · clause_layer API :8100 (uvicorn nền) · UI `VITE_USE_MOCK=false npm run dev` :5173.
> Còn: M6 (G6 remediation + G7 recheck) · M7 (benchmark + soạn điều khoản có SỐ cho mâu thuẫn cứng) · M8 (README+slide).

