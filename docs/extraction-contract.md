# Extraction Contract — Track A (LLM/regex trích xuất) ↔ Track B (versioning)

> Nguồn sự thật cho JSON mà **A sinh ra** và **B tiêu thụ**.
> A: viết extractor sao cho *đúng* shape này. B: viết versioning/ingest *tiêu thụ* shape này.
> Hai bên làm song song bằng **golden fixtures** (input văn bản → JSON kỳ vọng), không chờ nhau.
> **Mọi thay đổi shape phải sửa file này TRƯỚC.** Căn cứ: `TOPIC.md` §5, §10, §12, §14.

## Nguyên tắc phân vai (bất biến)
- **A (LLM đọc/trích):** đọc văn bản → *đề xuất* operation dưới dạng JSON. A KHÔNG ghi DB, KHÔNG quyết định version nào hiệu lực.
- **B (code quyết định):** nhận JSON → sinh `clause_key`, đóng/mở version, chọn hiệu lực (SQL). B là bên duy nhất chạm 3 bảng.
- Field không chắc chắn: A đặt `confidence` thấp / để `null` và đánh dấu `needs_review: true` → B đưa vào hàng chờ, không tự áp.

---

## 1. Clause Extraction (tài liệu gốc) — A → B

A tách Điều–Khoản–Điểm, trả **danh sách clause phẳng** kèm đường dẫn cha–con. B sinh `clause_key` (code) và tạo `Clause` + `ClauseVersion` số 1.

```jsonc
{
  "document_code": "TT10/2024",          // A đề xuất; B chuẩn hoá
  "effective_from": "2024-01-01",         // ngày hiệu lực của bản gốc (có thể null → B xử lý PENDING)
  "clauses": [
    {
      "article_no": "8",                  // Điều
      "clause_no": "2",                   // Khoản (null nếu chỉ tới Điều)
      "point_no": null,                   // Điểm a/b/c (null nếu không có)
      "parent": { "article_no": "8", "clause_no": null, "point_no": null }, // đường dẫn cha (null nếu là gốc Điều)
      "content": "Hồ sơ doanh nghiệp được xử lý trong 5 ngày.",
      "source_chunk_id": "sag-chunk-abc123",  // để nối về chunk gốc SAG
      "confidence": 0.98
    }
  ]
}
```
**B làm:** `clause_key = f(document_code, article, clause, point)` → vd `TT10-2024-D8-K2`. Tạo `Clause` nếu chưa có; tạo `ClauseVersion(version_no=1, status=ACTIVE|PENDING, change_type=ORIGINAL)`.

> ### Quy ước đặt tên (B sở hữu, code sinh — bất biến)
>
> **`document_code` → `doc_slug`:**
> - `document_code` (người đọc): A giữ nguyên cách văn bản tự xưng — `TT10/2024`, `Quy định A`, `Basel III`.
> - `doc_slug` (dùng trong key): B chuẩn hoá **một lần**, đăng ký vào bảng `documents` (cùng văn bản → luôn cùng slug):
>   bỏ dấu tiếng Việt → HOA → thay ký tự không phải `[A-Z0-9]` bằng `-` → gộp `-` → trim. B được rút gọn thủ công cho ngắn.
>   Ví dụ: `TT10/2024`→`TT10-2024`; `Quy định A`→`QD-A`; `Basel III`→`BASEL3`.
>
> **`clause_key = <doc_slug>-D<Điều>[-K<Khoản>][-<Điểm HOA>]`** — chỉ ghép tầng có thật; Điểm viết hoa (a→A):
> - Điều 8 → `TT10-2024-D8` · Khoản 2 Điều 8 → `TT10-2024-D8-K2` · Điểm b → `TT10-2024-D8-K2-B`.
> - Ca đặc biệt: "Điều 8a" → `D8A`; văn bản phi số chuẩn → slug đăng ký (`BASEL3`).
> - Sinh deterministic từ bộ `(doc_slug, article_no, clause_no, point_no)`; A KHÔNG tự chế `clause_key`.

---

## 2. Amendment Operations (văn bản sửa đổi) — A → B

A nhận diện thao tác sửa đổi và trả **một operation**. `operation` ∈ `AMEND | REPLACE_TEXT | PARTIALLY_REPLACE | REPEAL`.

