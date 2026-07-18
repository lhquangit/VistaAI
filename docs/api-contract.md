# API Contract — clause_layer ↔ Track C (UI + Benchmark)

> Nguồn sự thật cho giao tiếp giữa **clause_layer** (B implement) và **Track C** (UI + benchmark tiêu thụ).
> Track C định nghĩa shape này; B implement cho khớp. **Mọi thay đổi phải sửa file này TRƯỚC.**
> Base URL clause_layer: `http://localhost:8100`

## Quyết định benchmark: **Cách A** (đã chốt)

Standard-RAG baseline chạy **cùng endpoint `/ask`**, phân biệt bằng tham số `mode`:
- `mode: "standard"` → SAG `vector` thô, **tắt** Effective Version Resolver + reference-following + conflict. Sẽ trả cả bản cũ/đã hết hiệu lực.
- `mode: "extended"` → multi-hop + resolver + reference-following + conflict (giải pháp của mình).

**Cả hai mode dùng CHUNG một bộ sinh answer (prompt + model giống hệt).** Chỉ khác lớp retrieval/versioning → benchmark cô lập đúng một biến, so sánh công bằng. Track C **không** gọi thẳng SAG; luôn đi qua `/ask`.

---

## 1. `POST /ask`

**Request**
```jsonc
{
  "question": "Hồ sơ doanh nghiệp được xử lý trong bao nhiêu ngày?",
  "as_of_date": "2026-07-17",          // thời điểm tra cứu; mặc định = hôm nay nếu bỏ trống
  "mode": "extended"                    // "standard" | "extended"
}
```

**Response**
```jsonc
{
  "answer": "Hồ sơ doanh nghiệp được xử lý trong 3 ngày.",
  "citations": [
    {
      "document": "TT10/2024",
      "clause_key": "TT10-2024-D8-K2",
      "article_no": "8", "clause_no": "2", "point_no": null,
      "version_no": 2,
      "chunk_id": "sag-chunk-abc123"    // truy nguồn về chunk gốc của SAG
    }
  ],
  "warnings": [
    { "type": "CONFLICT",               // CONFLICT | VERSION_CONFLICT | NO_EFFECTIVE_VERSION | DATA_NEEDS_REVIEW
      "clause_a": "REG-A-D8-K2",
      "clause_b": "REG-B-D3-K1",
      "reason": "Hai điều khoản quy định thời hạn khác nhau: 5 ngày và 3 ngày." }
  ],
  "evidence": [                          // bằng chứng ĐÃ qua resolver (mode=extended) — benchmark chấm ở đây
    {
      "clause_key": "TT10-2024-D8-K2",
      "version_no": 2,
      "content": "Hồ sơ doanh nghiệp được xử lý trong 3 ngày.",
      "effective_from": "2026-07-01",
      "effective_to": null,
      "status": "ACTIVE"
    }
  ],
  "mode": "extended"                     // echo lại để log/benchmark
}
```

**Ghi chú cho benchmark:**
- `mode=standard`: `evidence` có thể chứa version cũ (SUPERSEDED) → dùng để đo *superseded-exclusion* thua ở baseline.
- `warnings` chỉ xuất hiện ở `mode=extended`.
- `citations` luôn có ≥1 phần tử nếu câu trả lời dựa trên tài liệu (AC-01).

## 2. `GET /clauses`

Liệt kê clause + version (cho trang list của UI).
```jsonc
// GET /clauses?document=TT10/2024   (filter optional)
[
  {
    "clause_key": "TT10-2024-D8-K2",
    "document": "TT10/2024",
    "article_no": "8", "clause_no": "2", "point_no": null,
    "versions": [
      { "version_no": 1, "status": "SUPERSEDED", "effective_from": "2024-01-01", "effective_to": "2026-07-01" },
      { "version_no": 2, "status": "ACTIVE",     "effective_from": "2026-07-01", "effective_to": null }
    ]
  }
]
```

## 3. `GET /graph`

Dữ liệu cho cytoscape (Graph view — C4).
```jsonc
// GET /graph?clause_key=TT10-2024-D8-K2  (optional: khoanh vùng quanh 1 clause)
{
  "nodes": [
    { "id": "doc:TT10/2024",            "type": "Document", "label": "TT10/2024" },
    { "id": "clause:TT10-2024-D8-K2",   "type": "Clause",   "label": "Điều 8 Khoản 2" },
    { "id": "ver:TT10-2024-D8-K2#1",    "type": "Version",  "label": "v1", "status": "SUPERSEDED" },
    { "id": "ver:TT10-2024-D8-K2#2",    "type": "Version",  "label": "v2", "status": "ACTIVE" }
  ],
  "edges": [
    { "source": "ver:...#2", "target": "ver:...#1", "type": "SUPERSEDES" },
    { "source": "clause:A-D3-K2", "target": "clause:TT10-2024-D8-K2", "type": "REFERENCES" }
    // type: REFERENCES | AMENDS | SUPERSEDES | PARTIALLY_SUPERSEDES | REPEALS
  ]
}
```

## 3b. `POST /ingest` — nạp tài liệu (Admin/Upload)

Chạy **cả** SAG ingest **và** Clause Extractor + versioning (KHÔNG chỉ SAG). Trả về cấu trúc đã tách + thao tác phát hiện + lỗi dữ liệu (khớp `§15.4`).

**Request** (multipart hoặc JSON khi mock)
```jsonc
{
  "document_code": "TT sửa đổi/2026",
  "effective_from": "2026-07-01",      // ngày hiệu lực tài liệu (optional)
  "filename": "tt-sua-doi-2026.pdf"     // multipart: field `file`
}
```

**Response**
```jsonc
{
  "document_code": "TT sửa đổi/2026",
  "status": "DONE",                     // DONE | PROCESSING | ERROR
  "clauses_extracted": [
    { "clause_key": "TT10-2024-D8-K2", "article_no": "8", "clause_no": "2", "point_no": null,
      "content": "Hồ sơ doanh nghiệp được xử lý trong 3 ngày.", "status": "ACTIVE" }
  ],
  "operations": [                        // thao tác sửa đổi/tham chiếu phát hiện (extraction-contract.md)
    { "operation": "AMEND", "target_clause_key": "TT10-2024-D8-K2", "effective_from": "2026-07-01" }
  ],
  "issues": [                            // hàng cần kiểm tra (0..n)
    { "clause_key": "TT10-2024-D8-K5", "type": "DATA_NEEDS_REVIEW", "detail": "old_text xuất hiện 2 lần." }
  ]
}
```

## 4. `GET /timeline/{clause_key}`

Dữ liệu cho Timeline view (C5).
```jsonc
// GET /timeline/TT10-2024-D8-K2
[
  { "version_no": 1, "content": "... 5 ngày.", "effective_from": "2024-01-01",
    "effective_to": "2026-07-01", "status": "SUPERSEDED", "created_by_document": "TT10/2024" },
  { "version_no": 2, "content": "... 3 ngày.", "effective_from": "2026-07-01",
    "effective_to": null, "status": "ACTIVE", "created_by_document": "TT-sua-doi/2026" }
]
```

---

## Mock files (Track C dùng khi chưa có API thật)
`ui/src/mocks/ask.json`, `clauses.json`, `graph.json`, `timeline.json` — nội dung khớp đúng shape trên.
Cờ `USE_MOCK` trong `ui/src/api.ts`; benchmark có `--mock` để đọc `benchmark/mocks/`.

## Trạng thái duyệt
- [ ] B xác nhận sẽ implement đúng shape này (đặc biệt `mode` trên `/ask`).
