# Track C — Demo & Benchmark: Implementation Plan + TODO

> Bạn chạy **song song** với A (Data/Extraction) và B (Versioning Core).
> Track C là **consumer** đầu ra của A+B → rủi ro lớn nhất là *ngồi chờ*.
> Hai vũ khí chống chờ: **(1) chốt hợp đồng API trước, (2) build mock-first.**
> Nguồn: `specs/SPEC.md`, `tasks/plan.md`, `tasks/todo.md` (C = T8,T15,T16,T18,T19,T20,T21,T22).

## Architecture Decisions (Track C)
- **Track C định nghĩa hợp đồng API** (frontend + benchmark là bên tiêu thụ) rồi B implement cho khớp. Đây là cách "define the contract first, then parallelize".
- **Mock-first**: mọi view + harness chạy trên JSON giả khớp hợp đồng; chỉ đổi base URL sang API thật khi B/A sẵn sàng. Không block.
- UI là **trang React độc lập** (Vite + cytoscape), không đụng frontend SAG.

## Dependency graph (Track C)
```
C0 Hợp đồng API (chốt với B)   ← LÀM ĐẦU TIÊN, unblock mọi thứ
   │
   ├── C1 Scaffold UI + mock layer ──┬── C4 Graph view ──┐
   │                                 └── C5 Timeline view ┤
   │                                                      ├── (wire API thật khi B/A xong)
   ├── C2 Benchmark harness skeleton ── C3 Metrics module ┘
   │                                        │
   └────────────────────────────────────── C6 Chạy benchmark THẬT (cần A data + B /ask)
                                                 │
                                                 └── C7 Benchmark final + phân tích
                                                        └── C8 README+push → C9 Polish → C10 Slide
```
**Đường không chờ được ai:** C0→C1→C2→C3→C4→C5 đều chạy trên mock. Chỉ **C6 trở đi** mới thật sự cần A+B xong.

---

## Phase 1 — Không phụ thuộc ai (làm ngay, Ngày 1)

### C0: Chốt & freeze hợp đồng API với B
**Description:** Viết ra JSON shape của mọi endpoint Track C tiêu thụ, thống nhất với B trong 30 phút đầu, commit làm nguồn sự thật.
**Status:** ✅ Draft đã viết ở `docs/api-contract.md` — **baseline chốt Cách A** (`/ask` với `mode: "standard"|"extended"`, chung bộ sinh answer). Còn lại: B tick xác nhận + tạo mock files.
**Acceptance criteria:**
- [x] File `docs/api-contract.md` định nghĩa: `POST /ask` (có `mode`), `GET /clauses`, `GET /graph`, `GET /timeline/{clause_key}`.
- [x] Mỗi endpoint có request + response JSON ví dụ (kể cả `citations[]`, `warnings[]`, `evidence[]`).
- [x] Tạo mock files khớp shape: `ui/src/mocks/*.json` (ask/clauses/graph/timeline), `benchmark/mocks/*.json` (ask_standard/ask_extended).
- [ ] B xác nhận sẽ implement đúng shape này (đặc biệt `mode` trên `/ask`).
**Verification:** B đọc và tick "Trạng thái duyệt" trong `api-contract.md`; file được commit.
**Dependencies:** None (nhưng cần B đồng thuận).
**Files:** `docs/api-contract.md`, `ui/src/mocks/*.json`, `benchmark/mocks/*.json`
**Scope:** S

> Gợi ý shape tối thiểu:
> ```jsonc
> // POST /ask  {question, as_of_date, mode:"extended"|"standard"}
> { "answer":"...", "citations":[{"document":"TT10/2024","clause_key":"TT10-2024-D8-K2","chunk_id":"..."}],
>   "warnings":[{"type":"CONFLICT","clause_a":"...","clause_b":"...","reason":"..."}],
>   "evidence":[{"clause_key":"...","version_no":2,"content":"...","effective_from":"..."}] }
> // GET /graph -> { "nodes":[{"id","type":"Document|Clause|Version","label","status"}],
> //                "edges":[{"source","target","type":"REFERENCES|AMENDS|SUPERSEDES"}] }
> // GET /timeline/{clause_key} -> [{ "version_no","content","effective_from","effective_to","status","created_by_document" }]
> ```

