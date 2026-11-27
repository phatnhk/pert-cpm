# -*- coding: utf-8 -*-
"""Kiểu dữ liệu chung cho một công việc trong đề bài.

Một "đề" là một danh sách Activity. Có hai khuôn (giống skill bai-tap-cpm-pert):

* Khuôn 1 — có PERT: mỗi công việc có đủ ba mốc O/M/P.
* Khuôn 2 — không PERT: chỉ có một cột thời gian cố định ``fixed_duration``;
  bỏ qua bước PERT, đưa thẳng thời gian đó vào CPM.

``preds`` là danh sách MÃ công việc trước (ví dụ ``["A", "C"]``), không phải số
thứ tự — việc quy đổi sang chỉ số 1-based cho engine CPM do :mod:`pertcpm.core.solve`
đảm nhiệm.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


_EMPTY_PRED = {"", "--", "-", "—", "–", "none", "n/a", "không", "khong"}


def split_preds(raw) -> list[str]:
    """Tách chuỗi 'công việc trước' thành danh sách mã.

    Chấp nhận dấu phân cách , ; / và các từ nối ' and ' / ' & ' / ' và '.
    """
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(p).strip() for p in raw if str(p).strip()]
    t = str(raw).strip()
    if t.lower() in _EMPTY_PRED:
        return []
    parts = re.split(r"[,;/]| and | & | và ", t)
    return [p.strip() for p in parts if p.strip() and p.strip().lower() not in _EMPTY_PRED]


def _to_float(v):
    if v is None or v == "":
        return None
    return float(str(v).strip().replace(",", "."))


@dataclass
class Activity:
    code: str
    desc: str = ""
    preds: list[str] = field(default_factory=list)
    o: float | None = None
    m: float | None = None
    p: float | None = None
    fixed_duration: float | None = None  # dùng khi đề không cho O/M/P

    def __post_init__(self):
        self.code = str(self.code).strip()
        self.desc = str(self.desc or "").strip()
        if not isinstance(self.preds, list):
            self.preds = split_preds(self.preds)
        else:
            self.preds = [str(x).strip() for x in self.preds if str(x).strip()]
        self.o = _to_float(self.o)
        self.m = _to_float(self.m)
        self.p = _to_float(self.p)
        self.fixed_duration = _to_float(self.fixed_duration)

    @property
    def has_omp(self) -> bool:
        return None not in (self.o, self.m, self.p)

    @classmethod
    def from_dict(cls, d: dict) -> "Activity":
        """Nhận cả khóa tiếng Việt lẫn tiếng Anh, cả 'activity'/'name'/'code'."""
        low = {str(k).strip().lower(): v for k, v in d.items()}

        def pick(*keys):
            for k in keys:
                if k in low and low[k] not in (None, ""):
                    return low[k]
            return None

        code = pick("code", "activity", "name", "mã", "ma", "công việc", "cong viec", "id")
        desc = pick("desc", "description", "mô tả", "mo ta", "diễn giải", "dien giai") or ""
        preds = pick("preds", "predecessors", "predecessor", "trước", "truoc",
                     "công việc trước", "cong viec truoc", "pred")
        return cls(
            code=code if code is not None else "?",
            desc=desc,
            preds=split_preds(preds),
            o=pick("o", "opt", "optimistic", "lạc quan", "lac quan"),
            m=pick("m", "ml", "most likely", "normal", "khả dĩ nhất", "kha di nhat", "thường"),
            p=pick("p", "pess", "pessimistic", "bi quan"),
            fixed_duration=pick("fixed_duration", "duration", "duration_days", "thời gian",
                                "thoi gian", "t", "te"),
        )

    def to_dict(self) -> dict:
        return {
            "code": self.code, "desc": self.desc, "preds": list(self.preds),
            "o": self.o, "m": self.m, "p": self.p,
            "fixed_duration": self.fixed_duration,
        }


def activities_from_records(records: list[dict]) -> list[Activity]:
    return [Activity.from_dict(r) for r in records]
