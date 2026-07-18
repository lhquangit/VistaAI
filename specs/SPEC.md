# Spec: VistaAI — Compliance Gap Detection for Banking (VAIC 2026)

> **Lõi sản phẩm (trục v2):** khi có **quy định pháp luật mới**, hệ thống đối chiếu với **kho tài liệu nội bộ SHB**
> (`raw_data`) và chỉ ra **các điểm lệch** (mâu thuẫn / thiếu sót / tham chiếu lỗi thời), kèm trích dẫn hai phía.
> Nền tảng tái dùng: **SAG** retrieval + **Clause Versioning Layer** đã dựng.
> Nguồn sự thật gốc: `TOPIC.md` (bối cảnh) + mục §0 dưới đây (trục hiện hành). Bản dự thi **3 ngày**, nhóm **3 người**.
>
> **Repo:** https://github.com/rablyubvi/VistaAI.git · **Dữ liệu thật:** `raw_data/` (3 tài liệu nội bộ SHB).

---

## 0. Định hướng v2 — Compliance Gap Detection (TRỤC HIỆN HÀNH)

> Mục này **thay thế điểm nhấn** của các mục dưới. Chatbot/versioning **không bị bỏ** — chúng trở thành *thành phần tái dùng* phục vụ mục tiêu mới: **phát hiện điểm lệch tuân thủ**.

### 0.1 Bài toán
Bộ phận tuân thủ SHB, mỗi khi có **nghị định/thông tư mới**, phải rà tay toàn bộ quy định nội bộ để tìm chỗ **mâu thuẫn / chưa cập nhật / thiếu**. Việc này tốn công và dễ sót. Hệ thống tự động chỉ ra các **điểm lệch** đó.

### 0.2 Luồng chính — quy trình khép kín 3 bước
```text
[1] PHÁT HIỆN
Nạp THÔNG TƯ MỚI (input lúc chạy)
→ Parse + Clause Extractor  (tái dùng) → clause của thông tư mới
→ với mỗi clause mới:
     Chuẩn hoá "đối tượng – hành động – giá trị" (ngưỡng/thời hạn/điều kiện)
     → SAG retrieval tìm clause NỘI BỘ cùng chủ đề trong raw_data  (tái dùng)
     → Effective Version Resolver lấy bản nội bộ ĐANG hiệu lực     (tái dùng)
     → Gap Classifier (LLM structured) so sánh & phân loại
→ Mỗi điểm lệch có gap_id ổn định = (new_reg_clause_key ↔ internal_clause_key)

[2] ĐỀ XUẤT SỬA
→ Remediation Generator (LLM) viết lại VĂN BẢN ĐIỀU KHOẢN nội bộ cho khớp thông tư
→ Hiển thị điểm lệch + đề xuất TRÊN GRAPH (màn chính) — cạnh GAP nối 2 clause

[3] KIỂM TRA LẠI (khép kín)
User dựa đề xuất → tạo BẢN TÀI LIỆU MỚI → upload
→ POST /recheck: chạy lại gap detection, ĐỐI CHIẾU với danh sách lệch cũ theo gap_id
→ Cập nhật trạng thái từng điểm: RESOLVED (không còn) | OPEN (vẫn còn) | NEW (phát sinh mới)
→ Graph cập nhật màu theo trạng thái
```
**Không dùng chatbot** (ngoài phạm vi v2).

