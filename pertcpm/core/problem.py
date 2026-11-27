# -*- coding: utf-8 -*-
"""Một file đề có thể chứa NHIỀU bài (Câu 1, Câu 2, …).

:class:`Problem` gói một bài: tiêu đề, lời đề, các ý yêu cầu, bảng công việc và
tùy chọn giải riêng của bài đó (số chữ số làm tròn, ngày khởi động, lịch).
:func:`solve_all` giải lần lượt từng bài; bài nào lỗi thì ghi lỗi vào bài đó và
vẫn giải tiếp các bài sau.

Định dạng JSON nhiều bài (``examples/*.json``)::

    {"problems": [
        {"title": "Câu 1", "statement": "...", "requirements": ["...", "..."],
         "options": {"decimals": 0, "start_date": "2026-09-08", "calendar": "5day"},
         "activities": [{"code": "A", "preds": [], "o": 4, "m": 8, "p": 12}, ...]},
        ...
    ]}

Một mảng JSON trơn (định dạng cũ) vẫn được hiểu là một bài duy nhất.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Callable

from .model import Activity, activities_from_records


@dataclass
class Problem:
    title: str = "Bài 1"
    statement: str = ""
    requirements: list[str] = field(default_factory=list)
    activities: list[Activity] = field(default_factory=list)
    # tùy chọn riêng của bài: decimals / start_date (datetime.date) / calendar.
    # Khóa nào vắng thì dùng giá trị đang đặt trên giao diện.
    options: dict = field(default_factory=dict)
    source: str = ""                 # vd "bảng 2 trong file .docx"
    warnings: list[str] = field(default_factory=list)

    @property
    def has_pert(self) -> bool:
        return any(a.has_omp for a in self.activities)

    @property
    def kind(self) -> str:
        if not self.activities:
            return "chưa có bảng"
        return "PERT + CPM" if self.has_pert else "CPM"

    def summary(self) -> str:
        """Một dòng ngắn cho danh sách bài, vd 'Câu 1 · PERT + CPM · 8 CV'."""
        return "%s · %s · %d CV" % (self.title, self.kind, len(self.activities))

    # ------------------------------------------------------------------ JSON
    def to_dict(self) -> dict:
        opts = dict(self.options)
        if isinstance(opts.get("start_date"), datetime.date):
            opts["start_date"] = opts["start_date"].isoformat()
        return {
            "title": self.title, "statement": self.statement,
            "requirements": list(self.requirements), "options": opts,
            "activities": [a.to_dict() for a in self.activities],
        }

    @classmethod
    def from_dict(cls, d: dict, index: int = 1) -> "Problem":
        opts = dict(d.get("options") or {})
        sd = opts.get("start_date")
        if isinstance(sd, str) and sd:
            try:
                opts["start_date"] = datetime.date.fromisoformat(sd)
            except ValueError:
                opts.pop("start_date", None)
        return cls(
            title=str(d.get("title") or "Bài %d" % index),
            statement=str(d.get("statement") or ""),
            requirements=[str(x) for x in (d.get("requirements") or [])],
            activities=activities_from_records(list(d.get("activities") or [])),
            options=opts,
        )


def problems_from_json(data) -> list[Problem]:
    """Nhận cả định dạng nhiều bài ({"problems": [...]}) lẫn mảng công việc cũ."""
    if isinstance(data, dict) and "problems" in data:
        return [Problem.from_dict(p, i) for i, p in enumerate(data["problems"], 1)]
    if isinstance(data, dict) and "activities" in data:
        return [Problem.from_dict(data)]
    if isinstance(data, list):
        if data and isinstance(data[0], dict) and "activities" in data[0]:
            return [Problem.from_dict(p, i) for i, p in enumerate(data, 1)]
        return [Problem(title="Bài 1", activities=activities_from_records(data))]
    raise ValueError("JSON không đúng định dạng: cần một mảng công việc hoặc {\"problems\": [...]}.")


def problems_to_json(problems: list[Problem]) -> dict:
    return {"problems": [p.to_dict() for p in problems]}


# --------------------------------------------------------------------------- #
#  Đọc tùy chọn từ lời đề
# --------------------------------------------------------------------------- #
_RE_DECIMALS = re.compile(
    r"làm\s+tròn\s*(?:đến|tới|lấy)?\s*(\d)\s*(?:chữ\s*số|số)\s*(?:thập\s*phân|lẻ)?", re.I)
_RE_INTEGER = re.compile(r"làm\s+tròn\s*(?:đến|tới|thành|về)?\s*(?:số\s+nguyên|hàng\s+đơn\s+vị)", re.I)
_RE_DECIMALS_EN = re.compile(r"round(?:ed)?\s+to\s+(\d)\s+decimal", re.I)
_RE_DATE = re.compile(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})")
_RE_START_CTX = re.compile(r"bắt\s*đầu|khởi\s*(?:công|động|đầu)|triển\s*khai\s*(?:từ|vào)|start", re.I)
_RE_7DAY = re.compile(r"làm\s+(?:việc\s+)?cả\s+tuần|7\s*ngày\s*/\s*tuần|kể\s+cả\s+(?:thứ\s*7|t7|chủ\s*nhật)", re.I)
_RE_5DAY = re.compile(r"nghỉ\s+(?:thứ\s*7|t7|chủ\s*nhật|cuối\s+tuần)|5\s*ngày\s*/\s*tuần", re.I)


def options_from_text(text: str) -> dict:
    """Suy ra tùy chọn giải từ lời đề: số chữ số làm tròn, ngày khởi động, lịch."""
    opts: dict = {}
    m = _RE_DECIMALS.search(text) or _RE_DECIMALS_EN.search(text)
    if m:
        opts["decimals"] = max(0, min(3, int(m.group(1))))
    elif _RE_INTEGER.search(text):
        opts["decimals"] = 0

    for m in _RE_DATE.finditer(text):
        ctx = text[max(0, m.start() - 60): m.start()]
        if _RE_START_CTX.search(ctx):
            d, mo, y = (int(g) for g in m.groups())
            try:
                opts["start_date"] = datetime.date(y, mo, d)
                break
            except ValueError:
                continue

    if _RE_7DAY.search(text):
        opts["calendar"] = "7day"
    elif _RE_5DAY.search(text):
        opts["calendar"] = "5day"
    return opts


# --------------------------------------------------------------------------- #
#  Giải nhiều bài
# --------------------------------------------------------------------------- #
@dataclass
class ProblemResult:
    problem: Problem
    bundle: object | None = None      # SolutionBundle
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.bundle is not None


def merged_options(problem: Problem, defaults: dict) -> dict:
    opts = {"decimals": 0, "start_date": None, "calendar": "5day"}
    opts.update({k: v for k, v in (defaults or {}).items() if k in opts})
    opts.update({k: v for k, v in problem.options.items() if k in opts})
    return opts


def solve_problem(problem: Problem, defaults: dict | None = None):
    from .solve import solve

    if not problem.activities:
        raise ValueError("%s chưa có bảng công việc." % problem.title)
    o = merged_options(problem, defaults or {})
    return solve(problem.activities, o["decimals"], o["start_date"], o["calendar"])


def solve_all(
    problems: list[Problem],
    defaults: dict | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> list[ProblemResult]:
    """Giải lần lượt; lỗi ở một bài không chặn các bài sau."""
    out: list[ProblemResult] = []
    for i, p in enumerate(problems):
        if progress:
            progress(i, len(problems), p.title)
        try:
            out.append(ProblemResult(p, bundle=solve_problem(p, defaults)))
        except Exception as e:  # noqa: BLE001 - lỗi từng bài báo riêng
            out.append(ProblemResult(p, error=str(e)))
    if progress:
        progress(len(problems), len(problems), "")
    return out
