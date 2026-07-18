"""Unit test cho metrics — không gọi LLM/API, chỉ input/expected cố định."""
from benchmark import metrics as m


def resp(evidence=None, citations=None, warnings=None, answer=""):
    return {
        "answer": answer,
        "citations": citations or [],
        "warnings": warnings or [],
        "evidence": evidence or [],
    }


def ev(clause, version):
    return {"clause_key": clause, "version_no": version}


def cit(clause):
    return {"clause_key": clause}


# ---- effective_version ----
def test_effective_version_hit():
    r = resp(evidence=[ev("TT10-2024-D8-K2", 2)])
    gold = {"expected_clause_keys": ["TT10-2024-D8-K2"], "expected_effective_version": 2}
    assert m.effective_version(r, gold) is True


def test_effective_version_miss_when_old_version():
    r = resp(evidence=[ev("TT10-2024-D8-K2", 1)])
    gold = {"expected_clause_keys": ["TT10-2024-D8-K2"], "expected_effective_version": 2}
    assert m.effective_version(r, gold) is False


def test_effective_version_uses_effective_clause_target():
    # câu cross-ref: chấm ở clause đích, không phải clause nguồn [0]
    r = resp(evidence=[ev("QD-A-D3-K2", 1), ev("TT10-2024-D8-K2", 2)])
    gold = {
        "expected_clause_keys": ["QD-A-D3-K2", "TT10-2024-D8-K2"],
        "effective_clause": "TT10-2024-D8-K2",
        "expected_effective_version": 2,
    }
    assert m.effective_version(r, gold) is True


def test_effective_version_na():
    assert m.effective_version(resp(), {"expected_clause_keys": ["X"]}) is None


# ---- superseded_excluded ----
def test_superseded_excluded_pass():
    r = resp(evidence=[ev("TT10-2024-D8-K2", 2)])
    gold = {"expected_clause_keys": ["TT10-2024-D8-K2"], "must_exclude_versions": [1]}
    assert m.superseded_excluded(r, gold) is True


def test_superseded_excluded_fail_when_forbidden_present():
    r = resp(evidence=[ev("TT10-2024-D8-K2", 1)])
    gold = {"expected_clause_keys": ["TT10-2024-D8-K2"], "must_exclude_versions": [1]}
    assert m.superseded_excluded(r, gold) is False


# ---- reference_following ----
def test_reference_following_pass():
    r = resp(evidence=[ev("QD-A-D3-K2", 1), ev("TT10-2024-D8-K2", 2)])
    gold = {"reference_targets": ["TT10-2024-D8-K2"]}
    assert m.reference_following(r, gold) is True


def test_reference_following_fail_target_missing():
    r = resp(evidence=[ev("QD-A-D3-K2", 1)])
    gold = {"reference_targets": ["TT10-2024-D8-K2"]}
    assert m.reference_following(r, gold) is False


# ---- recall_at_k / citation ----
def test_recall_at_k_partial():
    r = resp(evidence=[ev("QD-A-D3-K2", 1)])
    gold = {"expected_clause_keys": ["QD-A-D3-K2", "TT10-2024-D8-K2"]}
    assert m.recall_at_k(r, gold) == 0.5


def test_citation_accuracy():
    r = resp(citations=[cit("QD-A-D3-K2"), cit("WRONG")])
    gold = {"expected_clause_keys": ["QD-A-D3-K2"]}
    assert m.citation_accuracy(r, gold) == 0.5


def test_citation_present():
    assert m.citation_present(resp(citations=[cit("X")]), {}) is True
    assert m.citation_present(resp(), {}) is False


def test_answer_correct():
    assert m.answer_correct(resp(answer="Xử lý trong 3 ngày."), {"answer_contains": "3 ngày"}) is True
    assert m.answer_correct(resp(answer="5 ngày."), {"answer_contains": "3 ngày"}) is False


# ---- conflict P/R/F1 ----
def test_conflict_prf_perfect():
    prf = m.conflict_prf([(True, True), (False, False), (True, True)])
    assert prf == {"precision": 1.0, "recall": 1.0, "f1": 1.0}


def test_conflict_prf_with_fp_fn():
    # 1 TP, 1 FP, 1 FN
    prf = m.conflict_prf([(True, True), (True, False), (False, True)])
    assert prf["precision"] == 0.5
    assert prf["recall"] == 0.5
    assert prf["f1"] == 0.5


def test_conflict_pair_predicts_from_warning():
    r = resp(warnings=[{"type": "CONFLICT", "reason": "x"}])
    assert m.conflict_pair(r, {"is_conflict": True}) == (True, True)