### 0.3 Ba loại điểm lệch (ưu tiên giảm dần)
| Loại | Ý nghĩa | Ví dụ |
|---|---|---|
| **CONTRADICTION** (ưu tiên #1) | Nội bộ ghi giá trị/điều kiện **khác** luật mới | Nội bộ: kỳ hạn tối thiểu 1 tháng · Luật mới: 2 tuần |
| **MISSING** | Luật mới **yêu cầu** điều nội bộ **chưa có** | Luật mới bắt buộc xác thực 2 lớp; nội bộ không đề cập |
| **STALE_REF** | Nội bộ **dẫn chiếu** văn bản cũ mà luật mới đã sửa/thay | Nội bộ viện dẫn TT cũ đã bị thay |

### 0.4 Mô hình dữ liệu điểm lệch (`gap`)
Kết quả phân tích (lưu để theo dõi trạng thái qua các lần upload):
```jsonc
{
  "gap_id": "ND-XX-2026-D5-K2::SHB-TKTT-D3-K1",  // danh tính ổn định = cặp clause thông-tư ↔ nội-bộ
  "gap_type": "CONTRADICTION",           // CONTRADICTION | MISSING | STALE_REF
  "severity": "HIGH",                     // HIGH | MEDIUM | LOW
  "status": "OPEN",                       // OPEN | RESOLVED | NEW  (cập nhật qua /recheck)
  "new_reg_clause_key": "ND-XX-2026-D5-K2",
  "internal_clause_key": "SHB-TKTT-D3-K1",   // null nếu MISSING
  "new_value": "kỳ hạn tối thiểu 2 tuần",
  "internal_value": "kỳ hạn tối thiểu 1 tháng",
  "reason": "Nội bộ quy định kỳ hạn dài hơn mức luật mới cho phép.",
  "remediation_text": "Điều 3.1: Kỳ hạn gửi tối thiểu là 02 (hai) tuần kể từ ngày gửi.",  // văn bản điều khoản sửa sẵn
  "citations": [ /* trích dẫn 2 phía: điều khoản nội bộ + điều khoản thông tư */ ]
}
```

### 0.5 Tái dùng vs Đổi (bản đồ chuyển trục)
| Thành phần | Trạng thái ở trục v2 |
|---|---|
| SAG retrieval, Clause Extractor, `clause_key`, cross-reference | **Tái dùng nguyên** |
| `clause_versions` + Effective Version Resolver | **Tái dùng** — chọn bản nội bộ đang hiệu lực để so sánh |
| **Conflict Detector** | **Nâng cấp → Gap Classifier** (nội bộ ↔ luật mới, 3 loại + severity) |
| **Remediation Generator** | **MỚI** — LLM viết lại văn bản điều khoản nội bộ cho khớp thông tư (đề xuất sửa sẵn) |
| **Gap status tracking + /recheck** | **MỚI** — theo dõi OPEN/RESOLVED/NEW từng `gap_id` qua các lần upload |
| **Knowledge Graph** | **MÀN CHÍNH** — hiện cạnh **GAP** giữa clause nội bộ ↔ clause thông tư, màu theo loại/severity/**trạng thái** |
| **Chatbot** | **BỎ** (ngoài phạm vi v2) |
| **Benchmark** | **Đổi** — đo **Gap detection Precision/Recall/F1** (xem §0.6), giữ retrieval-recall làm phụ trợ |
| **UI màn chính** | **Đổi → Gap Graph** (nạp thông tư mới → điểm lệch + đề xuất trên graph; upload bản sửa → trạng thái cập nhật) |
| `raw_data/` (3 PDF SHB thật) | **Kho nội bộ ingest sẵn** — thay cho "hero dataset" tự chế ở trục cũ |

### 0.6 Thành công (đo được)
- **Gap detection Precision/Recall/F1** trên bộ test: cho 1 quy định mới + `raw_data`, chuyên gia gắn nhãn các điểm lệch đúng → so với hệ thống.
- Mỗi điểm lệch **truy được** về clause nội bộ ↔ clause luật mới với trích dẫn kiểm chứng.
- So sánh **baseline** (RAG thuần: chỉ tìm đoạn gần nghĩa) vs **Gap Detector** — baseline bỏ sót/nhận nhầm mâu thuẫn về giá trị.
- Demo chạy trên **dữ liệu SHB thật** trong `raw_data`.

### 0.7 Acceptance mới (bổ sung cho §17)
- **AC-G1:** Nạp 1 thông tư mới → trả danh sách điểm lệch, mỗi điểm có `gap_id` + `gap_type` + `severity` + trích dẫn 2 phía.
- **AC-G2:** Điểm lệch loại CONTRADICTION nêu rõ **giá trị nội bộ vs giá trị thông tư**.
- **AC-G3:** So sánh chỉ dùng **bản nội bộ đang hiệu lực** (qua Effective Version Resolver), không dùng bản đã bị thay.
- **AC-G4:** Báo cáo benchmark có **Precision/Recall/F1** phát hiện điểm lệch vs baseline RAG.
- **AC-G5:** Mỗi điểm lệch có **`remediation_text`** — văn bản điều khoản nội bộ được viết lại cho khớp thông tư.
- **AC-G6:** Sau khi upload bản đã sửa, `/recheck` cập nhật đúng **trạng thái** từng `gap_id`: RESOLVED nếu hết lệch, OPEN nếu còn, NEW nếu phát sinh; graph phản ánh trạng thái.
- **AC-G7:** Điểm lệch hiển thị **trên graph** (cạnh GAP nối clause thông-tư ↔ clause nội-bộ), không chỉ dạng bảng.

### 0.8 Out of scope (v2)
Tự động **tạo/ban hành bản chính thức** (user tự tạo từ đề xuất) · **chatbot** · phán quyết pháp lý cuối cùng · bảo đảm mọi định dạng phi chuẩn · hệ quản trị tuân thủ đầy đủ.

### 0.10 Quyết định kỹ thuật đã chốt (Gap Detection)

- **QĐ-1 — Cấp version = ĐIỀU KHOẢN.** Upload bản nội bộ đã sửa → tái ingest → mỗi clause đổi nội dung tạo `ClauseVersion` mới (`version_no+1`, `previous_version_id`). Tái dùng `clause_versions` + Effective Version Resolver + Timeline. "Đã sửa chưa" = bản hiệu lực hiện tại của `internal_clause_key` còn chọi thông tư không. **Không** lưu blob cả tài liệu.
- **QĐ-2 — Thiên hướng = PRECISION-FIRST.** Chỉ chốt gap khi giá trị/điều kiện trên "provision frame" thực sự xung đột; mơ hồ → đánh dấu `NEEDS_REVIEW` (candidate), không phải gap cứng. Ưu tiên ít báo nhầm hơn ít bỏ sót.
- **Pipeline lõi** (LLM trích, code quyết định): ① SAG `multi` sinh ứng viên clause nội-bộ cho mỗi clause thông-tư → ② LLM bóc "provision frame" `{đối_tượng, nghĩa_vụ, loại_ràng_buộc, giá_trị, đơn_vị, chiều}` → ③ code so frame → phân loại CONTRADICTION/MISSING/STALE_REF → ④ severity bằng **bảng luật** (không LLM). Gắn task **G1**.

### 0.9 Cơ chế chunking — Clause-aligned (đã chốt)

**Nguyên tắc: 1 chunk = 1 đơn vị điều khoản nhỏ nhất có nội dung độc lập = 1 `clause_key`.** KHÔNG dùng fixed-size (cắt ngang clause sẽ phá mapping/versioning/citation).

- **Cấp chunk = hỗn hợp:** mặc định **cấp Khoản**; tự động xuống **cấp Điểm** khi Điểm có nội dung độc lập hoặc là mục tiêu bị sửa đổi (cần cho "thay thế một phần"). Điều không có Khoản → cả Điều là 1 chunk.
- **Nhúng kèm đường dẫn cha** (contextual prefix): text đem embed gồm tiền tố `[Điều …] > [Khoản …] > <nội dung>` để một Điểm lẻ vẫn đủ ngữ cảnh.
- **`source_chunk_id ↔ clause_key` map 1-1** → gap detection, versioning, citation, thay-thế-một-phần đều chạy đúng.
- **Retrieve nhỏ, sinh câu trả lời kèm khối cha** (parent-expansion): truy xuất cấp Khoản/Điểm; khi sinh answer/đề xuất sửa thì kèm Điều cha. Không cần overlap sliding-window.

**Hướng tích hợp SAG = (B) — Clause Extractor điều khiển chunking.** ✅ **Đã verify khả thi, KHÔNG cần sửa lõi SAG:**

Cơ chế (đọc từ `SAG/apps/api/sag_api`): chunking do `DocumentLoader` (zleap.sag) lo, điều khiển bằng 2 cấu hình `core/config.py` + `settings_service` (runtime):
- **`document_chunk_mode = "heading_strict"`** (mặc định `"standard"`) → SAG cắt chunk **nghiêm theo heading**.
- **`document_chunk_max_tokens`** (mặc định 1000) → trần token mỗi chunk.

→ **Cách làm:** Clause Extractor xuất tài liệu thành **Markdown mà mỗi Điều/Khoản/Điểm là một heading**; đặt `chunk_mode=heading_strict` → SAG chunk **trùng khít ranh giới clause**. SAG sẵn có `Article` + `SourceChunk.article_id` + `list_chunk_headings` (heading-aware), khớp phân cấp clause.

> **Lưu ý biên:** một Khoản quá dài vượt `max_tokens` sẽ bị SAG tách tiếp thành nhiều sub-chunk cùng một clause_key → cần gộp lại khi map (hoặc nâng `max_tokens`). Điều khoản pháp lý thường ngắn nên hiếm gặp. Gắn vào **G5**.

---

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
| SAG store | **SQLite + LanceDB** (default của SAG) | Đường Postgres của SAG thiếu init schema engine (`source_config` không tồn tại) → dùng default cho nhanh. |
| Clause layer DB | **PostgreSQL riêng** (bảng `clauses/clause_versions/clause_relations/gaps`) | KHÔNG chung DB với SAG. Tích hợp với SAG **qua API** (`/search` + `source_chunk_id`), không qua DB. |
| Clause layer | **FastAPI (Python 3.11)** service riêng | Không sửa lõi SAG; gọi SAG REST API. |
| LLM (chat) | **FPT AI Inference** (OpenAI-compatible, base `https://mkp-api.fptcloud.com`, `openai` SDK, model qua `FPT_MODEL`) | Provision-frame extraction, remediation, gap reason. Structured output = **prompt JSON + parse bền** (`llm.parse_json`), không phụ thuộc tool-use. |
| Embedding | **FPT `Vietnamese_Embedding`** (endpoint `/embeddings`) cấu hình **trong SAG** | Nhúng chunk/event/entity + query cho SAG retrieval. **Bắt buộc dùng embedding tiếng Việt** — quyết định recall của khâu tìm ứng viên gap. KHÔNG dùng embedding mặc định tiếng Anh của SAG. |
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
- Commit secrets/API key. **`FPT_API_KEY` để trong `.env`; `.env` phải nằm trong `.gitignore`.**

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
2. **LLM:** **FPT AI Inference** (OpenAI-compatible), `FPT_API_KEY` + `FPT_MODEL` trong `.env` (không commit).
3. **Graph demo:** **trang React độc lập** (cytoscape) đọc bảng clause — KHÔNG sửa frontend SAG.
4. **Deliverables:** **repo GitHub (VistaAI)** + **báo cáo benchmark** + **slide (làm cuối cùng)**. Video demo: nice-to-have, không bắt buộc.