### C1: Scaffold UI + mock API layer  (từ T8) ✅ DONE
**Description:** Dựng `ui/` Vite+React+cytoscape, một lớp `api.ts` đọc từ mock JSON (đổi 1 biến sang API thật sau).
**Status:** ✅ Scaffold xong, `npm install` + `npm run build` (tsc pass) + `npm run dev` (HTTP 200) đều xanh.
**Acceptance criteria:**
- [x] `npm run dev` mở trang :5173, có 3 tab (Điều khoản / Graph / Timeline).
- [x] `api.ts` có cờ `USE_MOCK` (biến env `VITE_USE_MOCK`) đọc `ui/src/mocks/*.json` khớp hợp đồng C0; khi tắt mock gọi `/api/*` qua Vite proxy → :8100.
- [x] List clause/version + Graph (cytoscape, màu theo status) + Timeline render từ mock.
**Verification:** ✅ build + dev chạy. Còn lại: mở trình duyệt xem trực quan (mắt người).
**Dependencies:** C0
**Files:** `ui/*`, `ui/src/api.ts`, `ui/src/{Graph,Timeline,ClauseList,App}.tsx`, `ui/src/mocks/*.json`
**Scope:** M

### C2: Benchmark harness skeleton + questions.yaml  (từ T8) ✅ DONE
**Description:** Khung chạy benchmark + schema bộ câu hỏi 4 nhóm; gọi `/ask` (mock) cho cả 2 mode.
**Status:** ✅ Chạy end-to-end trên mock (venv python3.12). Bảng cho thấy extended > standard: effective_version 0%→66.7%, superseded_excluded 0%→100%, conflict 80%→100%.
**Acceptance criteria:**
- [x] `benchmark/questions.yaml` schema `{id, group, question, as_of_date, gold:{...}}`, 5 câu seed đủ 4 nhóm.
- [x] `benchmark/run.py --config both --mock` chạy end-to-end, in bảng đúng cột, ghi `reports/benchmark.md`.
- [x] `client.py` (mode standard/extended, mock/live), `metrics.py` (4 metric tối thiểu).
**Verification:** ✅ `python -m benchmark.run --config both --mock` chạy, số phản ánh đúng hướng.
**Dependencies:** C0
**Files:** `benchmark/{questions.yaml,run.py,client.py,metrics.py,__init__.py}`, `benchmark/mocks/*.json`
**Scope:** M
**Chuyển cho C3 (metric đầy đủ):** thêm reference-following recall (crossref chấm ở clause đích, không phải keys[0]), Recall@K, Conflict P/R/F1, Answer correctness. Gold `q-crossref-01` cần metric riêng cho clause đích.

### ✅ Checkpoint P1 (cuối Ngày 1)
- [ ] UI chạy trên mock, harness chạy trên mock, hợp đồng API đã freeze. **Không phụ thuộc A/B để tới đây.**

---

## Phase 2 — Logic đo lường & view (Ngày 2, phần lớn vẫn mock-first)

### C3: Benchmark metrics module  (từ T15) ✅ DONE
**Description:** Cài công thức các chỉ số; test bằng fixtures, không cần API thật.
**Status:** ✅ 7 metric per-question + conflict P/R/F1 dataset-level. 15 unit test xanh. Trên mock: extended thắng effective_version/superseded/reference (0→100%), recall (70→100%), conflict F1 (0→100%).
**Acceptance criteria:**
- [x] Tính: Recall@K, Citation accuracy/present, Effective-version, Superseded-exclusion, Reference-following, Conflict P/R/F1, Answer correctness.
- [x] Mỗi metric có unit test input/expected cố định (`test_metrics.py`).
**Verification:** ✅ `pytest benchmark/tests -q` → 15 passed.
**Dependencies:** C0
**Files:** `benchmark/metrics.py`, `benchmark/tests/test_metrics.py`, `benchmark/run.py`
**Scope:** M

