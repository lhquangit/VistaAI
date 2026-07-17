# Advanced RAG Knowledge Base for Banking

## 1. Thông tin tài liệu


| Thuộc tính       | Giá trị                                                                                                                             |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Tên sản phẩm     | Advanced RAG Knowledge Base – AI Chatbot for Complex Banking Document Retrieval                                                     |
| Phiên bản spec   | 1.0                                                                                                                                 |
| Mục tiêu         | Xây dựng chatbot tra cứu tài liệu ngân hàng có khả năng xử lý tham chiếu, phiên bản, thay thế một phần và cảnh báo mâu thuẫn        |
| Nền tảng đề xuất | SAG (github repo: [https://github.com/Zleap-AI/SAG](https://github.com/Zleap-AI/SAG)) + Clause Versioning Layer + Conflict Detector |


## 2. Bối cảnh

SHB quản lý hàng nghìn tài liệu nội bộ và bên ngoài, bao gồm:

- Chính sách và quy định nội bộ.
- Thông tư của Ngân hàng Nhà nước.
- Văn bản của Chính phủ.
- Quy định Basel.
- Quy trình hoạt động.
- Mẫu hợp đồng và tài liệu hướng dẫn.

Một văn bản có thể dẫn chiếu đến nhiều văn bản khác, được sửa đổi nhiều lần hoặc chỉ bị thay thế một phần. RAG thông thường chủ yếu tìm các đoạn có ngữ nghĩa gần câu hỏi nên có nguy cơ sử dụng nội dung cũ hoặc bỏ sót tài liệu liên quan.

## 3. Mục tiêu sản phẩm

Hệ thống cho phép nhân viên và khách hàng đặt câu hỏi bằng ngôn ngữ tự nhiên trên toàn bộ kho tài liệu ngân hàng và nhận câu trả lời:

- Được tổng hợp từ một hoặc nhiều tài liệu.
- Có trích dẫn đến nguồn gốc.
- Theo dõi được tài liệu và điều khoản được dẫn chiếu.
- Chỉ sử dụng phiên bản có hiệu lực tại thời điểm được hỏi.
- Không sử dụng điều khoản đã bị thay thế.
- Cảnh báo khi phát hiện các quy định không nhất quán.

## 4. Phạm vi

### 4.1. Trong phạm vi

1. Nhập và xử lý tài liệu PDF, Word, Markdown hoặc văn bản.
2. Tìm kiếm bằng ngôn ngữ tự nhiên.
3. Trả lời kèm trích dẫn nguồn.
4. Tách và quản lý cấu trúc Điều – Khoản – Điểm.
5. Theo dõi tham chiếu chéo giữa các điều khoản.
6. Quản lý phiên bản và thời gian hiệu lực của điều khoản.
7. Loại bỏ phiên bản hết hiệu lực khỏi bằng chứng trả lời.
8. Xử lý thay thế một phần ở cấp điều khoản.
9. Phát hiện và cảnh báo quy định có khả năng mâu thuẫn.
10. Hiển thị Knowledge Graph và Clause Version Timeline.
11. Dashboard cập nhật tài liệu.
12. Benchmark với RAG thông thường.

### 4.2. Ngoài phạm vi MVP

- Tự động đưa ra phán quyết pháp lý cuối cùng khi hai quy định mâu thuẫn.
- Xây dựng lại toàn bộ SAG retrieval engine.
- Xây dựng một hệ thống quản trị tuân thủ ngân hàng hoàn chỉnh.
- Tự động hỗ trợ mọi cấu trúc văn bản không chuẩn ngay trong phiên bản đầu tiên.

## 5. Khái niệm Điều – Khoản – Điểm

```text
Văn bản
└── Điều
    └── Khoản
        └── Điểm
```

- **Điều:** Nhóm nội dung lớn quy định một vấn đề.
- **Khoản:** Quy định cụ thể nằm trong một Điều, thường được đánh số `1`, `2`, `3`.
- **Điểm:** Ý nhỏ nằm trong một Khoản, thường được đánh dấu `a`, `b`, `c`.

Ví dụ:

```text
Điều 8. Điều kiện vay vốn

1. Khách hàng cá nhân phải:
   a) Có căn cước công dân hợp lệ;
   b) Có nguồn thu nhập ổn định.

2. Khách hàng doanh nghiệp phải:
   a) Có đăng ký kinh doanh hợp lệ;
   b) Có phương án sử dụng vốn khả thi.
```

Định danh tương ứng:


| Nội dung              | `clause_key`        |
| --------------------- | ------------------- |
| Điều 8                | `TT10-2024-D8`      |
| Khoản 2 Điều 8        | `TT10-2024-D8-K2`   |
| Điểm b Khoản 2 Điều 8 | `TT10-2024-D8-K2-B` |


Không phải Điều nào cũng có đủ Khoản và Điểm. Hệ thống lưu đơn vị nhỏ nhất có nội dung độc lập, đồng thời giữ đường dẫn cấu trúc cha – con để trích dẫn đúng ngữ cảnh.

## 6. SAG và điểm cải tiến so với RAG

### 6.1. RAG thông thường

```text
Tài liệu → Chia chunk → Embedding → Vector Search → LLM trả lời
```

RAG thông thường chủ yếu tìm từng chunk độc lập dựa trên độ tương đồng với câu hỏi.

### 6.2. SAG

SAG tổ chức dữ liệu theo mô hình:

```text
Một Chunk được giữ nguyên
├── Một Event mô tả ý nghĩa chính
└── Nhiều Entities làm điểm kết nối
```

- **Chunk:** Nội dung gốc, dùng làm bằng chứng và citation.
- **Event:** Ý nghĩa hoàn chỉnh được trích xuất từ chunk.
- **Entity:** Các đối tượng quan trọng như văn bản, quy trình, khách hàng, thời hạn.

Chunk, Event và Entity được embedding để tìm kiếm ngữ nghĩa. Quan hệ Event–Entity được lưu trong cơ sở dữ liệu quan hệ để SAG mở rộng kết quả bằng SQL join.

```text
Vector Search
→ Tìm Event/Entity ban đầu
→ SQL join qua Entity chung
→ Tìm thêm Event liên quan
→ Quay lại Chunk gốc
→ LLM trả lời và trích dẫn
```

Điểm mạnh chính của SAG là multi-hop retrieval: tìm thêm các đoạn có quan hệ gián tiếp dù chúng không sử dụng cùng từ ngữ với câu hỏi.

## 7. Mức độ đáp ứng của SAG

Quy ước:

- **P0:** Bắt buộc để chứng minh điểm khác biệt chính.
- **P1:** Quan trọng để hoàn thiện deliverables.
- **P2:** Có thể làm nếu còn thời gian.


| Yêu cầu                         | SAG hiện có | Cần bổ sung                                    | Hướng cải thiện                                                                                                 |
| ------------------------------- | ----------- | ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Tìm kiếm bằng ngôn ngữ tự nhiên | Có          | Cấu hình tiếng Việt                            | **P0 – Nên tái sử dụng.** Không nên viết lại retrieval engine vì SAG đã giải quyết phần này.                    |
| Tìm trên nhiều tài liệu         | Có          | Filter theo nguồn nếu cần                      | **P0 – Nên dùng global search của SAG.** Không nên tách thành nhiều hệ tìm kiếm độc lập.                        |
| Tổng hợp nhiều đoạn/tài liệu    | Có          | Không đáng kể                                  | **P0 – Nên dùng chế độ multi của SAG.** Đây là điểm mạnh để benchmark với standard RAG.                         |
| Trả lời kèm nguồn               | Có          | Bổ sung số hiệu và vị trí điều khoản           | **P0 – Nên giữ citation có sẵn.** Không nên chỉ hiển thị tên file.                                              |
| Knowledge Graph visualization   | Có          | Thêm loại quan hệ văn bản                      | **P2 – Nên tái sử dụng giao diện hiện tại.** Không nên xây lại visualization từ đầu.                            |
| Theo dõi tham chiếu chéo        | Một phần    | Quan hệ `REFERENCES`                           | **P0 – Nên làm.** Không nên chỉ dựa vào semantic similarity vì không bảo đảm tìm đúng điều khoản được chỉ định. |
| Áp dụng phiên bản mới nhất      | Chưa có     | Version metadata và Effective Version Resolver | **P0 – Bắt buộc.** Không giao LLM tự chọn phiên bản vì ngày ban hành không đồng nghĩa với ngày hiệu lực.        |
| Loại bỏ điều khoản bị thay thế  | Chưa có     | Trạng thái ở cấp clause/chunk                  | **P0 – Bắt buộc.** Không đánh dấu cả văn bản hết hiệu lực nếu chỉ một phần bị thay thế.                         |
| Phát hiện quy định mâu thuẫn    | Chưa có     | Conflict Detector                              | **P1 – Nên làm ở mức cảnh báo.** Không cần xây rule engine pháp lý hoàn chỉnh trong MVP.                        |
| Clause Version Timeline         | Chưa có     | Timeline từ dữ liệu phiên bản                  | **P1 – Nên làm.** Không lưu timeline thành nguồn dữ liệu độc lập với `clause_versions`.                         |
| Admin cập nhật tài liệu         | Có cơ bản   | Quản lý phiên bản và quan hệ                   | **P1 – Nên mở rộng dashboard hiện có.** Không nên xây hệ quản lý tài liệu mới từ đầu.                           |
| Benchmark với standard RAG      | Chưa đủ     | Bộ câu hỏi riêng cho nghiệp vụ                 | **P1 – Nên làm.** Không chỉ dùng benchmark chung của SAG vì không phản ánh yêu cầu đề bài.                      |


## 8. Kiến trúc giải pháp

```text
Tài liệu
→ Parser và Clause Extractor
→ Clause/Clause Version Store
→ SAG ingestion: Chunk + Event + Entity
→ Cross-reference và Amendment Extractor
→ SAG retrieval
→ Effective Version Resolver
→ Conflict Detector
→ LLM Answer Generator
→ Câu trả lời kèm citation
```

### 8.1. Trách nhiệm của SAG

- Parse/chunk cơ bản và ingestion.
- Embedding và vector search.
- Event–Entity extraction.
- Multi-hop retrieval.
- Truy xuất chunk gốc.
- Chatbot và citation.
- Knowledge Graph visualization cơ bản.

### 8.2. Thành phần cần bổ sung

1. Clause Extractor.
2. Cross-reference Extractor.
3. Amendment/Supersession Extractor.
4. Clause Version Store.
5. Effective Version Resolver.
6. Conflict Detector.
7. Clause Version Timeline.

## 9. Mô hình dữ liệu

### 9.1. Bảng `clauses`

Lưu danh tính cố định và cấu trúc của điều khoản.

```sql
CREATE TABLE clauses (
    id UUID PRIMARY KEY,
    clause_key VARCHAR(255) NOT NULL UNIQUE,
    original_document_id UUID NOT NULL,
    article_no VARCHAR(50),
    clause_no VARCHAR(50),
    point_no VARCHAR(50),
    parent_clause_id UUID REFERENCES clauses(id),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

### 9.2. Bảng `clause_versions`

Lưu nội dung của điều khoản tại từng giai đoạn hiệu lực.

```sql
CREATE TABLE clause_versions (
    id UUID PRIMARY KEY,
    clause_id UUID NOT NULL REFERENCES clauses(id),
    version_no INTEGER NOT NULL,
    content TEXT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    status VARCHAR(30) NOT NULL,
    change_type VARCHAR(30) NOT NULL DEFAULT 'ORIGINAL',
    created_by_document_id UUID NOT NULL,
    previous_version_id UUID REFERENCES clause_versions(id),
    source_chunk_id VARCHAR(255),
    extraction_confidence DECIMAL(5,4),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (clause_id, version_no),
    CHECK (effective_to IS NULL OR effective_to > effective_from)
);
```

`change_type` hỗ trợ tối thiểu:

```text
ORIGINAL
AMENDED
REPLACED
PARTIALLY_REPLACED
REPEALED
```

`status` hỗ trợ tối thiểu:

```text
PENDING
ACTIVE
SUPERSEDED
REPEALED
INVALID
```

### 9.3. Bảng `clause_relations`

```sql
CREATE TABLE clause_relations (
    id UUID PRIMARY KEY,
    source_clause_version_id UUID NOT NULL REFERENCES clause_versions(id),
    target_clause_id UUID NOT NULL REFERENCES clauses(id),
    relation_type VARCHAR(30) NOT NULL,
    effective_from DATE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

Các quan hệ tối thiểu:

```text
REFERENCES
AMENDS
SUPERSEDES
PARTIALLY_SUPERSEDES
REPEALS
```

## 10. Pipeline tạo Clause Version

### 10.1. Tài liệu gốc

```text
Upload tài liệu
→ Chuẩn hóa nội dung
→ Tách Điều – Khoản – Điểm
→ Tạo clause_key
→ Tạo Clause nếu chưa tồn tại
→ Tạo ClauseVersion số 1
→ Liên kết với SAG chunk
```

Ví dụ Version 1:

```json
{
  "clause_key": "TT10-2024-D8-K2",
  "version_no": 1,
  "content": "Hồ sơ doanh nghiệp được xử lý trong 5 ngày.",
  "effective_from": "2024-01-01",
  "effective_to": null,
  "status": "ACTIVE",
  "change_type": "ORIGINAL"
}
```

### 10.2. Văn bản sửa đổi

Văn bản mới:

```text
Sửa đổi Khoản 2 Điều 8 Thông tư 10/2024 như sau:
“Hồ sơ doanh nghiệp được xử lý trong 3 ngày.”
```

Kết quả trích xuất:

```json
{
  "operation": "AMEND",
  "target_document": "TT10/2024",
  "target_article": "8",
  "target_clause": "2",
  "new_content": "Hồ sơ doanh nghiệp được xử lý trong 3 ngày.",
  "effective_from": "2026-07-01"
}
```

Hệ thống thực hiện trong một transaction:

1. Tìm `clause_key = TT10-2024-D8-K2`.
2. Đặt `effective_to = 2026-07-01` cho Version 1.
3. Chuyển Version 1 sang `SUPERSEDED`.
4. Tạo Version 2 với `effective_from = 2026-07-01`.
5. Ghi quan hệ `AMENDS` hoặc `SUPERSEDES`.

Kết quả:


| Version | Nội dung | `effective_from` | `effective_to` | `status`     |
| ------- | -------- | ---------------- | -------------- | ------------ |
| 1       | 5 ngày   | 2024-01-01       | 2026-07-01     | `SUPERSEDED` |
| 2       | 3 ngày   | 2026-07-01       | NULL           | `ACTIVE`     |


### 10.3. Thay thế một phần

Nếu văn bản chỉ thay Điểm b Khoản 2 Điều 8, hệ thống chỉ tạo phiên bản mới cho:

```text
TT10-2024-D8-K2-B
```

Các Điểm a và c được giữ nguyên. Không đánh dấu toàn bộ Khoản 2 hoặc toàn bộ văn bản là hết hiệu lực.

### 10.4. Thay một cụm từ

Văn bản:

```text
Thay cụm từ “5 ngày” bằng “3 ngày” tại Khoản 2 Điều 8.
```

Kết quả trích xuất:

```json
{
  "operation": "REPLACE_TEXT",
  "target_clause_key": "TT10-2024-D8-K2",
  "old_text": "5 ngày",
  "new_text": "3 ngày",
  "effective_from": "2026-07-01"
}
```

Code thay thế nội dung và tạo Version mới. Nếu `old_text` không xuất hiện hoặc xuất hiện nhiều lần, hệ thống không tự động áp dụng và đánh dấu dữ liệu cần kiểm tra.

## 11. Effective Version Resolver

### 11.1. Quy tắc chọn phiên bản

Với thời điểm tra cứu `as_of_date`, phiên bản hợp lệ phải thỏa mãn:

```text
effective_from <= as_of_date
AND (effective_to IS NULL OR as_of_date < effective_to)
AND status NOT IN ('DRAFT', 'CANCELLED', 'INVALID')
```

SQL:

```sql
SELECT *
FROM clause_versions
WHERE clause_id = :clause_id
  AND effective_from <= :as_of_date
  AND (effective_to IS NULL OR :as_of_date < effective_to)
  AND status NOT IN ('DRAFT', 'CANCELLED', 'INVALID');
```

Không chỉ lọc `status = 'ACTIVE'`, vì phiên bản `SUPERSEDED` vẫn có thể là phiên bản hợp lệ tại một thời điểm trong quá khứ.

### 11.2. Tích hợp với SAG

Giải pháp MVP:

```text
Câu hỏi
→ Xác định as_of_date
→ SAG lấy top 30–50 kết quả
→ Nhóm theo clause_key
→ Effective Version Resolver lọc theo thời gian hiệu lực
→ Rerank kết quả còn lại
→ Gửi top 5–10 bằng chứng cho LLM
```

Nếu các phiên bản cũ chiếm quá nhiều kết quả, hệ thống tìm bổ sung phiên bản hiện hành theo `clause_key` hoặc sử dụng metadata filter ngay trong vector search khi backend hỗ trợ.

### 11.3. Trường hợp bất thường

- Không có phiên bản hiệu lực: thông báo không tìm thấy quy định áp dụng tại thời điểm hỏi.
- Có nhiều phiên bản cùng hiệu lực: trả cảnh báo `VERSION_CONFLICT`, không tự chọn phiên bản có số lớn hơn.
- Văn bản đã ban hành nhưng chưa có hiệu lực: lưu `PENDING` và không chọn trước `effective_from`.

## 12. Cross-reference

Khi văn bản ghi:

```text
Việc xác định hạn mức được thực hiện theo Điều 8 Quy định B.
```

Hệ thống trích xuất:

```json
{
  "source_clause": "A-D3-K2",
  "relation_type": "REFERENCES",
  "target_document": "B",
  "target_article": "8"
}
```

Khi trả lời:

1. SAG tìm clause nguồn.
2. Hệ thống đi theo `REFERENCES` đến clause đích.
3. Effective Version Resolver chọn phiên bản hiệu lực của clause đích.
4. LLM tổng hợp nội dung và trích dẫn cả nguồn trực tiếp lẫn nguồn được dẫn chiếu.

## 13. Conflict Detector

MVP chỉ cần phát hiện và cảnh báo, không cần đưa ra phán quyết pháp lý cuối cùng.

Luồng xử lý:

```text
SAG tìm các clause cùng chủ đề
→ Chuẩn hóa đối tượng, hành động và giá trị
→ LLM so sánh nội dung
→ Trả conflict = true/false, lý do và nguồn
```

Ví dụ đầu ra:

```json
{
  "conflict": true,
  "clause_a": "REG-A-D8-K2",
  "clause_b": "REG-B-D3-K1",
  "reason": "Hai điều khoản quy định thời hạn khác nhau: 5 ngày và 3 ngày."
}
```

Chatbot hiển thị cảnh báo cùng hai nguồn để người dùng kiểm tra.

## 14. Phân chia LLM và code


| Công việc                                    | Giải pháp phù hợp     |
| -------------------------------------------- | --------------------- |
| Tách Điều – Khoản – Điểm theo cấu trúc chuẩn | Regex/parser          |
| Xử lý bố cục phức tạp                        | LLM structured output |
| Trích xuất reference và amendment            | LLM + regex           |
| Trích xuất ngày hiệu lực                     | Regex + LLM           |
| Tạo `clause_key`                             | Code                  |
| Đóng phiên bản cũ                            | SQL/code              |
| Tạo phiên bản mới                            | SQL/code              |
| Chọn phiên bản hiệu lực                      | SQL/code              |
| Phát hiện ứng viên mâu thuẫn                 | SAG retrieval         |
| So sánh nội dung mâu thuẫn                   | LLM structured output |
| Sinh câu trả lời                             | LLM                   |


Nguyên tắc chính:

> LLM đọc, trích xuất và giải thích; code quản lý phiên bản và quyết định bằng chứng nào có hiệu lực.

## 15. Chức năng hệ thống

### 15.1. Chatbot

- Nhận câu hỏi bằng ngôn ngữ tự nhiên.
- Hỗ trợ câu hỏi hiện tại và câu hỏi có thời điểm cụ thể.
- Tổng hợp nội dung từ nhiều tài liệu.
- Chỉ sử dụng phiên bản hiệu lực tại thời điểm hỏi.
- Hiển thị citation đến Điều/Khoản/Điểm và chunk gốc.
- Hiển thị cảnh báo khi có mâu thuẫn hoặc dữ liệu phiên bản bất thường.

### 15.2. Knowledge Graph

- Hiển thị Document, Clause, Event và Entity.
- Hiển thị các quan hệ `REFERENCES`, `AMENDS`, `SUPERSEDES`.
- Cho phép mở nội dung và nguồn gốc của node.

### 15.3. Clause Version Timeline

- Hiển thị các phiên bản theo thời gian.
- Hiển thị ngày bắt đầu và kết thúc hiệu lực.
- Hiển thị trạng thái và tài liệu tạo ra thay đổi.
- Cho phép mở nội dung của từng phiên bản.

### 15.4. Admin Dashboard

- Upload và cập nhật tài liệu.
- Xem cấu trúc Điều – Khoản – Điểm được trích xuất.
- Xem quan hệ tham chiếu và sửa đổi.
- Xem trạng thái xử lý và lỗi dữ liệu phiên bản.

## 16. Benchmark

So sánh hai cấu hình:

1. **Standard RAG:** vector search trên chunk.
2. **Advanced SAG:** SAG multi-hop + clause relations + Effective Version Resolver + Conflict Detector.

Bộ câu hỏi benchmark gồm bốn nhóm:


| Nhóm                 | Ví dụ                                           |
| -------------------- | ----------------------------------------------- |
| Cross-reference      | Điều khoản được dẫn chiếu quy định nội dung gì? |
| Amendment            | Quy định hiện hành sau sửa đổi là gì?           |
| Partial supersession | Những nội dung nào vẫn còn hiệu lực?            |
| Conflict             | Hai quy định có nội dung không nhất quán không? |


Chỉ số đánh giá:

- Retrieval Recall@K.
- Citation accuracy.
- Effective-version accuracy.
- Superseded-clause exclusion accuracy.
- Conflict detection Precision/Recall/F1.
- Answer correctness do chuyên gia hoặc bộ đáp án chuẩn đánh giá.

## 17. Acceptance Criteria chính

### AC-01: Trả lời có citation

Mọi câu trả lời dựa trên tài liệu phải hiển thị ít nhất một citation có tên văn bản và vị trí điều khoản.

### AC-02: Theo dõi tham chiếu

Khi clause A dẫn chiếu clause B, hệ thống phải lấy được phiên bản hiệu lực của clause B và đưa nguồn B vào bằng chứng trả lời.

### AC-03: Chọn đúng phiên bản

Với một `as_of_date`, hệ thống chỉ đưa vào LLM phiên bản thỏa mãn khoảng hiệu lực tương ứng.

### AC-04: Không dùng phiên bản bị thay thế

Khi một Điểm bị thay thế, nội dung phiên bản cũ của Điểm đó không được xuất hiện trong câu trả lời hiện tại; các Điểm không bị thay thế vẫn được sử dụng.

### AC-05: Cảnh báo mâu thuẫn

Khi hai clause cùng phạm vi quy định các giá trị khác nhau, hệ thống phải hiển thị cảnh báo và trích dẫn cả hai nguồn.

### AC-06: Timeline

Người dùng có thể xem thứ tự phiên bản, thời gian hiệu lực, trạng thái và văn bản sửa đổi của một clause.

### AC-07: Benchmark

Báo cáo benchmark phải so sánh standard RAG và giải pháp SAG mở rộng trên cùng dữ liệu và cùng bộ câu hỏi.

## 18. Thứ tự triển khai

### P0 – Bắt buộc

1. Tích hợp SAG ingestion, retrieval và citation.
2. Clause Extractor và `clause_key`.
3. Cross-reference extraction.
4. Bảng `clauses`, `clause_versions`, `clause_relations`.
5. Effective Version Resolver.
6. Xử lý supersession ở cấp clause.

### P1 – Hoàn thiện deliverables

1. Conflict Detector ở mức cảnh báo.
2. Clause Version Timeline.
3. Mở rộng Admin Dashboard.
4. Benchmark với standard RAG.

### P2 – Hoàn thiện trình diễn

1. Tùy chỉnh Knowledge Graph theo loại quan hệ.
2. Bộ lọc và màu sắc cho graph/timeline.
3. Cải thiện trải nghiệm chatbot và citation.

## 19. Kết luận

SAG phù hợp làm retrieval foundation vì đã cung cấp multi-hop retrieval, Event–Entity indexing, citation, API, chatbot và graph visualization. Để đáp ứng đúng điểm khác biệt của đề bài, cần bổ sung một lớp nhỏ nhưng quyết định gồm:

```text
Clause metadata
+ REFERENCES / AMENDS / SUPERSEDES relations
+ Effective Version Resolver
+ Conflict Detector
```

SAG chịu trách nhiệm tìm đủ bằng chứng liên quan. Clause Versioning Layer quyết định bằng chứng nào có hiệu lực. LLM chỉ nhận các bằng chứng hợp lệ để tổng hợp và giải thích câu trả lời.