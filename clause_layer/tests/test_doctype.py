"""Tests for the REGULAR vs AMENDMENT doc-type classifier (offline)."""
from __future__ import annotations

from clause_layer.extract.doctype import (
    AMENDMENT,
    REGULAR,
    classify_doc,
    header_region,
)

_REGULAR = """THÔNG TƯ 05/2026/TT-NHNN
Quy định về kỳ hạn tiền gửi có kỳ hạn của khách hàng tổ chức.

Điều 1. Kỳ hạn gửi tối thiểu
1. Kỳ hạn gửi tối thiểu là 02 tuần.
"""

_AMEND_EXPLICIT = """THÔNG TƯ 20/2026/TT-NHNN
Sửa đổi, bổ sung một số điều của Thông tư số 10/2024/TT-NHNN quy định về
tiền gửi có kỳ hạn.

Điều 1. Sửa đổi Khoản 1 Điều 3
1. Lãi suất rút trước hạn tối đa là 0,2%/năm.
"""

_AMEND_TWO_CODES_NO_PHRASE = """THÔNG TƯ 20/2026/TT-NHNN sửa đổi 16/2023/TT-NHNN

Điều 1. ...
"""

_AMEND_MARKER_NO_CODE = """THÔNG TƯ sửa đổi, bổ sung một số điều về tiền gửi.

Điều 1. ...
"""

_AMEND_ONE_CODE_NO_PHRASE = """THÔNG TƯ 20/2026/TT-NHNN — bổ sung quy định mới.

Điều 1. ...
"""


def test_regular_no_marker():
    r = classify_doc(_REGULAR)
    assert r.doc_type == REGULAR
    assert r.own_code == "05/2026/TT-NHNN"
    assert r.needs_review is False


def test_amendment_explicit_parent_phrase():
    r = classify_doc(_AMEND_EXPLICIT)
    assert r.doc_type == AMENDMENT
    assert r.parent_code == "10/2024/TT-NHNN"
    assert r.own_code == "20/2026/TT-NHNN"
    assert r.needs_review is False


def test_amendment_two_codes_no_phrase_assumes_own_then_parent():
    r = classify_doc(_AMEND_TWO_CODES_NO_PHRASE)
    assert r.doc_type == AMENDMENT
    assert r.parent_code == "16/2023/TT-NHNN"
    assert r.own_code == "20/2026/TT-NHNN"


def test_amendment_marker_no_code_needs_review():
    r = classify_doc(_AMEND_MARKER_NO_CODE)
    assert r.doc_type == AMENDMENT
    assert r.parent_code is None
    assert r.needs_review is True


def test_amendment_one_code_no_phrase_needs_review():
    # Single code + marker but no "của Thông tư" phrase → cannot tell own vs parent.
    r = classify_doc(_AMEND_ONE_CODE_NO_PHRASE)
    assert r.doc_type == AMENDMENT
    assert r.parent_code is None
    assert r.needs_review is True


def test_llm_fallback_resolves_ambiguous_parent():
    def fake_chat_json(_system, _user):
        return {"doc_type": "AMENDMENT", "parent_code": "10/2024/TT-NHNN",
                "own_code": "20/2026/TT-NHNN"}

    r = classify_doc(_AMEND_MARKER_NO_CODE, chat_json=fake_chat_json)
    assert r.doc_type == AMENDMENT
    assert r.parent_code == "10/2024/TT-NHNN"
    assert r.needs_review is False


def test_llm_not_called_when_regex_confident():
    def boom(_s, _u):
        raise AssertionError("LLM must not be called on a confident regex verdict")

    r = classify_doc(_AMEND_EXPLICIT, chat_json=boom)
    assert r.parent_code == "10/2024/TT-NHNN"


def test_header_region_stops_at_first_article():
    head = header_region(_AMEND_EXPLICIT)
    assert "Sửa đổi, bổ sung" in head
    assert "Lãi suất rút trước hạn" not in head  # body excluded
