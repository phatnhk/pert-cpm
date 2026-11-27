# -*- coding: utf-8 -*-
"""Tách bảng công việc từ một đoạn văn bản dán vào (đề copy từ Word/PDF/Excel).

Heuristic — KHÔNG bảo đảm đúng 100%; kết quả luôn được đổ vào lưới cho người
dùng soát lại trước khi giải. Nhận diện được các kiểu dòng phổ biến:

    A | Khảo sát yêu cầu | -   | 3 | 5 | 13
    A ; A ; 2 ; 4 ; 6
    A, -, 3, 5, 13
    A<TAB>Khảo sát<TAB>-<TAB>3<TAB>5<TAB>13
    A   A   2   4   6            (cách nhau bằng nhiều khoảng trắng)

Quy tắc: token đầu = mã công việc; 3 số ở cuối = O/M/P (nếu chỉ 1 số ở cuối →
thời gian cố định); token "trước" là token gồm các mã đã xuất hiện hoặc dấu '-'.
"""

from __future__ import annotations

import re

from ..core.model import Activity

_NUM = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_CODE = re.compile(r"^[A-Za-zĐđ]{1,4}\d{0,3}$")
_HEADER_HINT = re.compile(
    r"activity|công việc|cong viec|predecessor|trước|truoc|optimist|pessimist|"
    r"likely|lạc quan|lac quan|bi quan|khả dĩ|kha di|thời gian|thoi gian|estimate|"
    r"\bo\b.*\bm\b.*\bp\b",
    re.IGNORECASE,
)


def _to_num(tok: str):
    return float(tok.replace(",", ".")) if _NUM.match(tok) else None


def _split_row(line: str) -> list[str]:
    for sep in ("\t", "|", ";"):
        if sep in line:
            return [c.strip() for c in line.split(sep) if c.strip() != ""]
    if "," in line and line.count(",") >= 2:
        return [c.strip() for c in line.split(",") if c.strip() != ""]
    return [c for c in re.split(r"\s{2,}|\s+", line.strip()) if c]


def parse(text: str) -> list[Activity]:
    raw_lines = [ln for ln in text.splitlines() if ln.strip()]
    rows = []
    for ln in raw_lines:
        cells = _split_row(ln)
        if len(cells) < 2:
            continue
        if not _CODE.match(cells[0]):
            continue  # bỏ dòng tiêu đề / dòng mô tả
        if _HEADER_HINT.search(ln) and not any(_to_num(c) is not None for c in cells[1:]):
            continue
        rows.append(cells)

    known_codes = {r[0] for r in rows}
    activities: list[Activity] = []

    for cells in rows:
        code = cells[0]
        rest = cells[1:]

        # gom các số ở cuối
        trailing_nums: list[float] = []
        while rest and _to_num(rest[-1]) is not None:
            trailing_nums.insert(0, _to_num(rest.pop()))

        # token "trước": token còn lại mà mọi phần tử là mã đã biết, hoặc là '-'
        preds: list[str] = []
        desc_tokens: list[str] = []
        for tok in rest:
            bits = [b.strip() for b in re.split(r"[,;/]| and | & | và ", tok) if b.strip()]
            if tok in ("-", "--", "—", "–") or (bits and all(b in known_codes for b in bits)):
                preds.extend(b for b in bits if b in known_codes)
            else:
                desc_tokens.append(tok)

        desc = " ".join(desc_tokens).strip()

        if len(trailing_nums) >= 3:
            o, m, p = trailing_nums[-3], trailing_nums[-2], trailing_nums[-1]
            activities.append(Activity(code=code, desc=desc, preds=preds, o=o, m=m, p=p))
        elif len(trailing_nums) == 1:
            activities.append(Activity(code=code, desc=desc, preds=preds,
                                       fixed_duration=trailing_nums[0]))
        else:
            activities.append(Activity(code=code, desc=desc, preds=preds))

    return activities