### C4: Graph view  (từ T16) ✅ DONE
**Description:** Cytoscape render Document/Clause/Version + cạnh REFERENCES/AMENDS/SUPERSEDES, màu theo status, click mở nội dung+nguồn.
**Status:** ✅ Node tô màu ACTIVE/SUPERSEDED, cạnh phân biệt loại (cam=AMENDS/SUPERSEDES, xanh=REFERENCES, đỏ=CONFLICTS). Click node → panel hiện clause_key + nguồn + khoảng hiệu lực + nội dung. Build xanh.
**Acceptance criteria:**
- [x] Node tô màu theo status; cạnh phân biệt loại quan hệ + có chú thích.
- [x] Click node → panel nội dung + document nguồn + hiệu lực.
- [x] Chạy trên `mocks/graph.json`; `USE_MOCK=false` chuyển sang `/graph` thật (đã kiểm build).
**Verification:** ✅ build xanh. Còn lại: mở trình duyệt xác nhận trực quan (mắt người).
**Dependencies:** C1
**Files:** `ui/src/Graph.tsx`, `ui/src/mocks/graph.json`, `ui/src/types.ts`
**Scope:** M

### C5: Timeline view  (từ T18) ✅ DONE
**Description:** Hiển thị version theo thời gian: thứ tự, effective_from/to, status, văn bản gây thay đổi; click mở nội dung.
**Status:** ✅ Dựng ở C1, khớp §10.2 (v1 5 ngày→SUPERSEDED, v2 3 ngày→ACTIVE); card màu theo status, click mở nội dung.
**Acceptance criteria:**
- [x] Timeline khớp bảng §10.2 từ mock.
- [x] Click version → nội dung đầy đủ.
**Verification:** ✅ build xanh; render trên `mocks/timeline.json`. Wire `/timeline/{clause_key}` thật sau (chỉ đổi cờ mock).
**Dependencies:** C1
**Files:** `ui/src/Timeline.tsx`, `ui/src/mocks/timeline.json`
**Scope:** S

### C5b: Chatbot UI  (bổ sung — trước đây ngầm định dùng chatbot SAG, nhưng chatbot SAG KHÔNG có versioning/conflict) ✅ DONE
**Description:** Khung chat gọi thẳng `/ask` của clause_layer; công tắc `standard ↔ extended` + ô `as_of_date`; hiện answer + citations + cảnh báo conflict + bằng chứng đã lọc.
**Status:** ✅ `Chat.tsx` + tab mặc định. Mock tách theo mode (`ask.json` extended, `ask_standard.json`) nên công tắc đổi câu trả lời 5 ngày↔3 ngày. Build xanh.
**Acceptance criteria:**
- [x] Nhập câu hỏi + as_of_date; gọi `/ask` (mock/live).
- [x] Công tắc standard/extended (thiết bị demo chính); hiển thị citation Điều/Khoản/Điểm + cảnh báo mâu thuẫn.
- [x] Chatbot dùng endpoint của mình, KHÔNG dùng chatbot SAG.
**Verification:** ✅ build xanh; mock đổi đáp án theo mode. Còn lại: xem trực quan trên trình duyệt.
**Dependencies:** C1 (+ B `/ask` khi chạy live)
**Files:** `ui/src/Chat.tsx`, `ui/src/App.tsx`, `ui/src/mocks/ask_standard.json`, `ui/src/api.ts`
**Scope:** M

