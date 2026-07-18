"""Provision-frame — biểu diễn có cấu trúc của một điều khoản để so lệch được.

LLM (Track A / A-NEW2) bóc từ text ra frame này; G1 (module gap) so sánh bằng CODE.
Đây là ranh giới "LLM đọc/trích — code quyết định".
"""
from __future__ import annotations

from dataclasses import dataclass

# Loại ràng buộc chính của một điều khoản.
#   TIMEFRAME : thời hạn (ngày/tuần/tháng/năm)
#   RATE      : lãi suất / tỉ lệ (%)
#   LIMIT     : hạn mức / số tiền
#   CONDITION : điều kiện định tính (vd "phải xác thực 2 lớp")
#   OTHER     : không phân loại được
ConstraintType = str


@dataclass(frozen=True)
class ProvisionFrame:
    clause_key: str
    side: str                         # "internal" | "new_regulation"
    subject: str                      # đối tượng (vd "tiền gửi có kỳ hạn KHTC")
    obligation: str                   # nghĩa vụ/hành động (vd "kỳ hạn tối thiểu")
    constraint_type: ConstraintType   # TIMEFRAME | RATE | LIMIT | CONDITION | OTHER
    value: float | None = None        # trị số nếu định lượng được
    unit: str | None = None           # "ngày","tuần","tháng","năm","%","VND"…
    direction: str | None = None      # "min" | "max" | "exact"
    raw_text: str = ""                # nguyên văn điều khoản (cho citation/hiển thị)
    references: tuple[str, ...] = ()  # mã văn bản mà điều khoản này dẫn chiếu
