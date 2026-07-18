"""Metrics benchmark đầy đủ (C3).

Per-question (trả bool | float | None; None = không áp dụng cho câu này):
  answer_correct        : câu trả lời chứa chuỗi gold.answer_contains?
  citation_present      : có ≥1 citation? (AC-01)
  citation_accuracy     : tỉ lệ citation trỏ vào clause kỳ vọng (0..1)
  recall_at_k           : tỉ lệ clause kỳ vọng xuất hiện trong bằng chứng+citation (0..1)
  effective_version     : bằng chứng chứa đúng version hiệu lực ở clause được chấm? (AC-03)
  superseded_excluded   : bằng chứng đã LOẠI các version cấm? (AC-04)
  reference_following   : với câu cross-ref, clause đích có được kéo vào? (AC-02)

Dataset-level:
  conflict_prf          : Precision/Recall/F1 của phát hiện mâu thuẫn (AC-05)
"""
from __future__ import annotations

from typing import Any, Callable

Resp = dict[str, Any]
Gold = dict[str, Any]


# ---- helpers ----
def _evidence_versions(resp: Resp) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for ev in resp.get("evidence", []):
        out.setdefault(ev["clause_key"], set()).add(ev["version_no"])
    return out


def _clause_keys(resp: Resp) -> set[str]:
    keys = {ev["clause_key"] for ev in resp.get("evidence", [])}
    keys |= {c["clause_key"] for c in resp.get("citations", [])}
    return keys


def _predicted_conflict(resp: Resp) -> bool:
    return any(w.get("type") == "CONFLICT" for w in resp.get("warnings", []))


# ---- per-question metrics ----
def answer_correct(resp: Resp, gold: Gold) -> bool | None:
    needle = gold.get("answer_contains")
    if not needle:
        return None
    return needle.lower() in resp.get("answer", "").lower()


def citation_present(resp: Resp, _gold: Gold) -> bool | None:
    return len(resp.get("citations", [])) >= 1


def citation_accuracy(resp: Resp, gold: Gold) -> float | None:
    expected = set(gold.get("expected_clause_keys") or [])
    cites = resp.get("citations", [])
    if not expected or not cites:
        return 0.0 if expected else None
    hit = sum(1 for c in cites if c["clause_key"] in expected)
    return hit / len(cites)


def recall_at_k(resp: Resp, gold: Gold) -> float | None:
    expected = gold.get("expected_clause_keys") or []
    if not expected:
        return None
    found = _clause_keys(resp)
    return sum(1 for k in expected if k in found) / len(expected)


def effective_version(resp: Resp, gold: Gold) -> bool | None:
    want = gold.get("expected_effective_version")
    if want is None:
        return None
    keys = gold.get("expected_clause_keys") or []
    clause = gold.get("effective_clause") or (keys[0] if keys else None)
    if clause is None:
        return None
    return want in _evidence_versions(resp).get(clause, set())


def superseded_excluded(resp: Resp, gold: Gold) -> bool | None:
    forbidden = set(gold.get("must_exclude_versions") or [])
    if not forbidden:
        return None
    keys = gold.get("expected_clause_keys") or []
    clause = gold.get("effective_clause") or (keys[0] if keys else None)
    if clause is None:
        return None
    return forbidden.isdisjoint(_evidence_versions(resp).get(clause, set()))


def reference_following(resp: Resp, gold: Gold) -> bool | None:
    targets = gold.get("reference_targets")
    if not targets:
        return None
    found = _clause_keys(resp)
    return all(t in found for t in targets)


PER_QUESTION: dict[str, Callable[[Resp, Gold], Any]] = {
    "answer_correct": answer_correct,
    "citation_present": citation_present,
    "citation_accuracy": citation_accuracy,
    "recall_at_k": recall_at_k,
    "effective_version": effective_version,
    "superseded_excluded": superseded_excluded,
    "reference_following": reference_following,
}


def score(resp: Resp, gold: Gold) -> dict[str, Any]:
    return {name: fn(resp, gold) for name, fn in PER_QUESTION.items()}


# ---- dataset-level conflict P/R/F1 ----
def conflict_prf(pairs: list[tuple[bool, bool]]) -> dict[str, float]:
    """pairs = [(predicted_conflict, gold_conflict), ...]."""
    tp = sum(1 for p, g in pairs if p and g)
    fp = sum(1 for p, g in pairs if p and not g)
    fn = sum(1 for p, g in pairs if not p and g)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"precision": prec, "recall": rec, "f1": f1}


def conflict_pair(resp: Resp, gold: Gold) -> tuple[bool, bool] | None:
    if "is_conflict" not in gold:
        return None
    return _predicted_conflict(resp), bool(gold["is_conflict"])
