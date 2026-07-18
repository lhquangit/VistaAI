"""Test Provision-frame Extractor + parse JSON — offline, inject chat_json giả."""
from clause_layer import llm
from clause_layer.extract.frame import extract_frame
from clause_layer.frames import ProvisionFrame


def fake_chat(_system, _user, data):
    return lambda s, u: data


def test_extract_frame_maps_fields():
    data = {
        "subject": "tiền gửi có kỳ hạn KHTC", "obligation": "kỳ hạn tối thiểu",
        "constraint_type": "TIMEFRAME", "value": 2, "unit": "tuần",
        "direction": "min", "references": ["TT23/2014"],
    }
    f = extract_frame("TT15-2026-D5-K2", "new_regulation", "… tối thiểu 02 tuần …",
                      chat_json=lambda s, u: data)
    assert isinstance(f, ProvisionFrame)
    assert f.constraint_type == "TIMEFRAME"
    assert f.value == 2.0 and f.unit == "tuần" and f.direction == "min"
    assert f.references == ("TT23/2014",)


def test_extract_frame_sanitizes_bad_values():
    data = {"constraint_type": "weird", "value": "n/a", "unit": "null", "direction": "sideways"}
    f = extract_frame("X", "internal", "…", chat_json=lambda s, u: data)
    assert f.constraint_type == "OTHER"   # loại không hợp lệ → OTHER
    assert f.value is None                 # value không phải số → None
    assert f.unit is None                  # "null" → None
    assert f.direction is None             # direction không hợp lệ → None


def test_parse_json_strips_code_fences():
    assert llm.parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_json_extracts_embedded_object():
    assert llm.parse_json('Đây là kết quả: {"a": 2} xong.') == {"a": 2}