### C5c: Upload/Admin UI  (bổ sung — trước đây ngầm định dùng upload SAG, nhưng upload SAG KHÔNG chạy clause pipeline) ✅ DONE
**Description:** Tab "Nạp tài liệu": kéo–thả/chọn tệp + mã văn bản + ngày hiệu lực → gọi `POST /ingest`; hiện cấu trúc Điều–Khoản–Điểm tách được, thao tác phát hiện (AMEND/REFERENCE…), và lỗi dữ liệu cần kiểm tra (khớp `§15.4`).
**Status:** ✅ `Upload.tsx` + tab sidebar. Mock giả lập xử lý 0.9s → trả cấu trúc + operations + issues. Build xanh.
**Acceptance criteria:**
- [x] Kéo–thả/chọn PDF/Word/MD; nhập document_code + effective_from; gọi `/ingest` (mock/live).
- [x] Hiển thị: trạng thái xử lý · bảng clause tách được · chip thao tác · cảnh báo `DATA_NEEDS_REVIEW`.
- [x] Nhấn mạnh: chạy SAG ingest **+** clause pipeline, không chỉ SAG.
**Verification:** ✅ build xanh; mock trả kết quả sau ~0.9s.
**Dependencies:** C1 (+ B `POST /ingest` khi live)
**Files:** `ui/src/Upload.tsx`, `ui/src/App.tsx`, `ui/src/mocks/ingest.json`, `ui/src/api.ts`, `docs/api-contract.md` (§3b)

### ✅ Checkpoint P2 (giữa/cuối Ngày 2)
- [ ] Metrics test xanh; Chatbot + Upload + Graph + Timeline chạy đẹp trên mock. Sẵn sàng cắm API thật.

---

## Phase 3 — Cắm API thật + hoàn thiện (cần A+B xong — Ngày 2 chiều → Ngày 3)

### C6: Chạy benchmark THẬT (2 cấu hình)  (từ T15/T19)
**Description:** Đổi harness sang API thật; chạy standard-RAG (SAG vector thô) vs SAG-extended trên hero data thật.
**Acceptance criteria:**
- [ ] `run.py --config both` gọi API thật, sinh `reports/benchmark.md` v1 với bảng so sánh.
- [ ] SAG-extended thắng effective-version & superseded-exclusion.
**Verification:** `reports/benchmark.md` có số thật; chênh lệch rõ.
**Dependencies:** **A** (hero data ingest xong: T13) + **B** (`/ask` cả 2 mode: T7/T10) ⚠️ đây là điểm chờ thật sự.
**Files:** `benchmark/run.py`, `reports/benchmark.md`
**Scope:** M

### C7: Benchmark final + phân tích  (từ T19)
**Description:** Đủ ~24-40 câu, gold freeze, biểu đồ + đoạn "vì sao SAG-extended thắng".
**Acceptance criteria:**
- [ ] ≥24 câu chia đều 4 nhóm; báo cáo có biểu đồ + phân tích.
- [ ] SAG-extended thắng ≥5/6 chỉ số.
**Verification:** `reports/benchmark.md` final review được.
**Dependencies:** C6
**Files:** `benchmark/questions.yaml`, `reports/benchmark.md`, `reports/charts/*`
**Scope:** M

### C8: README reproducible + push repo  (từ T20)
**Acceptance criteria:** người ngoài nhóm dựng lại được (SAG + clause_layer + ui + benchmark); `.env` không bị track.
**Verification:** làm theo README ra kết quả; `git push` sạch.
**Dependencies:** C6 (+ A/B code merge)
**Files:** `README.md`, `docs/demo.md`
**Scope:** S

