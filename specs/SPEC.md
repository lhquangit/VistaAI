# Spec: VistaAI — Advanced RAG Knowledge Base for Banking (VAIC 2026)

> Lớp **Clause Versioning** đặt trên nền **SAG** để chatbot tra cứu tài liệu ngân hàng
> chỉ trả lời bằng **phiên bản có hiệu lực**, đi theo **tham chiếu chéo**, và **cảnh báo mâu thuẫn**.
> Nguồn sự thật gốc: `TOPIC.md`. Đây là spec thi hành cho bản dự thi **3 ngày**.
>
> **Repo:** https://github.com/rablyubvi/VistaAI.git (hiện rỗng → `git init` + push cấu trúc). Nhóm **3 người**.

---

## 1. Objective

**Xây gì:** Một lớp mỏng nhưng quyết định trên SAG gồm `Clause metadata + REFERENCES/AMENDS/SUPERSEDES relations + Effective Version Resolver + Conflict Detector`, để chứng minh SAG-mở-rộng vượt standard RAG trên nghiệp vụ tài liệu ngân hàng có phiên bản.

**Vì sao:** RAG thường tìm chunk theo tương đồng ngữ nghĩa → dễ trả về bản cũ đã hết hiệu lực hoặc bỏ sót điều khoản được dẫn chiếu. Đề bài chấm đúng vào chỗ này.

**User:** Nhóm nhỏ dự thi VAIC 2026; người xem cuối là ban giám khảo.

