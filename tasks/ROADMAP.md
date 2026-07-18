# ROADMAP — VistaAI: Radar tuân thủ cho Quản lý Rủi ro (VAIC 2026)

## 🎯 Câu chuyện dự thi (đã chốt)
**Cho bộ phận Quản lý Rủi ro ngân hàng.** Khi có **thông tư mới của NHNN**, hệ tự quét **toàn kho chính sách nội bộ** và chỉ ra đúng chỗ chính sách đang **VI PHẠM / THIẾU / DẪN-CHIẾU lỗi thời**, xếp theo **mức rủi ro**, kèm **bằng chứng 2 phía + đề xuất sửa**, rồi **kiểm tra lại** sau khi sửa.

**Điểm ăn điểm (thứ RAG thường / hỏi-LLM-suông làm SAI):**
1. **THIẾU tuân thủ** — không có đoạn "giống" để tìm → similarity search bỏ sót; ta suy từ *vắng mặt*.
2. **VI PHẠM giá trị** — RAG chỉ thấy "cùng chủ đề", không biết 4% vs 5% là xung đột; ta **bóc số → code so**.
3. **DẪN-CHIẾU lỗi thời** — cần khái niệm thời gian/thay thế mà RAG không có.
4. **Precision** — hỏi-LLM-suông báo nhầm nhiều; ta precision-first + truy vết → QLRR tin được.

> Một câu: *"Khi có thông tư mới, hệ chỉ ra đúng chỗ chính sách ngân hàng vi phạm/thiếu/lỗi thời — xếp theo rủi ro, có bằng chứng và đề xuất sửa — thứ tìm-kiếm-ngữ-nghĩa thường bỏ sót."*

---

## ✅ Nền đã có (chạy thật, dùng lại được)
- Parse PDF/MD → tách Điều/Khoản/Điểm (`clause_key`) · embed FPT Vietnamese_Embedding · retrieval cấp clause · LLM bóc provision-frame · **code so giá trị → gap (CONTRADICTION/MISSING/STALE_REF) + severity**. 22 test.
- UI: **Điểm lệch** (upload thông tư → graph), **Điều khoản** (kho gốc live), **Nạp tài liệu** (ingest live).
- **MinIO** lưu bản gốc · **Docker compose** (minio+clause_layer+ui) triển khai 1 lệnh.
- SAG chạy (SQLite+LanceDB, embedding tiếng Việt) — **chưa cắm vào luồng** (xem P4).

**Thành thật:** nền này mới phô phần *tầm thường* (embed+cosine+so). Điểm khác biệt (bên dưới) **chưa build tới** → đó là việc còn lại.

---

## 🛣️ Lộ trình tới bài thi THẮNG (ưu tiên theo giá trị)

### P1 — Kịch bản dữ liệu QLRR có SỐ ⭐ LINCHPIN
> Không có cái này thì mọi thứ khác vô nghĩa (hiện chính sách SHB định tính → VI PHẠM chưa nổ).
- [ ] Chọn/soạn **chính sách nội bộ có ngưỡng cụ thể** (lãi suất, hạn mức, thời hạn, tỉ lệ…) — dựa trên tài liệu SHB thật, bổ sung con số nơi cần.
- [ ] Soạn **1 thông tư mới** đụng vào chúng, tạo đủ 3 loại: **VI PHẠM (số chọi số)**, **THIẾU (yêu cầu mới)**, **DẪN-CHIẾU (viện dẫn văn bản cũ)**.
- [ ] Ghi trước "đáp án" (điểm lệch mong đợi) → làm gold cho P3.
- **Done when:** upload thông tư → ra ≥1 VI PHẠM **HIGH** (không phải "cần rà").

### P2 — 3 detector chắc trên dữ liệu đó
- [ ] **VI PHẠM giá trị:** siết provision-frame + bảng so (đơn vị, chiều min/max) → CONTRADICTION HIGH đúng.
- [ ] **THIẾU:** đã có (ngưỡng retrieval); calibrate ngưỡng bằng gold.
- [ ] **DẪN-CHIẾU lỗi thời (mới):** trích "theo Thông tư X" trong chính sách nội bộ + **registry "thông tư mới thay X"** → flag STALE_REF. (Nhẹ, không cần versioning đầy đủ.)
- **Done when:** cả 3 loại phát hiện đúng trên kịch bản P1.

### P3 — Benchmark vs RAG thường ⭐ BẰNG CHỨNG (điểm chấm #1)
- [ ] **Baseline:** RAG thường = retrieval + hỏi LLM "liệt kê mâu thuẫn" (không cấu trúc).
- [ ] **Solution:** pipeline có cấu trúc (typed gap + code compare).
- [ ] Gold nhãn (từ P1) → đo **Precision/Recall/F1 theo từng loại**.
- **Done when:** báo cáo cho thấy baseline **bỏ sót THIẾU/DẪN-CHIẾU (~0)** và **báo nhầm nhiều ở VI PHẠM**, còn ta thắng rõ.

### P4 — SAG làm retrieval + baseline (đúng đề bài)
- [ ] Ingest chính sách nội bộ vào **SAG** (clause-aligned `heading_strict`).
- [ ] `/analyze` dùng **SAG multi** để sinh ứng viên + **đi theo dẫn chiếu** (mạnh cho DẪN-CHIẾU).
- [ ] Thêm baseline **SAG vector thô** vào benchmark (song song baseline naive).
- **Done when:** solution chạy trên SAG; benchmark có cột SAG-vector.
> Ghi chú công tâm: điểm khác biệt chính là **lớp typed-gap**, không phải engine retrieval; SAG cần cho **đúng đề + cross-ref multi-hop + baseline**, cosine hiện tại làm interim.

### P5 — Vòng khép kín (workflow QLRR)
- [ ] **Remediation live** (G6): LLM viết lại câu điều khoản nội bộ cho khớp thông tư.
- [ ] **Recheck live** (G7): upload chính sách đã sửa → trạng thái ĐÃ SỬA / CÒN / MỚI.
- **Done when:** demo: phát hiện → sửa → upload lại → "đã khắc phục 2/3".

### P6 — Đóng gói dự thi
- [ ] Demo mượt (graph rủi ro + click chi tiết + benchmark cạnh bên).
- [ ] Slide: nỗi đau QLRR → giải pháp → **benchmark thắng** → demo. README (đã có, cập nhật).

---

## Ưu tiên nếu thiếu thời gian
1. **Bất khả xâm phạm:** P1 → P2 → P3 (dữ liệu + 3 detector + benchmark = câu chuyện + bằng chứng).
2. **Rất nên:** P5 (vòng khép kín — wow) + P4 (SAG, đúng đề).
3. **Cắt trước:** đánh bóng UI, tab phụ (Knowledge Graph/Timeline đang "đang phát triển").

## Con trỏ hiện tại: **P1** — soạn kịch bản dữ liệu QLRR có SỐ.
> Đây là chốt chặn: khi có dữ liệu đúng, các detector + benchmark mới chứng minh được câu chuyện.
