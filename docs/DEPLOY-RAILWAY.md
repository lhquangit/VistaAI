# Deploy VistaAI lên Railway

> Railway triển khai **từng service một** (không chạy `docker-compose` trực tiếp), có **PostgreSQL managed** (hỗ trợ pgvector). Ta tạo **3 service**: Postgres · clause_layer · UI. **MinIO bỏ được** (storage tùy chọn — hệ vẫn chạy, chỉ không lưu file gốc).

## 0. Repo đã sẵn sàng Railway ✅
Ba khác biệt so với docker-compose **đã được xử lý sẵn trong code** (vẫn chạy local bình thường):

| # | Vấn đề Railway | Đã sửa |
|---|---|---|
| 1 | Không mount `raw_data`/`data` từ host | `clause_layer/Dockerfile` **COPY** `raw_data` + `data` vào image |
| 2 | Cổng động `$PORT` | clause_layer + UI **lắng nghe `$PORT`** |
| 3 | UI không gọi được `clause_layer` qua tên nội bộ | UI gọi **URL công khai** qua `VITE_API_BASE` |

→ Chỉ cần làm theo các bước dưới, **không phải sửa code**.

---

## 1. Đẩy repo lên GitHub
```bash
git add . && git commit -m "deploy" && git push
```
(Repo: https://github.com/rablyubvi/VistaAI.git)

## 2. Tạo project + Postgres
1. railway.app → **New Project** → **Deploy from GitHub repo** → chọn VistaAI.
2. **New → Database → Add PostgreSQL** (Railway Postgres có sẵn pgvector).
3. Mở Postgres → tab **Data/Query** → chạy: `CREATE EXTENSION IF NOT EXISTS vector;`
   (App cũng tự chạy lệnh này lúc khởi động, nhưng chạy tay cho chắc.)

## 3. Deploy service `clause_layer`
1. **New → GitHub Repo** (cùng repo) → vào **Settings**:
   - **Root Directory:** `/` (gốc repo)
   - **Dockerfile Path:** `clause_layer/Dockerfile`
2. **Variables:**
   ```
   FPT_API_KEY=<khóa của bạn>
   FPT_BASE_URL=https://mkp-api.fptcloud.com
   FPT_MODEL=DeepSeek-V4-Flash
   FPT_EMBEDDING_MODEL=Vietnamese_Embedding
   DATABASE_URL=${{Postgres.DATABASE_URL}}     # tham chiếu service Postgres
   ```
   (Bỏ MINIO_* → storage tự tắt.)
3. **Settings → Networking → Generate Domain** → được URL công khai, ví dụ `https://clause-layer-production.up.railway.app`.
4. Lần deploy đầu: app **seed** điều khoản `raw_data/shb/*.md` vào Postgres (log `seed N clause`). Các lần sau không seed lại.

## 4. Deploy service `ui`
1. **New → GitHub Repo** (cùng repo) → **Settings**:
   - **Dockerfile Path:** `ui/Dockerfile`
2. **Variables:**
   ```
   VITE_API_BASE=https://clause-layer-production.up.railway.app   # URL clause_layer ở bước 3
   ```
   *(UI build sẽ gọi thẳng API này; clause_layer đã bật CORS mở nên OK.)*
3. **Generate Domain** → URL của UI (đây là link demo).

## 5. Kiểm tra
- `https://<clause_layer>/health` → `{"database":true, "internal_clauses":N}`
- Mở URL UI → tab **Điểm lệch** → chọn `.md` thông tư → **Phân tích**.

---

## Bảng biến môi trường (tóm tắt)
| Service | Biến | Giá trị |
|---|---|---|
| clause_layer | FPT_API_KEY, FPT_MODEL, FPT_EMBEDDING_MODEL | (FPT) |
| clause_layer | DATABASE_URL | `${{Postgres.DATABASE_URL}}` |
| ui | VITE_API_BASE | URL công khai của clause_layer |

---

## Lưu ý về biến `VITE_API_BASE` (thứ tự deploy)
UI **build** nhúng `VITE_API_BASE` (Vite bake lúc build), nên phải deploy **clause_layer TRƯỚC** để lấy URL, rồi mới đặt biến này cho UI và deploy UI. Railway tự truyền biến service vào Docker build (khớp `ARG VITE_API_BASE`).

## Lưu ý khác
- **MinIO trên Railway:** không có managed. Muốn lưu file gốc thì (a) deploy thêm 1 service MinIO + Volume, hoặc (b) trỏ `MINIO_ENDPOINT` tới một S3 ngoài. Bỏ qua vẫn chạy gap detection (file gốc không được lưu lại).
- **SAG:** không cần cho luồng sản phẩm (chỉ cho benchmark).
- **Chi phí:** Railway tính theo dùng; Postgres + 2 service nhỏ thường trong mức free/hobby.
