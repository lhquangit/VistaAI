# VistaAI — Radar tuân thủ cho Quản lý Rủi ro ngân hàng
### Giải pháp phát hiện điểm lệch giữa chính sách nội bộ và thông tư mới

---

## 1. Bài toán

Mỗi khi Ngân hàng Nhà nước ban hành **thông tư/nghị định mới**, bộ phận **Quản lý Rủi ro** của ngân hàng phải rà **toàn bộ chính sách nội bộ** (hàng trăm điều khoản) để tìm chỗ chính sách của mình đang **lệch** với quy định mới.

Hiện làm **thủ công**: đọc từng văn bản, đối chiếu bằng mắt → **mất nhiều tuần, dễ sót**, và mỗi chỗ sót là một **rủi ro pháp lý** (bị phạt, buộc chỉnh sửa).

> **Mục tiêu:** Nạp thông tư mới → hệ tự chỉ ra **chính xác các điểm lệch** trong chính sách nội bộ, **xếp theo mức rủi ro**, kèm **bằng chứng hai phía** và **đề xuất sửa** — từ *vài tuần* xuống *vài phút*.

---

## 2. Ba loại điểm lệch (theo ngôn ngữ rủi ro)

| Loại | Ý nghĩa | Ví dụ |
|---|---|---|
| **① VI PHẠM** (rủi ro cao) | Chính sách nội bộ đặt giá trị/điều kiện **trái** với thông tư | TT: trần lãi suất **4%** · Nội bộ: **5%** → vi phạm |
| **② THIẾU** (rủi ro trung bình–cao) | Thông tư **bắt buộc** một điều mà nội bộ **chưa có** | TT bắt xác thực 2 lớp; chính sách chưa quy định |
| **③ DẪN-CHIẾU lỗi thời** (rủi ro thấp–TB) | Nội bộ **viện dẫn** văn bản cũ mà thông tư mới đã **thay thế** | Nội bộ dẫn "Thông tư 23/2014" nay đã bị thay |

---

## 3. Ý tưởng cốt lõi

Bài toán này **không giải được** bằng hai cách quen thuộc:
- **Tìm kiếm ngữ nghĩa (RAG thường):** chỉ trả về đoạn "liên quan", **không biết** hai đoạn có **mâu thuẫn** hay không; và **không thấy được cái THIẾU** (vì cái thiếu thì không có đoạn nào để tìm).
- **Hỏi thẳng LLM "tìm mâu thuẫn":** dễ **bịa** (báo nhầm), không truy vết được, không tin được cho việc tuân thủ.

**Giải pháp của VistaAI = quy trình 3 lớp có kiểm soát:**

```
Lớp 1 — Tách văn bản thành từng ĐIỀU KHOẢN (để so từng điều & truy vết chính xác)
Lớp 2 — Với mỗi điều khoản thông tư, TÌM điều khoản nội bộ LIÊN QUAN
Lớp 3 — SO SÁNH có kiểm soát → phân loại điểm lệch + mức rủi ro + đề xuất sửa
        (LLM đọc & giải thích, BẮT trích dẫn đúng câu làm bằng chứng — không cho bịa)
```

Điểm mấu chốt: **từng điểm lệch đều truy được về đúng điều khoản ở cả hai phía** (chính sách nội bộ ↔ thông tư), có bằng chứng — đúng thứ bộ phận rủi ro cần để bảo vệ trước thanh tra.

---

## 4. Cách hoạt động

### 4.1 Tách điều khoản (Lớp 1)
Văn bản pháp lý VN có cấu trúc **Điều → Khoản → Điểm**. Hệ tách văn bản theo đúng cấu trúc này, **mỗi điều khoản = một đơn vị** có mã định danh (`clause_key`, ví dụ `SHB-TGKH-D8-K2-B` = Điểm b, Khoản 2, Điều 8).

*Vì sao?* Điểm lệch xảy ra ở **cấp điều khoản**, không phải cả văn bản. Tách nhỏ để: (a) so đúng điều với đúng điều, (b) **trích dẫn chính xác** khi báo cáo.

### 4.2 Tìm điều khoản liên quan (Lớp 2)
Với **mỗi điều khoản của thông tư mới**, hệ tìm trong kho chính sách nội bộ ra **điều khoản nói về cùng chủ đề** — dựa trên **ý nghĩa** (embedding tiếng Việt), không phải trùng từ khoá. Ví dụ thông tư nói "kỳ hạn tối thiểu", nội bộ nói "thời gian gửi không dưới…" → vẫn khớp được.

- Nếu **tìm được** điều khoản liên quan → đưa cặp đó sang Lớp 3.
- Nếu **không có** điều khoản nào đủ liên quan → đây là dấu hiệu của **② THIẾU** (nội bộ chưa quy định điều thông tư yêu cầu).

### 4.3 Phát hiện & phân loại điểm lệch (Lớp 3 — lõi)
Với cặp "điều khoản thông tư ↔ điều khoản nội bộ", hệ **so sánh có kiểm soát** và phân loại:

- **① VI PHẠM:** hai bên quy định **khác nhau** về giá trị/điều kiện (4% vs 5%, "bắt buộc" vs "không bắt buộc"). LLM phải **trích đúng câu chọi nhau** ở cả hai phía làm bằng chứng.
- **② THIẾU:** thông tư yêu cầu điều mà không có điều khoản nội bộ tương ứng (phát hiện ở Lớp 2).
- **③ DẪN-CHIẾU lỗi thời:** điều khoản nội bộ viện dẫn một văn bản mà thông tư mới đã thay thế.