### 2.1 `AMEND` — thay toàn bộ nội dung một khoản
```jsonc
{
  "operation": "AMEND",
  "target_clause": { "document_code": "TT10/2024", "article_no": "8", "clause_no": "2", "point_no": null },
  "new_content": "Hồ sơ doanh nghiệp được xử lý trong 3 ngày.",
  "effective_from": "2026-07-01",
  "created_by_document": "TT sửa đổi/2026",
  "confidence": 0.95
}
```
**B làm (1 transaction):** tìm `clause_key` → set `effective_to` + `SUPERSEDED` cho version cũ → tạo version mới `ACTIVE`, `change_type=AMENDED` → ghi `clause_relations(SUPERSEDES/AMENDS)`.

### 2.2 `REPLACE_TEXT` — thay một cụm từ
```jsonc
{
  "operation": "REPLACE_TEXT",
  "target_clause": { "document_code": "TT10/2024", "article_no": "8", "clause_no": "2", "point_no": null },
  "old_text": "5 ngày",
  "new_text": "3 ngày",
  "effective_from": "2026-07-01",
  "created_by_document": "TT sửa đổi/2026",
  "confidence": 0.9
}
```
**B làm:** lấy nội dung version hiện hành → thay `old_text`→`new_text` → tạo version mới.
**Guardrail:** nếu `old_text` xuất hiện **0 hoặc >1 lần** → B KHÔNG tự áp, đặt `needs_review`, ghi `DATA_NEEDS_REVIEW`.

### 2.3 `PARTIALLY_REPLACE` — thay một Điểm, giữ các Điểm khác
```jsonc
{
  "operation": "PARTIALLY_REPLACE",
  "target_clause": { "document_code": "TT10/2024", "article_no": "8", "clause_no": "2", "point_no": "b" },
  "new_content": "Điểm b (nội dung mới).",
  "effective_from": "2026-07-01",
  "created_by_document": "TT sửa đổi/2026",
  "confidence": 0.93
}
```
**B làm:** chỉ tạo version mới cho `...-K2-B`. Điểm a/c **không đụng**. KHÔNG đánh dấu cả Khoản 2 / cả văn bản hết hiệu lực (AC-04). `change_type=PARTIALLY_REPLACED`.

### 2.4 `REPEAL` — bãi bỏ
```jsonc
{
  "operation": "REPEAL",
  "target_clause": { "document_code": "TT10/2024", "article_no": "8", "clause_no": "2", "point_no": null },
  "effective_from": "2026-07-01",
  "created_by_document": "TT bãi bỏ/2026",
  "confidence": 0.9
}
```
**B làm:** set version hiện hành `REPEALED` + `effective_to`; ghi `clause_relations(REPEALS)`. Không tạo version nội dung mới.

---

## 3. Cross-reference — A → B

A trích quan hệ dẫn chiếu (TOPIC.md §12); B ghi `clause_relations(REFERENCES)`.
```jsonc
{
  "operation": "REFERENCE",
  "source_clause": { "document_code": "Quy định A", "article_no": "3", "clause_no": "2", "point_no": null },
  "target": { "document_code": "TT10/2024", "article_no": "8", "clause_no": null, "point_no": null },
  "confidence": 0.9
}
```
**B làm:** resolve `source_clause_version_id` (version hiện hành của A) + `target_clause_id` → ghi `clause_relations(relation_type=REFERENCES)`. Khi trả lời, B đi theo cạnh này (T10/B7).

---

## 4. Quy ước chung
- **Ngày:** ISO `YYYY-MM-DD`. Thiếu ngày hiệu lực → `effective_from: null`; B đặt `PENDING`, không chọn trước mốc.
- **`confidence`:** 0..1. Ngưỡng B tự áp mặc định ≥ 0.75; dưới ngưỡng → `needs_review`.
- **`document_code`:** A đề xuất chuỗi người-đọc-được; B chuẩn hoá thành slug trong `clause_key`. Bảng ánh xạ do B giữ.
- **Không khớp `target_clause`:** nếu B không tìm thấy `clause_key` đích → ghi `DATA_NEEDS_REVIEW`, không tạo version mồ côi.

## Golden fixtures (chỗ A & B gặp nhau)
- A đặt: `clause_layer/tests/fixtures/extract/<name>.input.txt` + `<name>.expected.json` (đúng shape trên).
- B viết versioning/ingest test đọc `<name>.expected.json` làm input → assert kết quả 3 bảng.
- Nhờ vậy A (LLM) và B (SQL) test độc lập, không chờ nhau.

## Trạng thái duyệt
- [ ] A xác nhận sinh đúng shape này.
- [ ] B xác nhận tiêu thụ đúng shape này.
