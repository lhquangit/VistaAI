"""PostgreSQL + pgvector — lưu clause + embedding THẬT (không RAM).

Bảng:
  documents(doc_slug PK, name, kind)                     -- tài liệu (nội bộ / thông tư)
  clauses(clause_key PK, doc_slug FK, article/clause/point_no, level, content, parent_key, embedding vector(1024))

Env: DATABASE_URL (vd postgresql://vistaai:vistaai@db:5432/vistaai). Bỏ trống = tắt (báo lỗi rõ).
"""
from __future__ import annotations

import os
import time
from functools import lru_cache

EMBED_DIM = 1024  # FPT Vietnamese_Embedding


def enabled() -> bool:
    return bool(os.getenv("DATABASE_URL"))


@lru_cache(maxsize=1)
def _conn():
    import psycopg

    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)


_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS documents (
    doc_slug   text PRIMARY KEY,
    name       text,
    kind       text NOT NULL DEFAULT 'internal',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS clauses (
    clause_key text PRIMARY KEY,
    doc_slug   text NOT NULL REFERENCES documents(doc_slug) ON DELETE CASCADE,
    article_no text, clause_no text, point_no text, level text,
    content    text NOT NULL,
    parent_key text,
    embedding  vector({EMBED_DIM})
);
CREATE INDEX IF NOT EXISTS clauses_embed_idx ON clauses USING hnsw (embedding vector_cosine_ops);
"""


def init_schema(retries: int = 15, delay: float = 2.0) -> None:
    from pgvector.psycopg import register_vector

    last = None
    for _ in range(retries):
        try:
            conn = _conn()
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")  # phải có TRƯỚC
            register_vector(conn)                                  # rồi mới đăng ký type
            conn.execute(_SCHEMA)                                  # tạo bảng + index
            return
        except Exception as e:  # noqa: BLE001
            last = e
            _conn.cache_clear()
            time.sleep(delay)
    raise RuntimeError(f"Không kết nối Postgres sau {retries} lần: {last}")


def count_clauses() -> int:
    return _conn().execute("SELECT count(*) FROM clauses").fetchone()[0]


def upsert_document(slug: str, name: str, kind: str = "internal") -> None:
    _conn().execute(
        "INSERT INTO documents(doc_slug, name, kind) VALUES (%s, %s, %s) "
        "ON CONFLICT (doc_slug) DO UPDATE SET name = EXCLUDED.name, kind = EXCLUDED.kind",
        (slug, name, kind),
    )


def insert_clauses(rows: list[tuple]) -> None:
    """rows: (clause_key, doc_slug, article_no, clause_no, point_no, level, content, parent_key, embedding)."""
    if not rows:
        return
    with _conn().cursor() as cur:
        cur.executemany(
            "INSERT INTO clauses(clause_key, doc_slug, article_no, clause_no, point_no, level, content, parent_key, embedding) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (clause_key) DO UPDATE SET content = EXCLUDED.content, embedding = EXCLUDED.embedding",
            rows,
        )


def search(query_vec, k: int = 5, kind: str = "internal") -> list[tuple[str, str, float]]:
    """Trả [(clause_key, content, score)] gần nhất theo cosine (pgvector)."""
    rows = _conn().execute(
        "SELECT c.clause_key, c.content, 1 - (c.embedding <=> %s) AS score "
        "FROM clauses c JOIN documents d USING (doc_slug) "
        "WHERE d.kind = %s ORDER BY c.embedding <=> %s LIMIT %s",
        (query_vec, kind, query_vec, k),
    ).fetchall()
    return [(r[0], r[1], float(r[2])) for r in rows]


def doc_name_of(clause_key: str) -> str | None:
    row = _conn().execute(
        "SELECT d.name FROM clauses c JOIN documents d USING (doc_slug) WHERE c.clause_key = %s",
        (clause_key,),
    ).fetchone()
    return row[0] if row else None


def list_grouped() -> list[dict]:
    """Kho tài liệu gốc gom theo document (cho GET /clauses)."""
    rows = _conn().execute(
        "SELECT d.doc_slug, d.name, c.clause_key, c.article_no, c.clause_no, c.point_no, c.level, c.content "
        "FROM clauses c JOIN documents d USING (doc_slug) WHERE d.kind = 'internal' "
        "ORDER BY d.doc_slug, c.clause_key"
    ).fetchall()
    groups: dict[str, dict] = {}
    for slug, name, ck, art, cl, pt, lv, content in rows:
        g = groups.setdefault(slug, {"doc_slug": slug, "document": name, "clauses": []})
        g["clauses"].append({
            "clause_key": ck, "document": name, "doc_slug": slug,
            "article_no": art, "clause_no": cl, "point_no": pt, "level": lv, "content": content,
        })
    docs = list(groups.values())
    for d in docs:
        d["clause_count"] = len(d["clauses"])
    return docs
