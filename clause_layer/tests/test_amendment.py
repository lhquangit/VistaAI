"""Amendment delta extractor tests (offline)."""
from __future__ import annotations

from clause_layer.extract.amendment import (
    ADD,
    AMEND,
    REPEAL,
    extract_amendments,
    parse_amendment_block,
)


def test_amend_clause_with_new_text():
    op = parse_amendment_block(
        "Sửa đổi, bổ sung Khoản 1 Điều 3 như sau: Lãi suất rút trước hạn tối đa 0,2%/năm.")
    assert op.operation == AMEND
    assert (op.article_no, op.clause_no, op.point_no) == ("3", "1", None)
    assert op.new_text == "Lãi suất rút trước hạn tối đa 0,2%/năm."
    assert op.needs_review is False


def test_amend_point_locus_normalized_upper():
    op = parse_amendment_block("Sửa đổi Điểm b Khoản 2 Điều 5 như sau: nội dung mới.")
    assert (op.article_no, op.clause_no, op.point_no) == ("5", "2", "B")


def test_add_article():
    op = parse_amendment_block("Bổ sung Điều 7a như sau: Quy định mới về xác thực.")
    assert op.operation == ADD
    assert op.article_no == "7a"
    assert op.new_text == "Quy định mới về xác thực."


def test_repeal_needs_no_new_text():
    op = parse_amendment_block("Bãi bỏ Điểm b Khoản 2 Điều 5.")
    assert op.operation == REPEAL
    assert (op.article_no, op.clause_no, op.point_no) == ("5", "2", "B")
    assert op.needs_review is False


def test_non_amendment_block_returns_none():
    assert parse_amendment_block("Điều 1. Phạm vi điều chỉnh của Thông tư này.") is None


def test_amend_without_new_text_needs_review():
    op = parse_amendment_block("Sửa đổi Khoản 1 Điều 3.")  # no 'như sau:' content
    assert op.operation == AMEND
    assert op.needs_review is True


def test_operation_without_locus_needs_review():
    op = parse_amendment_block("Sửa đổi một số nội dung liên quan đến tiền gửi.")
    assert op.needs_review is True
    assert op.has_locus is False


def test_llm_fallback_when_locus_unparseable():
    def fake(_s, _u):
        return {"operation": "AMEND", "article_no": "3", "clause_no": "1",
                "point_no": None, "new_text": "nội dung mới"}

    # op word present ("Sửa đổi") but no parseable Điều/Khoản locus → LLM fallback.
    op = parse_amendment_block("Sửa đổi nội dung quy định về kỳ hạn.", chat_json=fake)
    assert op.operation == AMEND
    assert op.article_no == "3"
    assert op.needs_review is False


def test_extract_amendments_filters_non_provisions():
    blocks = [
        "Điều 1. Phạm vi điều chỉnh.",                         # not an op
        "Sửa đổi Khoản 1 Điều 3 như sau: giá trị mới.",        # AMEND
        "Bổ sung Điều 7a như sau: điều mới.",                  # ADD
    ]
    ops = extract_amendments(blocks)
    assert [o.operation for o in ops] == [AMEND, ADD]
