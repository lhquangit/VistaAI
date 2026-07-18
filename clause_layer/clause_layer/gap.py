"""G1 — Gap Classifier (lõi deterministic).

Nhận provision-frame của clause thông-tư + ứng viên clause nội-bộ (đã resolve hiệu lực)
→ CODE so sánh → phân loại CONTRADICTION / MISSING / STALE_REF + severity (bảng luật).

Nguyên tắc (SPEC §0.10):
- LLM chỉ bóc frame; ở đây KHÔNG gọi LLM — mọi quyết định bằng code, tái lập được.
- PRECISION-FIRST (QĐ-2): chủ đề khớp nhưng không so được giá trị → `needs_review=True`,
  KHÔNG chốt thành gap cứng.
"""
from __future__ import annotations

from dataclasses import dataclass

from .frames import ConstraintType, ProvisionFrame

# Dưới ngưỡng khớp chủ đề → coi như nội bộ KHÔNG có điều khoản tương ứng (MISSING).
# Hiệu chỉnh theo cosine thực đo của Vietnamese_Embedding (~0.4-0.55 cho clause cùng chủ đề).
# Cần calibrate lại bằng gold ở M7.
TOPIC_MATCH_MIN = 0.40

# Quy đổi đơn vị thời gian về NGÀY để so sánh (2 tuần vs 1 tháng).
_TIME_TO_DAYS = {
    "ngày": 1.0, "ngay": 1.0, "tuần": 7.0, "tuan": 7.0,
    "tháng": 30.0, "thang": 30.0, "năm": 365.0, "nam": 365.0,
}

_SEV_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


@dataclass
class Gap:
    gap_id: str
    gap_type: str                 # CONTRADICTION | MISSING | STALE_REF
    severity: str                 # HIGH | MEDIUM | LOW
    new_reg_clause_key: str
    internal_clause_key: str | None
    new_value: str | None
    internal_value: str | None
    reason: str
    needs_review: bool = False
    status: str = "OPEN"          # OPEN | RESOLVED | NEW (cập nhật ở /recheck)
    remediation_text: str = ""    # G6 điền


# ---------- helpers ----------
def _to_base(value: float | None, unit: str | None, ctype: ConstraintType) -> float | None:
    """Đưa trị số về đơn vị cơ sở để so; None nếu không quy đổi được."""
    if value is None:
        return None
    if ctype == "TIMEFRAME" and unit:
        factor = _TIME_TO_DAYS.get(unit.strip().lower())
        return value * factor if factor else None
    # RATE/LIMIT/…: giữ nguyên trị số (giả định cùng đơn vị đã chuẩn hoá).
    return value


def _values_conflict(new: ProvisionFrame, internal: ProvisionFrame) -> bool | None:
    """True/False nếu so được; None nếu thiếu dữ liệu để kết luận (precision-first)."""
    if new.constraint_type != internal.constraint_type:
        return None
    na = _to_base(new.value, new.unit, new.constraint_type)
    ia = _to_base(internal.value, internal.unit, internal.constraint_type)
    if na is None or ia is None:
        return None
    return abs(na - ia) > 1e-6 * max(1.0, abs(na), abs(ia))


def _severity(gap_type: str, ctype: ConstraintType) -> str:
    if gap_type == "STALE_REF":
        return "LOW"
    if gap_type == "MISSING":
        return "MEDIUM"
    # CONTRADICTION — bảng luật theo loại ràng buộc
    if ctype in ("RATE", "LIMIT"):
        return "HIGH"
    if ctype == "TIMEFRAME":
        return "MEDIUM"
    return "MEDIUM"


def _fmt(f: ProvisionFrame) -> str:
    if f.value is not None:
        unit = f" {f.unit}" if f.unit else ""
        prefix = {"min": "tối thiểu ", "max": "tối đa ", "exact": ""}.get(f.direction or "", "")
        return f"{prefix}{f.value:g}{unit}".strip()
    return f.raw_text or f.obligation


# ---------- lõi phân loại ----------
def classify(
    new: ProvisionFrame,
    internal: ProvisionFrame | None,
    match_score: float,
    superseded_docs: set[str],
) -> Gap | None:
    """Phân loại điểm lệch cho MỘT clause thông-tư với ứng viên nội-bộ tốt nhất.
    Trả None nếu hai bên khớp nhau (không lệch)."""
    nk = new.clause_key

    # 1) MISSING — không có ứng viên nội bộ đủ khớp chủ đề
    if internal is None or match_score < TOPIC_MATCH_MIN:
        return Gap(
            gap_id=f"{nk}::MISSING", gap_type="MISSING",
            severity=_severity("MISSING", new.constraint_type),
            new_reg_clause_key=nk, internal_clause_key=None,
            new_value=_fmt(new), internal_value=None,
            reason=f"Thông tư yêu cầu '{new.obligation}' nhưng nội bộ chưa có điều khoản tương ứng.",
        )

    gid = f"{nk}::{internal.clause_key}"

    # 2) STALE_REF — nội bộ dẫn chiếu văn bản đã bị thay thế
    stale = superseded_docs & set(internal.references)
    if stale:
        docs = ", ".join(sorted(stale))
        return Gap(
            gap_id=gid, gap_type="STALE_REF",
            severity=_severity("STALE_REF", new.constraint_type),
            new_reg_clause_key=nk, internal_clause_key=internal.clause_key,
            new_value=_fmt(new), internal_value=f"dẫn chiếu {docs}",
            reason=f"Điều khoản nội bộ dẫn chiếu văn bản đã bị thay thế: {docs}.",
        )

    # 3) CONTRADICTION — so giá trị trên frame
    conflict = _values_conflict(new, internal)
    if conflict is True:
        return Gap(
            gap_id=gid, gap_type="CONTRADICTION",
            severity=_severity("CONTRADICTION", new.constraint_type),
            new_reg_clause_key=nk, internal_clause_key=internal.clause_key,
            new_value=_fmt(new), internal_value=_fmt(internal),
            reason=f"Giá trị lệch: nội bộ {_fmt(internal)} vs thông tư {_fmt(new)} ({new.constraint_type}).",
        )
    if conflict is None:
        # Precision-first: chủ đề khớp nhưng không so được định lượng → cần rà, không chốt gap cứng.
        return Gap(
            gap_id=gid, gap_type="CONTRADICTION", severity="LOW",
            new_reg_clause_key=nk, internal_clause_key=internal.clause_key,
            new_value=_fmt(new), internal_value=_fmt(internal),
            reason="Chủ đề khớp nhưng chưa đủ dữ liệu định lượng để kết luận — cần rà thủ công.",
            needs_review=True,
        )
    return None  # giá trị trùng khớp → không lệch


def detect_gaps(
    pairs: list[tuple[ProvisionFrame, ProvisionFrame | None, float]],
    superseded_docs: frozenset[str] = frozenset(),
) -> list[Gap]:
    """pairs: mỗi phần tử = (clause thông-tư, ứng viên nội-bộ tốt nhất | None, match_score).
    Trả danh sách gap xếp theo severity giảm dần."""
    sup = set(superseded_docs)
    gaps = [g for (new, internal, score) in pairs
            if (g := classify(new, internal, score, sup)) is not None]
    return sorted(gaps, key=lambda g: (_SEV_ORDER[g.severity], g.needs_review))
