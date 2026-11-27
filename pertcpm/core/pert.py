# -*- coding: utf-8 -*-
"""Ước lượng thời gian kỳ vọng theo PERT.

Port từ ``~/.claude/skills/pert-estimate/scripts/pert_calc.py`` — bỏ argparse/print,
chỉ giữ phần tính, trả về danh sách dict để tầng UI/soạn lời giải dùng lại.

Công thức (BaiGiangQTvaPTDAPM.pdf):
    TE   = (O + 4*M + P) / 6
    Var  = ((P - O) / 6) ** 2
    Std  = (P - O) / 6
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .model import Activity


def round_half_up(x: float, decimals: int = 0) -> float:
    """Làm tròn kiểu bài giảng: .5 luôn làm tròn LÊN (4,5 → 5).

    ``round()`` của Python làm tròn về số chẵn (4,5 → 4; 5,5 → 6) — sai với cách
    chấm bài. Đi qua ``repr`` rút gọn để 2.675 (thực ra 2.67499…) vẫn ra 2.68.
    """
    q = Decimal(1).scaleb(-int(decimals))
    return float(Decimal(repr(round(float(x), 12))).quantize(q, rounding=ROUND_HALF_UP))


def compute_pert(activities: list[Activity], decimals: int = 0) -> list[dict]:
    """Trả về một dòng kết quả cho mỗi công việc có đủ O/M/P.

    Mỗi dòng: code, preds, o, m, p, te_raw, te (đã làm tròn), variance, stdev.
    TE làm tròn theo kiểu .5 lên (:func:`round_half_up`).
    Giữ ``te_raw`` chưa làm tròn để bước xác suất/phương sai về sau không cộng dồn sai số.
    """
    rows = []
    for a in activities:
        if not a.has_omp:
            continue
        o, m, p = float(a.o), float(a.m), float(a.p)
        te_raw = (o + 4 * m + p) / 6.0
        te = round_half_up(te_raw, decimals)
        if decimals == 0:
            te = int(te)
        variance = ((p - o) / 6.0) ** 2
        rows.append({
            "code": a.code,
            "preds": list(a.preds),
            "o": o, "m": m, "p": p,
            "te_raw": te_raw,
            "te": te,
            "variance": variance,
            "stdev": variance ** 0.5,
        })
    return rows


def durations_by_code(activities: list[Activity], decimals: int = 0) -> dict[str, float]:
    """Bảng tra thời gian dùng cho CPM: TE (nếu có O/M/P) hoặc fixed_duration.

    Ném ValueError nếu một công việc không có cách nào suy ra thời gian.
    """
    pert_rows = {r["code"]: r for r in compute_pert(activities, decimals)}
    out: dict[str, float] = {}
    for a in activities:
        if a.code in pert_rows:
            out[a.code] = pert_rows[a.code]["te"]
        elif a.fixed_duration is not None:
            out[a.code] = a.fixed_duration
        else:
            raise ValueError(
                "Công việc %r không có O/M/P và cũng không có cột thời gian cố định." % a.code
            )
    return out


def has_any_omp(activities: list[Activity]) -> bool:
    return any(a.has_omp for a in activities)
