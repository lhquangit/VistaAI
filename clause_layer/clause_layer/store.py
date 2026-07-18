"""Clause store — retrieval cấp điều khoản bằng FPT Vietnamese_Embedding.

Nhúng từng clause (đơn vị = clause_key) → tìm ứng viên nội-bộ cho một clause thông-tư
bằng cosine. Cho candidate cấp `clause_key` SẠCH (không phải map chunk↔clause).
Quy mô nhỏ (~vài trăm clause) → numpy in-memory là đủ; không cần vector DB.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import llm
from .extract.clause import Clause


@dataclass
class Candidate:
    clause_key: str
    content: str
    score: float


class ClauseStore:
    def __init__(self, embed_fn=llm.embed):
        self._embed = embed_fn
        self._keys: list[str] = []
        self._texts: list[str] = []
        self._mat: np.ndarray | None = None  # (N, dim) đã chuẩn hoá

    def index(self, clauses: list[Clause]) -> None:
        """Nhúng và lưu các clause có nội dung (bỏ điều rỗng)."""
        items = [(c.clause_key, clause_embed_text(c)) for c in clauses if c.content.strip()]
        if not items:
            return
        self._keys = [k for k, _ in items]
        self._texts = [t for _, t in items]
        vecs = np.array(self._embed(self._texts), dtype=np.float32)
        self._mat = _l2norm(vecs)

    def add(self, clauses: list[Clause]) -> None:
        """Thêm tài liệu mới vào kho (index tăng dần) — dùng khi upload nội bộ live."""
        items = [(c.clause_key, clause_embed_text(c)) for c in clauses if c.content.strip()]
        if not items:
            return
        keys = [k for k, _ in items]
        texts = [t for _, t in items]
        vecs = _l2norm(np.array(self._embed(texts), dtype=np.float32))
        self._keys += keys
        self._texts += texts
        self._mat = vecs if self._mat is None else np.vstack([self._mat, vecs])

    def search(self, query: str, top_k: int = 5) -> list[Candidate]:
        if self._mat is None:
            return []
        q = _l2norm(np.array(self._embed([query]), dtype=np.float32))[0]
        scores = self._mat @ q  # cosine (đã chuẩn hoá)
        idx = np.argsort(-scores)[:top_k]
        return [Candidate(self._keys[i], self._texts[i], float(scores[i])) for i in idx]

    def best(self, query: str) -> Candidate | None:
        c = self.search(query, top_k=1)
        return c[0] if c else None


class PgStore:
    """Store dùng Postgres + pgvector (BỀN, không RAM). Cùng interface với ClauseStore."""

    def __init__(self, embed_fn=llm.embed):
        self._embed = embed_fn

    def add(self, clauses: list[Clause], doc_name: str, kind: str = "internal") -> None:
        from . import db
        items = [c for c in clauses if c.content.strip()]
        if not items:
            return
        db.upsert_document(items[0].doc_slug, doc_name, kind)
        vecs = self._embed([clause_embed_text(c) for c in items])
        rows = [
            (c.clause_key, c.doc_slug, c.article_no, c.clause_no, c.point_no,
             c.level, c.content, c.parent_key, np.asarray(v, dtype=np.float32))
            for c, v in zip(items, vecs)
        ]
        db.insert_clauses(rows)

    def search(self, query: str, top_k: int = 5) -> list[Candidate]:
        from . import db
        vec = np.asarray(self._embed([query])[0], dtype=np.float32)
        return [Candidate(k, content, score) for (k, content, score) in db.search(vec, top_k)]

    def best(self, query: str) -> Candidate | None:
        r = self.search(query, top_k=1)
        return r[0] if r else None


def clause_embed_text(c: Clause) -> str:
    """Text đem nhúng = đường dẫn cha + nội dung (ngữ cảnh cho điểm/khoản lẻ)."""
    prefix = " > ".join(p for p in [
        f"Điều {c.article_no}" if c.article_no else "",
        f"Khoản {c.clause_no}" if c.clause_no else "",
        f"Điểm {c.point_no}" if c.point_no else "",
    ] if p)
    return f"{prefix}: {c.content}" if prefix else c.content


def _l2norm(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.clip(n, 1e-9, None)