**Thành công trông như thế nào (ngang hàng, ưu tiên #1 là benchmark):**
1. **Benchmark thắng rõ rệt** standard RAG trên *cùng data + cùng câu hỏi* (đặc biệt Effective-version accuracy & Superseded-exclusion).
2. **Demo chạy được**: chatbot trả lời kèm citation + **graph** hiển thị đúng chuỗi version/tham chiếu/mâu thuẫn của chính các case benchmark.

**Nguyên tắc vàng (bất biến):**
> LLM đọc, trích xuất, giải thích. **Code** quản version và quyết định bằng chứng nào có hiệu lực. LLM chỉ nhận bằng chứng đã được lọc.

**Chiến lược cốt lõi — "Hero dataset kép":** Một bộ dữ liệu duy nhất vừa là câu hỏi benchmark (4 nhóm) vừa là thứ hiện lên graph. Số (benchmark) và hình (graph) chứng minh *cùng một điều*.

---

## 2. Tech Stack

| Lớp | Lựa chọn | Ghi chú |
|---|---|---|
| Retrieval foundation | **SAG** (Zleap-AI) qua Docker compose | Next.js 15 web + FastAPI. Dùng chế độ `multi` (entity + rerank). |
| Python engine | **`zleap-sag`** (`DataEngine`) | Ingest/extract/search theo chương trình, không cần UI. |
| DB dùng chung | **PostgreSQL 16 + pgvector** | SAG production DB; bảng clause nằm cùng Postgres này. |
| Clause layer | **FastAPI (Python 3.11)** service riêng | Không sửa lõi SAG; gọi qua `DataEngine`/REST. |
| LLM | **Claude** (`claude-sonnet-5` mặc định, `claude-opus-4-8` khi cần) qua Anthropic SDK, **structured output bằng tool-use** | Extraction, answer, conflict compare. |
| Demo UI (chatbot + upload + graph/timeline) | **React + Vite + cytoscape.js** (trang độc lập) | Gọi API của clause_layer. **Chatbot dùng `/ask` của mình** (không dùng chatbot SAG). **Upload dùng `POST /ingest` của mình** chạy SAG ingest + clause pipeline (không dùng upload SAG vì nó không điền bảng clause). Không đụng frontend SAG. |
| Benchmark | Script Python + `pandas` | Sinh báo cáo CSV/Markdown. |

**Ngôn ngữ:** tài liệu tiếng Việt → cấu hình prompt tiếng Việt cho extraction/answer; parse PDF/Word bằng MarkItDown (mặc định của SAG).

---

## 3. Commands

```bash
# --- SAG foundation ---
cd SAG && docker compose up -d --build          # Postgres+pgvector, api :8000, web :3000

# --- Clause layer service ---
cd clause_layer
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
uvicorn clause_layer.main:app --reload --port 8100

# --- Ingest hero dataset (clause extraction + versioning) ---
python -m clause_layer.ingest --dir data/hero            # tách Điều-Khoản-Điểm, tạo clause_versions

# --- Benchmark: standard RAG vs SAG-extended ---
python -m benchmark.run --config both --questions benchmark/questions.yaml --out reports/

# --- Demo UI ---
cd ui && npm install && npm run dev                       # graph + timeline :5173

# --- Tests ---
cd clause_layer && pytest -q                              # unit + integration lớp clause
```

---

## 4. Project Structure

```
vaic-2026/
├── TOPIC.md                     # đề bài (nguồn sự thật)
├── specs/SPEC.md                # tài liệu này
├── tasks/plan.md                # kế hoạch 3 ngày
├── tasks/todo.md                # danh sách task
├── SAG/                         # clone SAG (submodule/thư mục), chạy nguyên bản
├── clause_layer/                # service FastAPI của chúng ta
│   ├── clause_layer/
│   │   ├── main.py              # API: /ask, /ingest, /clauses, /timeline, /graph
│   │   ├── db.py                # kết nối Postgres, migrations
│   │   ├── models.py            # clauses / clause_versions / clause_relations
│   │   ├── extract/             # Clause + Reference + Amendment extractor (LLM + regex)
│   │   ├── versioning.py        # đóng/mở version trong transaction
│   │   ├── resolver.py          # Effective Version Resolver (SQL thuần)
│   │   ├── conflict.py          # Conflict Detector (LLM compare)
│   │   └── answer.py            # ghép bằng chứng đã lọc → Claude sinh câu trả lời + citation
│   ├── migrations/              # SQL DDL (bảng TOPIC.md §9)
│   └── tests/
├── data/hero/                   # 4-6 văn bản mẫu có versioning/reference/conflict
├── benchmark/
│   ├── questions.yaml           # ~24-40 câu, 4 nhóm, có gold answer
│   ├── run.py                   # chạy 2 cấu hình, tính metric
│   └── reports/                 # kết quả
└── ui/                          # React graph + timeline demo
```

---

## 5. Code Style

Python: type hints bắt buộc, hàm nhỏ, quyết định version = **SQL/code**, không giao LLM.

```python
# resolver.py — chọn phiên bản hiệu lực, thuần SQL, deterministic
def resolve_effective(conn, clause_id: str, as_of: date) -> ClauseVersion | None:
    row = conn.execute(
        """
        SELECT * FROM clause_versions
        WHERE clause_id = %s
          AND effective_from <= %s
          AND (effective_to IS NULL OR %s < effective_to)
          AND status NOT IN ('PENDING', 'INVALID', 'CANCELLED')
        ORDER BY version_no DESC
        """,
        (clause_id, as_of, as_of),
    ).fetchall()
    if len(row) > 1:
        raise VersionConflict(clause_id, as_of)   # KHÔNG tự chọn version cao hơn
    return ClauseVersion(**row[0]) if row else None
```

LLM chỉ dùng cho đọc/trích, luôn **structured output qua tool-use** (không parse free-text):

```python
# extract/amendment.py — LLM trả JSON theo schema, code mới ghi DB
op = llm_extract(chunk, tool=AMENDMENT_TOOL)   # {operation, target_clause_key, new_content, effective_from}
apply_amendment(conn, op)                       # transaction: đóng version cũ, tạo version mới
```

Quy ước: `clause_key` sinh bằng code (`TT10-2024-D8-K2-B`); mọi thao tác version chạy trong **một transaction**.

---

## 6. Testing Strategy

- **Framework:** `pytest`. Test đặt tại `clause_layer/tests/`.
- **Ưu tiên đúng đắn của lõi quyết định** (đây là chỗ ăn điểm, phải xanh 100%):
  - `resolver`: chọn đúng version theo `as_of_date`, gồm case quá khứ (SUPERSEDED vẫn hợp lệ), PENDING, VERSION_CONFLICT.
  - `versioning`: AMEND đóng version cũ + mở version mới; PARTIALLY_REPLACED chỉ đụng đúng điểm b, giữ a/c.
  - `resolver` loại superseded khỏi bằng chứng (AC-04).
- **Integration:** ingest hero dataset → hỏi 1 câu mỗi nhóm → assert bằng chứng đúng phiên bản.
- **Không** yêu cầu coverage cao cho UI/graph (demo-grade). Lõi versioning/resolver: mục tiêu ~90%.
- Test extractor bằng **golden fixtures** (input văn bản → JSON kỳ vọng), không gọi LLM thật trong CI (mock).

---

## 7. Boundaries

**Always do**
- Mọi thao tác đổi version → chạy trong transaction; chạy `pytest` trước khi merge.
- Bằng chứng gửi LLM **đã qua** Effective Version Resolver.
- Trả lời luôn kèm citation (tên văn bản + vị trí Điều/Khoản/Điểm) — AC-01.

**Ask first**
- Đổi schema 3 bảng (`clauses`/`clause_versions`/`clause_relations`) khỏi TOPIC.md §9.
- Thêm dependency nặng ngoài stack §2.
- Sửa lõi retrieval / frontend của SAG (mặc định: KHÔNG).

**Never do**
- Giao LLM tự chọn phiên bản hiệu lực (ngày ban hành ≠ ngày hiệu lực).
- Đánh dấu cả văn bản hết hiệu lực khi chỉ một điểm bị thay thế.
- Tự đưa phán quyết pháp lý khi hai quy định mâu thuẫn (chỉ cảnh báo).
- Commit secrets/API key. **`ANTHROPIC_API_KEY` để trong `.env`; `.env` phải nằm trong `.gitignore`.**

---

## 8. Kiến trúc tích hợp (điểm nối SAG ↔ Clause Layer)

```text
Ingest:  Văn bản → SAG ingest (chunk+event+entity)  ─┐
                → Clause Extractor (LLM+regex) ──────┤→ Postgres chung
                → Reference/Amendment Extractor ─────┘   (clauses, clause_versions, clause_relations)

Query:   Câu hỏi + as_of_date
   → SAG retrieval (multi) lấy top 30-50 chunk  (mỗi chunk có source_chunk_id)
   → map chunk → clause_key  → nhóm theo clause
   → Effective Version Resolver lọc theo hiệu lực  ← điểm khác biệt cốt lõi
   → đi theo REFERENCES lấy clause đích (resolve tiếp)
   → Conflict Detector trên các clause cùng chủ đề
   → rerank → top 5-10 bằng chứng hợp lệ → Claude sinh câu trả lời + citation + cảnh báo
```

**Standard-RAG baseline (để benchmark):** đúng SAG `vector` mode thô, KHÔNG resolver, KHÔNG reference-following → sẽ trả bản cũ.

---

## 9. Success Criteria (testable — ánh xạ AC của TOPIC.md §17)

| ID | Điều kiện đạt | Cách đo |
|---|---|---|
| AC-01 | Mọi câu trả lời có ≥1 citation (tên văn bản + vị trí điều khoản) | Assert trong integration test + demo |
| AC-02 | A dẫn chiếu B → lấy đúng phiên bản hiệu lực của B, đưa B vào bằng chứng | Test cross-reference case |
| AC-03 | Với `as_of_date`, chỉ phiên bản đúng khoảng hiệu lực vào LLM | Unit test resolver (nhiều mốc thời gian) |
| AC-04 | Điểm bị thay thế → nội dung cũ KHÔNG xuất hiện; điểm a/c vẫn dùng | Test partial supersession |
| AC-05 | Hai clause cùng phạm vi giá trị khác nhau → cảnh báo + trích cả hai | Test conflict + demo |
| AC-06 | Timeline hiển thị thứ tự version, hiệu lực, trạng thái, văn bản gây thay đổi | Kiểm tra UI trên hero clause |
| AC-07 | Báo cáo benchmark so standard RAG vs SAG-extended trên cùng data/câu hỏi | `reports/benchmark.md` |

**Chỉ số benchmark (TOPIC.md §16):** Retrieval Recall@K, Citation accuracy, **Effective-version accuracy**, **Superseded-exclusion accuracy**, Conflict P/R/F1, Answer correctness. → Mục tiêu: SAG-extended thắng ở ≥5/6 chỉ số, thắng *áp đảo* ở effective-version & superseded-exclusion.

---

## 10. Decisions (đã chốt)

1. **Nhân sự:** nhóm **3 người** → giữ 3 track song song A/B/C như `plan.md`.
2. **Claude:** dùng **Anthropic SDK trực tiếp**, `ANTHROPIC_API_KEY` trong `.env` (không commit).
3. **Graph demo:** **trang React độc lập** (cytoscape) đọc bảng clause — KHÔNG sửa frontend SAG.
4. **Deliverables:** **repo GitHub (VistaAI)** + **báo cáo benchmark** + **slide (làm cuối cùng)**. Video demo: nice-to-have, không bắt buộc.