**Nguyên tắc "precision-first":** chỉ báo khi **chắc chắn** có bằng chứng; nếu mơ hồ → đánh dấu "cần rà thủ công", **không dựng mâu thuẫn giả**. Với công cụ tuân thủ, *báo nhầm còn tệ hơn bỏ sót* vì làm mất niềm tin.

### 4.4 Xếp hạng rủi ro + đề xuất sửa
- **Mức rủi ro** gán theo quy tắc: vi phạm ngưỡng cứng (lãi suất, hạn mức, vốn) = **CAO**; thiếu kiểm soát bắt buộc = **TRUNG BÌNH–CAO**; dẫn chiếu lỗi thời = **THẤP–TB**.
- **Đề xuất sửa:** hệ viết lại **câu điều khoản nội bộ** cho khớp thông tư (giữ nguyên số Điều/Khoản, chỉ đổi chỗ lệch) để bộ phận rủi ro dùng làm cơ sở chỉnh chính sách.

### 4.5 Vòng khép kín (kiểm tra lại)
Bộ phận rủi ro sửa chính sách theo đề xuất → **upload bản đã sửa** → hệ **kiểm tra lại** và báo trạng thái từng điểm: **ĐÃ KHẮC PHỤC / CÒN / MỚI PHÁT SINH**. Khép vòng: *phát hiện → sửa → xác nhận*.

---

## 5. Vì sao vượt cách thông thường

| Tiêu chí | RAG thường / Hỏi-LLM-suông | **VistaAI** |
|---|---|---|
| Phát hiện **THIẾU** (không có đoạn để tìm) | ❌ bỏ sót | ✅ suy từ "vắng mặt" |
| Phát hiện **VI PHẠM giá trị** | ❌ chỉ thấy "cùng chủ đề" | ✅ chỉ rõ giá trị chọi nhau |
| **DẪN-CHIẾU lỗi thời** (khái niệm thời gian) | ❌ không có | ✅ theo dõi thay thế văn bản |
| **Ít báo nhầm** (precision) | ❌ hay ảo giác | ✅ bắt trích dẫn + precision-first |
| **Truy vết** cho thanh tra | ❌ mờ | ✅ mã điều khoản + trích dẫn 2 phía |
| **Xếp theo rủi ro** | ❌ | ✅ mức rủi ro để ưu tiên |

**Một câu:** *"Khi có thông tư mới, hệ chỉ ra đúng chỗ chính sách ngân hàng vi phạm / thiếu / lỗi thời — xếp theo rủi ro, có bằng chứng và đề xuất sửa — thứ mà tìm-kiếm-ngữ-nghĩa thường bỏ sót."*

---

## 6. Kiến trúc & công nghệ

```
┌── Giao diện (React) ──────────────────────────────────────────┐
│  • Màn "Điểm lệch": nạp thông tư → graph rủi ro + chi tiết      │
│  • Màn "Kho chính sách": xem điều khoản nội bộ theo tài liệu    │
│  • Màn "Nạp tài liệu": bổ sung chính sách nội bộ vào kho        │
└───────────────────────────┬───────────────────────────────────┘
                            │  (REST /analyze, /ingest, /clauses)
┌───────────────────────────▼───────────────────────────────────┐
│  Lõi phân tích (FastAPI)                                        │
│   Tách điều khoản → Tìm liên quan → So sánh & phân loại         │
│   → Xếp rủi ro → Đề xuất sửa → Kiểm tra lại                     │
└───┬──────────────────┬───────────────────────┬────────────────┘
    │                  │                       │
 Retrieval          FPT AI Inference        MinIO
 (ngữ nghĩa)        • Embedding tiếng Việt   (lưu tài liệu gốc)
                    • LLM đọc/so/viết đề xuất
```
- **LLM & Embedding:** FPT AI Inference — model chat + **embedding tiếng Việt** (quyết định độ chính xác khi tìm điều khoản liên quan).
- **Retrieval:** tìm điều khoản liên quan theo ngữ nghĩa (nền SAG cho tìm-kiếm + đi theo dẫn chiếu).
- **Lưu trữ:** tài liệu gốc lưu ở MinIO (kho object); dữ liệu điều khoản phục vụ so sánh.

---

## 7. Đầu vào / Đầu ra

**Đầu vào:**
- **Kho chính sách nội bộ** (nạp trước — các quy định của ngân hàng).
- **Một thông tư mới** (nạp lúc cần phân tích).

**Đầu ra:**
- **Báo cáo điểm lệch** trên graph + danh sách, **xếp theo mức rủi ro**.
- Mỗi điểm: loại (vi phạm/thiếu/lỗi thời) · điều khoản nội bộ ↔ điều khoản thông tư · **trích dẫn 2 phía** · **đề xuất câu sửa**.
- Sau khi sửa: **trạng thái đã khắc phục / còn**.

---

## 8. Chứng minh hiệu quả (Benchmark)

Trên cùng một bộ dữ liệu có **đáp án chuẩn** (chuyên gia gắn nhãn các điểm lệch đúng), so **VistaAI** với **RAG thường**:
- **Precision / Recall / F1** theo từng loại điểm lệch.
- Kỳ vọng: RAG thường **bỏ sót gần hết THIẾU và DẪN-CHIẾU** và **báo nhầm nhiều ở VI PHẠM**; VistaAI thắng rõ — đây là bằng chứng định lượng cho ban giám khảo.

---

*Phạm vi bản demo hiện tại: chạy trên tài liệu Markdown; retrieval theo ngữ nghĩa; đang mở rộng phần đi-theo-dẫn-chiếu (SAG) và lưu trữ bền. Chi tiết trạng thái kỹ thuật: `docs/ARCHITECTURE.md`.*
