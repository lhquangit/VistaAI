# clause_layer — FastAPI gap detection API
FROM python:3.12-slim

WORKDIR /app

# deps (markitdown[pdf] thuần Python; không cần lib hệ thống)
COPY clause_layer/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# mã nguồn + dữ liệu (bake vào image — Railway không mount volume host)
COPY clause_layer/clause_layer ./clause_layer
COPY raw_data ./raw_data
COPY data ./data

# đường dẫn dữ liệu (docker-compose có thể mount đè, Railway dùng bản bake)
ENV INTERNAL_DOCS_DIR=/app/raw_data/shb \
    INTERNAL_DOCS_MANIFEST=/app/data/internal_docs.json \
    DEFAULT_NEW_REG=/app/data/new_regulations/tt-mau-2026.md \
    PORT=8100

EXPOSE 8100
# bind $PORT (Railway cấp động; local mặc định 8100)
CMD ["sh", "-c", "uvicorn clause_layer.main:app --host 0.0.0.0 --port ${PORT:-8100}"]
