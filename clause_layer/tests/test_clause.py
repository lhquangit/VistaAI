"""Test Clause Extractor — input pháp lý chuẩn, assert clause_key + phân cấp."""
from clause_layer.extract.clause import extract_clauses

SAMPLE = """Điều 8.  Điều kiện vay vốn
1.  Khách hàng cá nhân phải:
a)  Có căn cước công dân hợp lệ;
b)  Có nguồn thu nhập ổn định.
2.  Khách hàng doanh nghiệp phải:
a)  Có đăng ký kinh doanh hợp lệ.
Điều 9.  Thời hạn xử lý
1.  Hồ sơ được xử lý trong 05 ngày làm việc kể từ ngày
nhận đủ hồ sơ hợp lệ.
"""


def test_keys_and_hierarchy():
    cs = extract_clauses(SAMPLE, "TT10-2024")
    keys = [c.clause_key for c in cs]
    assert "TT10-2024-D8" in keys
    assert "TT10-2024-D8-K1" in keys
    assert "TT10-2024-D8-K1-A" in keys
    assert "TT10-2024-D8-K1-B" in keys
    assert "TT10-2024-D8-K2-A" in keys
    assert "TT10-2024-D9-K1" in keys


def test_parent_links():
    cs = {c.clause_key: c for c in extract_clauses(SAMPLE, "TT10-2024")}
    assert cs["TT10-2024-D8-K1"].parent_key == "TT10-2024-D8"
    assert cs["TT10-2024-D8-K1-A"].parent_key == "TT10-2024-D8-K1"
    assert cs["TT10-2024-D8"].parent_key is None


def test_wrapped_lines_joined():
    cs = {c.clause_key: c for c in extract_clauses(SAMPLE, "TT10-2024")}
    body = cs["TT10-2024-D9-K1"].content
    assert "05 ngày làm việc" in body and "nhận đủ hồ sơ" in body  # 2 dòng gộp lại


def test_levels():
    cs = extract_clauses(SAMPLE, "TT10-2024")
    lv = {c.clause_key: c.level for c in cs}
    assert lv["TT10-2024-D8"] == "article"
    assert lv["TT10-2024-D8-K1"] == "clause"
    assert lv["TT10-2024-D8-K1-A"] == "point"


def test_clause_needs_article_context():
    # số "1." trước bất kỳ "Điều" nào → không tạo Khoản mồ côi
    cs = extract_clauses("1.  Nội dung lạc lõng\nĐiều 1.  Mở đầu\n1.  Khoản đúng", "X")
    keys = [c.clause_key for c in cs]
    assert keys == ["X-D1", "X-D1-K1"]
