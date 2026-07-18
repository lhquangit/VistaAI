"""Test ClauseStore với embed giả (offline, không gọi FPT)."""
import numpy as np

from clause_layer.extract.clause import extract_clauses
from clause_layer.store import ClauseStore

SAMPLE = """Điều 3.  Kỳ hạn gửi
1.  Kỳ hạn gửi tối thiểu là 01 tháng.
2.  Lãi suất áp dụng theo quy định của SHB từng thời kỳ.
"""


def fake_embed(texts):
    # embed giả: vector theo từ khoá, đủ để cosine phân biệt (không cần LLM thật)
    vocab = ["kỳ hạn", "tối thiểu", "lãi suất", "tháng"]
    out = []
    for t in texts:
        tl = t.lower()
        out.append([1.0 if kw in tl else 0.0 for kw in vocab] + [0.1])
    return out


def test_index_and_search_returns_relevant_clause():
    store = ClauseStore(embed_fn=fake_embed)
    store.index(extract_clauses(SAMPLE, "SHB-TGKH"))
    best = store.best("kỳ hạn tối thiểu bao lâu")
    assert best is not None
    assert best.clause_key == "SHB-TGKH-D3-K1"     # khoản kỳ hạn, không phải lãi suất
    assert best.score > 0


def test_search_topk_and_order():
    store = ClauseStore(embed_fn=fake_embed)
    store.index(extract_clauses(SAMPLE, "SHB-TGKH"))
    res = store.search("lãi suất", top_k=3)
    assert res[0].clause_key == "SHB-TGKH-D3-K2"    # khoản lãi suất lên đầu
    assert len(res) >= 1


def test_empty_store():
    assert ClauseStore(embed_fn=fake_embed).search("gì đó") == []
