# Extraction Contract — Track A (LLM trích xuất) ↔ Track B (versioning)

> Nguồn sự thật cho JSON mà **A sinh ra** và **B tiêu thụ**.
> A: viết extractor sao cho *đúng* shape này. B: viết versioning/ingest *tiêu thụ* shape này.
> Hai bên làm song song bằng **golden fixtures** (input văn bản → JSON kỳ vọng), không chờ nhau.
> **Mọi thay đổi shape phải sửa file này TRƯỚC.** Căn cứ: `TOPIC.md` §5, §10, §12, §14.

## Revision 2026-07-18 — pipeline corpus pháp luật

- Phân loại bằng **tiêu đề/phần mở đầu trước Điều đầu tiên**, không quét keyword toàn thân:
  `ORIGINAL | AMENDMENT | CONSOLIDATED`.
- `CONSOLIDATED` là snapshot chỉ đọc để QA, không seed thêm một lịch sử version trùng.
- `ORIGINAL` được tách `THONG_TU → DIEU → KHOAN → DIEM`; các marker `1.`, `2.`,
  `a)`, `b)` chỉ được nâng cấp khi đang nằm trong Điều/Khoản tương ứng.
- Với `AMENDMENT`, heading Markdown xác định chunk đầu vào cấp **Điều của chính
  văn bản sửa đổi**. LLM trả `actions[]`, mỗi phần tử là một chunk nhỏ chỉ chứa
  một action; không dùng regex trên marker `1.`, `2.` để chia action.
- Mỗi Điều là một Model Hub request độc lập; các request chạy song song. LLM chỉ
  trả action index, source locator, target context và line span. Code kiểm tra
  coverage/overlap rồi cắt nguyên văn từ Markdown.
- Mỗi request kèm document envelope lấy từ ba nơi: tiêu đề/tên đầy đủ của thông
  tư, preamble, và các dẫn chiếu xuất hiện ngay trong Điều. Mỗi action phải trả
  `target_context_document_code` thuộc envelope.
- Mỗi thao tác trả vị trí Khoản/Điểm nguồn, span và các dòng context. Chunk xử lý
  có định danh riêng `chunk:<MÃ_THÔNG_TƯ>-D<Điều>:<index>` và chỉ liên kết tới
  Điều/Khoản/Điểm nguồn; chunk không tạo thêm cấp trong cây pháp lý.
- Phải tách biệt ba loại số: Khoản nguồn của thông tư sửa đổi, Khoản/Điểm đích
  được dẫn chiếu, và số nằm trong quoted replacement. Ví dụ `1. Sửa đổi khoản 2
  Điều 1 ... "2. ..."` tạo source key `...-D1-K1`; dòng `"2. ..."` vẫn nằm trong
  K1, không mở K2.
- Nếu LLM trả số nguồn không hợp lệ, chồng lấn hoặc bỏ sót dòng không rỗng, toàn
  Điều fallback về `...-D<n>` và ghi warning; không tạo clause suy đoán.
- Sau khi agent đọc action chunks, pipeline đối chiếu danh sách operation với
  decision cấp Điều. Lệch thứ tự/target/nội dung thì dùng decision cấp Điều và
  ghi `ACTION_RECONCILIATION_FALLBACK`; action chunks vẫn được lưu để review.
- Operation chuẩn hiện tại:
  `AMEND | ADD | REPLACE_TEXT | REPEAL | SUSPEND`. Thay một Điểm được biểu diễn
  bằng `AMEND` với target có `point_no`, không cần một operation riêng.
- Agent bắt buộc truy vấn phiên bản hiện hành và trả thao tác có cấu trúc.
  Agent không tự ghi phiên bản; code áp điều kiện an toàn, đóng/mở phiên bản và
  ghi quan hệ.
- Với thao tác sửa nội dung, kết quả trích từ thông tư sửa đổi không được ghi
  trực tiếp. Pipeline lấy toàn bộ nội dung hiện hành của đơn vị đã resolve, gửi
  **nội dung hiện hành + yêu cầu sửa + nội dung kèm theo yêu cầu** qua
  `StructuredModelHub`, rồi chỉ nhận lại toàn bộ nội dung mới của đúng đơn vị đó.
  Dẫn chiếu `b(ii)` được sửa bên trong `Điểm b`; không tạo cấp `b(ii)` và không
  dùng riêng đoạn `(ii)` để ghi đè toàn bộ Điểm b.
