"""Object storage (MinIO / S3-compatible) cho tài liệu GỐC.

Lưu bản gốc theo loại: internal/ (nội bộ), regulations/ (thông tư upload), revised/ (bản đã sửa).
Tùy chọn: nếu KHÔNG đặt MINIO_ENDPOINT → storage tắt (no-op), hệ vẫn chạy bằng đĩa local.

Env:
  MINIO_ENDPOINT   (vd localhost:9000 / minio:9000) — bỏ trống = tắt storage
  MINIO_ACCESS_KEY, MINIO_SECRET_KEY
  MINIO_BUCKET     (mặc định 'documents')
  MINIO_SECURE     ('true' nếu dùng https)
"""
from __future__ import annotations

import io
import os
from functools import lru_cache

BUCKET = os.getenv("MINIO_BUCKET", "documents")
KINDS = ("internal", "regulations", "revised")


def enabled() -> bool:
    return bool(os.getenv("MINIO_ENDPOINT"))


@lru_cache(maxsize=1)
def _client():
    from minio import Minio

    return Minio(
        os.environ["MINIO_ENDPOINT"],
        access_key=os.environ.get("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.environ.get("MINIO_SECRET_KEY", "minioadmin"),
        secure=os.getenv("MINIO_SECURE", "false").lower() == "true",
    )


def ensure_bucket(retries: int = 10, delay: float = 2.0) -> None:
    """Tạo bucket nếu chưa có; thử lại vài lần phòng MinIO chưa kịp sẵn sàng (docker)."""
    if not enabled():
        return
    import time

    last = None
    for _ in range(retries):
        try:
            c = _client()
            if not c.bucket_exists(BUCKET):
                c.make_bucket(BUCKET)
            return
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(delay)
    raise RuntimeError(f"Không kết nối được MinIO sau {retries} lần: {last}")


def put(kind: str, filename: str, data: bytes) -> str | None:
    """Lưu bản gốc. kind ∈ internal|regulations|revised. Trả object key (hoặc None nếu tắt)."""
    if not enabled():
        return None
    ensure_bucket()
    key = f"{kind}/{filename}"
    _client().put_object(BUCKET, key, io.BytesIO(data), length=len(data),
                         content_type="application/octet-stream")
    return key


def get(key: str) -> bytes:
    resp = _client().get_object(BUCKET, key)
    try:
        return resp.read()
    finally:
        resp.close()
        resp.release_conn()


def exists(key: str) -> bool:
    if not enabled():
        return False
    try:
        _client().stat_object(BUCKET, key)
        return True
    except Exception:
        return False


def list_keys(prefix: str = "") -> list[str]:
    if not enabled():
        return []
    return [o.object_name for o in _client().list_objects(BUCKET, prefix=prefix, recursive=True)]