### C9: Polish graph/timeline + UX  (từ T21, P2) ✅ DONE
**Status:** ✅ Graph có **filter theo 4 nhóm quan hệ** + nút "Tất cả"/"Chỉ nghiệp vụ". Chatbot có **chip câu hỏi mẫu**.
**Redesign (bổ sung, theo yêu cầu "đẹp như SAG"):** hệ design-token dark-first (`styles.css`); **app-shell có sidebar** (logo + nav 4 mục); **chat bong bóng** có lịch sử hội thoại + composer sticky + segmented toggle + citation card + alert mâu thuẫn; **graph nền "universe" tối** với node quầng sáng (cytoscape underlay), node to nhỏ theo loại, panel filter dạng card; **timeline dọc** có đường nối; bảng clause + status pill. Build (CSS tách 8KB) + dev (HTTP 200) xanh.
**Files thêm:** `ui/src/styles.css`; viết lại `App/Chat/Graph/Timeline/ClauseList.tsx`.
**Acceptance criteria:**
- [x] Filter theo loại quan hệ (ẩn/hiện cạnh theo nhóm nghiệp vụ).
- [x] Màu trạng thái node + chú thích; citation dễ đọc (Điều/Khoản/Điểm).
- [x] Chip câu hỏi mẫu cho demo nhanh.
**Dependencies:** C4, C5
**Files:** `ui/src/Graph.tsx`, `ui/src/Chat.tsx`
**Scope:** S

### C10: Slide (VIỆC CUỐI CÙNG)  (từ T22)
**Description:** Bài toán → điểm khác biệt → kiến trúc → **kết quả benchmark** → demo screenshot.
**Acceptance criteria:** slide 5 phút khớp `reports/benchmark.md`; ảnh graph/timeline.
**Dependencies:** C7 (số benchmark), C4/C5 (screenshot)
**Files:** `docs/slides.*`
**Scope:** S

### ✅ Checkpoint P3 (DoD Track C)
- [ ] AC-06 (timeline), AC-07 (benchmark) đạt; graph demo chạy; báo cáo final; slide xong.

---

## Rủi ro Track C
| Risk | Impact | Mitigation |
|---|---|---|
| Chờ A/B để bắt đầu | High | Mock-first: C0→C5 chạy trên JSON giả, chỉ C6+ cần đồ thật |
| B đổi shape API giữa chừng | Med | Freeze hợp đồng ở C0, commit; mọi đổi phải sửa `api-contract.md` trước |
| Benchmark không thấy chênh lệch | Med | Phối hợp A soạn câu hỏi *cố tình* dính bẫy version; kiểm tra effective-version trước |
| Hết giờ ngày 3 | High | C9 (polish) bỏ được; C10 (slide) không bao giờ bỏ; C6/C7 (benchmark) là ưu tiên #1 |

## G3 — Gap Graph UI (trục v2, MÀN CHÍNH) ✅ DONE (mock)
**Status:** ✅ `GapGraph.tsx` là tab chính "Điểm lệch". Luồng 3 bước chạy trên mock:
- ① **Phân tích thông tư mới** → `analyze` → điểm lệch hiện trên graph (cạnh nối clause thông-tư ↔ clause nội-bộ; màu theo severity; nhãn trạng thái).
- Click cạnh → panel: badge loại/severity/trạng thái · **nội bộ vs thông tư side-by-side** · **đề xuất sửa** (nút Copy) · trích dẫn 2 phía.
- ③ **Upload bản đã sửa → kiểm tra lại** → `recheck` → cạnh đổi màu/nét: RESOLVED (xanh đứt), OPEN (còn), NEW (mới); chip summary cập nhật.
- MISSING → node nội bộ "(chưa có)" nét đứt xám.
- Chatbot đã gỡ khỏi nav (giữ `Chat.tsx` đóng băng).
**Verify:** ✅ `npm run build` (tsc+vite) + dev HTTP 200.
**Files:** `ui/src/GapGraph.tsx`, `ui/src/App.tsx`, `ui/src/api.ts`, `ui/src/types.ts`, `ui/src/mocks/{analyze,recheck}.json`.
**Còn lại (live):** cắm `POST /analyze` + `/recheck` của B (G2/G7).

## Quyết định đã chốt
- **Baseline benchmark = Cách A:** gọi `POST /ask` với `mode: "standard" | "extended"`, chung một bộ sinh answer (chi tiết ở `docs/api-contract.md`). Track C KHÔNG gọi thẳng SAG.

## Open Questions
- Định dạng slide (Google Slides / Marp / PowerPoint)? Ảnh hưởng C10.