- Một Điều có thể sinh nhiều action chunk; mỗi chunk vẫn có thể sinh nhiều
  operation kỹ thuật khi bung subtree. `action_index` giữ thứ tự thi hành và
  không được gom thành một operation tổng quát.
- Mỗi target phải có đủ `document_code`, `article_no`, `clause_no`, `point_no`
  khi văn bản cung cấp. Resolver thử từ cấp sâu nhất:
  `Điểm/tiểu điểm → Khoản → Điều → Thông tư` và dừng ở ancestor đầu tiên tồn tại.
  Toàn bộ bước thử phải được lưu làm resolution trace.
- `ADD` được phép dùng ancestor đầu tiên làm parent. Các operation thay đổi/xóa
  (`AMEND`, `REPLACE_TEXT`, `REPEAL`, `SUSPEND`) chỉ tự áp khi resolve đúng target;
  nếu chỉ tìm thấy ancestor thì đưa vào review để không sửa nhầm cả cấp cha.
- Mọi model-backed agent phải đi qua `StructuredModelHub`; bản fallback/CI dùng
  rule agent xác định để có thể tái lập kết quả.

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

> **Quy ước `clause_key` (B sở hữu, code sinh):** `<DOC>-D<article>[-K<clause>][-<POINT hoa>]`.
> Ví dụ: Điều 8 → `TT10-2024-D8`; Khoản 2 → `...-D8-K2`; Điểm b → `...-D8-K2-B`.

---

## 2. Amendment Operations (văn bản sửa đổi) — A → B

A nhận diện thao tác sửa đổi và trả **một hoặc nhiều operation có thứ tự**.
`operation` ∈ `AMEND | ADD | REPLACE_TEXT | REPEAL | SUSPEND`.

```jsonc
{
  "source_article_key": "TT12-2024-D1",
  "ordered_operations": [
    {
      "action_index": 1,
      "operation": "AMEND",
      "target": {
        "document_code": "TT39-2016",
        "article_no": "2",
        "clause_no": "1",
        "point_no": null
      }
    },
    {
      "action_index": 2,
      "operation": "ADD",
      "target": {
        "document_code": "TT39-2016",
        "article_no": "2",
        "clause_no": "13",
        "point_no": null
      }
    }
  ]
}
```

Code áp tuần tự theo `action_index`; action sau nhìn thấy node/version do action
trước vừa tạo. Mỗi action có kết quả và review state độc lập.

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

### 2.3 `AMEND` một Điểm — thay một Điểm, giữ các Điểm khác
```jsonc
{
  "operation": "AMEND",
  "target_clause": { "document_code": "TT10/2024", "article_no": "8", "clause_no": "2", "point_no": "b" },
  "new_content": "Điểm b (nội dung mới).",
  "effective_from": "2026-07-01",
  "created_by_document": "TT sửa đổi/2026",
  "confidence": 0.93
}
```
**B làm:** chỉ tạo version mới cho `...-K2-B`. Điểm a/c **không đụng**. KHÔNG đánh dấu cả Khoản 2 / cả văn bản hết hiệu lực (AC-04). `change_type=AMEND`.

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

### 2.5 `ADD` — bổ sung Điều/Khoản/Điểm chưa tồn tại

```jsonc
{
  "operation": "ADD",
  "target_clause": { "document_code": "TT10/2024", "article_no": "8", "clause_no": "3", "point_no": null },
  "new_content": "Nội dung khoản mới.",
  "effective_from": "2026-07-01",
  "created_by_document": "TT sửa đổi/2026",
  "confidence": 0.95
}
```

**B làm:** kiểm tra target chưa có version hiện hành và parent đã tồn tại, sau đó
tạo Clause + version đầu tiên, ghi relation `ADDS`. Nếu target đã tồn tại thì đưa
vào review, không tự đổi `ADD` thành `AMEND`.

### 2.6 `SUSPEND` — ngưng/đình chỉ hiệu lực

`SUSPEND` đóng version hiện hành với trạng thái `SUSPENDED` và ghi relation
`SUSPEND`. Có thể cùng ngày với operation `ADD` trước nó: điều khoản được ghi nhận
trong lịch sử nhưng không có khoảng thời gian hoạt động.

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
