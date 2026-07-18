"""Unit test G1 Gap Classifier — input/expected cố định, không LLM/DB."""
from clause_layer.frames import ProvisionFrame
from clause_layer import gap as G


def nf(**kw):
    base = dict(clause_key="TT15-2026-D5-K2", side="new_regulation",
               subject="tiền gửi có kỳ hạn", obligation="kỳ hạn tối thiểu",
               constraint_type="TIMEFRAME")
    base.update(kw)
    return ProvisionFrame(**base)


def inf(**kw):
    base = dict(clause_key="SHB-TGKH-D3-K1", side="internal",
                subject="tiền gửi có kỳ hạn", obligation="kỳ hạn tối thiểu",
                constraint_type="TIMEFRAME")
    base.update(kw)
    return ProvisionFrame(**base)


# ---------- CONTRADICTION ----------
def test_contradiction_timeframe_unit_conversion():
    # thông tư: tối thiểu 2 tuần (=14 ngày) vs nội bộ: 1 tháng (=30 ngày)
    new = nf(value=2, unit="tuần", direction="min")
    internal = inf(value=1, unit="tháng", direction="min")
    g = G.classify(new, internal, match_score=0.9, superseded_docs=set())
    assert g is not None
    assert g.gap_type == "CONTRADICTION"
    assert g.severity == "MEDIUM"          # TIMEFRAME
    assert g.internal_clause_key == "SHB-TGKH-D3-K1"
    assert g.gap_id == "TT15-2026-D5-K2::SHB-TGKH-D3-K1"
    assert not g.needs_review


def test_contradiction_rate_is_high():
    new = nf(constraint_type="RATE", obligation="lãi suất trần", value=4, unit="%")
    internal = inf(constraint_type="RATE", obligation="lãi suất trần", value=5, unit="%")
    g = G.classify(new, internal, 0.9, set())
    assert g.gap_type == "CONTRADICTION"
    assert g.severity == "HIGH"            # RATE → HIGH


def test_no_gap_when_values_align():
    new = nf(value=2, unit="tuần")          # 14 ngày
    internal = inf(value=14, unit="ngày")   # 14 ngày
    assert G.classify(new, internal, 0.9, set()) is None


# ---------- MISSING ----------
def test_missing_when_no_candidate():
    new = nf()
    assert G.classify(new, None, 0.0, set()).gap_type == "MISSING"


def test_missing_when_match_below_threshold():
    new = nf()
    g = G.classify(new, inf(), match_score=0.30, superseded_docs=set())  # < TOPIC_MATCH_MIN (0.40)
    assert g.gap_type == "MISSING"
    assert g.internal_clause_key is None
    assert g.severity == "MEDIUM"


# ---------- STALE_REF ----------
def test_stale_ref_when_internal_cites_superseded_doc():
    new = nf(clause_key="TT15-2026-D11-K2")
    internal = inf(clause_key="SHB-TKTT-D2-K4", references=("TT23/2014",))
    g = G.classify(new, internal, 0.9, superseded_docs={"TT23/2014"})
    assert g.gap_type == "STALE_REF"
    assert g.severity == "LOW"
    assert "TT23/2014" in g.internal_value


def test_stale_ref_takes_priority_over_value_compare():
    # có cả lệch giá trị lẫn dẫn chiếu cũ → ưu tiên báo STALE_REF
    new = nf(value=2, unit="tuần")
    internal = inf(value=1, unit="tháng", references=("TT23/2014",))
    g = G.classify(new, internal, 0.9, {"TT23/2014"})
    assert g.gap_type == "STALE_REF"


# ---------- PRECISION-FIRST (needs_review) ----------
def test_needs_review_when_topic_matches_but_no_numeric():
    new = nf(value=2, unit="tuần")
    internal = inf(value=None, raw_text="kỳ hạn theo thỏa thuận")  # không định lượng
    g = G.classify(new, internal, 0.9, set())
    assert g.needs_review is True
    assert g.severity == "LOW"             # không chốt gap cứng


def test_needs_review_when_constraint_type_differs():
    new = nf(constraint_type="TIMEFRAME", value=2, unit="tuần")
    internal = inf(constraint_type="RATE", value=5, unit="%")
    g = G.classify(new, internal, 0.9, set())
    assert g.needs_review is True


# ---------- detect_gaps: xếp theo severity ----------
def test_detect_gaps_sorted_by_severity():
    pairs = [
        (nf(clause_key="A", constraint_type="TIMEFRAME", value=2, unit="tuần"),
         inf(clause_key="a", value=1, unit="tháng"), 0.9),                       # MEDIUM
        (nf(clause_key="B", constraint_type="RATE", value=4, unit="%"),
         inf(clause_key="b", constraint_type="RATE", value=5, unit="%"), 0.9),   # HIGH
        (nf(clause_key="C"), None, 0.0),                                          # MISSING/MEDIUM
    ]
    gaps = G.detect_gaps(pairs)
    assert [g.severity for g in gaps][0] == "HIGH"   # HIGH lên đầu
    assert len(gaps) == 3
