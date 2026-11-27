# -*- coding: utf-8 -*-
"""Lịch CPM theo phương thức triển khai sớm (ASAP, AON).

Port từ ``~/.claude/skills/msproject-cpm/scripts/cpm_fallback.py``. Giữ nguyên
``compute_cpm(tasks)`` với đúng định dạng input (predecessors = số thứ tự 1-based)
để có thể đối chiếu chéo với đường COM Microsoft Project.

Công thức (BaiGiangQTvaPTDAPM.pdf, mục AON):
    ES = MAX(EF các công việc trước)     EF = ES + Duration
    LF = MIN(LS các công việc sau)       LS = LF - Duration
    Float = LS - ES = LF - EF            Công việc găng: Float = 0
"""

from __future__ import annotations

import datetime

from .model import Activity


# --------------------------------------------------------------------------- #
#  Lõi CPM — giữ nguyên chữ ký của cpm_fallback.py để đối chiếu chéo được
# --------------------------------------------------------------------------- #
def compute_cpm(tasks: list[dict]) -> tuple[list[dict], float]:
    n = len(tasks)
    names = [t["name"] for t in tasks]
    durations = [float(t["duration_days"]) for t in tasks]
    preds = [[p - 1 for p in (t.get("predecessors") or [])] for t in tasks]
    succs = [[] for _ in range(n)]
    for i, pl in enumerate(preds):
        for p in pl:
            succs[p].append(i)

    es = [0.0] * n
    ef = [0.0] * n
    for i in range(n):
        es[i] = max((ef[p] for p in preds[i]), default=0.0)
        ef[i] = es[i] + durations[i]

    project_duration = max(ef) if ef else 0.0

    lf = [0.0] * n
    ls = [0.0] * n
    for i in range(n - 1, -1, -1):
        lf[i] = min((ls[s] for s in succs[i]), default=project_duration)
        ls[i] = lf[i] - durations[i]

    results = []
    for i in range(n):
        float_i = ls[i] - es[i]
        results.append({
            "name": names[i],
            "duration_days": durations[i],
            "start": es[i],
            "finish": ef[i],
            "es": es[i], "ef": ef[i],
            "ls": ls[i], "lf": lf[i],
            "total_slack_days": float_i,
            "critical": abs(float_i) < 1e-9,
            "pred_idx": list(preds[i]),
            "succ_idx": list(succs[i]),
        })
    return results, project_duration


def _is_workday(d: datetime.date, calendar: str) -> bool:
    return calendar == "7day" or d.weekday() < 5


def nth_working_day(project_start: datetime.date, n: int, calendar: str) -> datetime.date:
    d = project_start
    while not _is_workday(d, calendar):
        d += datetime.timedelta(days=1)
    count = 0
    while count < n:
        d += datetime.timedelta(days=1)
        if _is_workday(d, calendar):
            count += 1
    return d


def add_calendar_dates(results, project_duration, start_date, calendar="5day"):
    """Bổ sung start_date/finish_date (ISO) cho từng công việc, trả về ngày hoàn thành dự án."""
    for r in results:
        s = int(round(r["start"]))
        dur = max(1, int(round(r["duration_days"])))
        r["start_date"] = nth_working_day(start_date, s, calendar).isoformat()
        r["finish_date"] = nth_working_day(start_date, s + dur - 1, calendar).isoformat()
    return nth_working_day(start_date, max(1, int(round(project_duration))) - 1, calendar)


# --------------------------------------------------------------------------- #
#  Tầng cao — làm việc trực tiếp với Activity + bảng thời gian theo mã
# --------------------------------------------------------------------------- #
WEEKDAY_VI = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]


def schedule(
    activities: list[Activity],
    durations: dict[str, float],
    start_date: datetime.date | None = None,
    calendar: str = "5day",
) -> dict:
    """Chạy CPM cho danh sách Activity.

    Trả về dict:
        rows            : list, mỗi phần tử là kết quả 1 công việc (kèm 'preds'/'succs' theo MÃ)
        project_duration: tổng thời gian (ngày làm việc)
        critical_path   : list mã mọi công việc găng, theo ES (giữ cho tương thích)
        critical_paths  : list các đường găng đầy đủ, mỗi đường là list mã nối tiếp
                          (có nhánh thì có nhiều đường, ví dụ A→C→E→G và A→C→E→H)
        finish_date     : datetime.date | None
        finish_weekday  : tên thứ tiếng Việt | None
    """
    codes = [a.code for a in activities]
    index = {c: i for i, c in enumerate(codes)}

    tasks = []
    for a in activities:
        pred_nums = []
        for pc in a.preds:
            if pc not in index:
                raise ValueError("Công việc %r tham chiếu tới %r không có trong bảng." % (a.code, pc))
            if index[pc] >= index[a.code]:
                raise ValueError(
                    "Công việc %r đứng trước %r trong bảng — hãy sắp xếp để mọi công việc "
                    "chỉ phụ thuộc công việc đã xuất hiện trước nó." % (pc, a.code)
                )
            pred_nums.append(index[pc] + 1)
        tasks.append({"name": a.code, "duration_days": durations[a.code], "predecessors": pred_nums})

    results, project_duration = compute_cpm(tasks)

    for r in results:
        r["preds"] = [codes[i] for i in r["pred_idx"]]
        r["succs"] = [codes[i] for i in r["succ_idx"]]

    finish_date = None
    finish_weekday = None
    if start_date is not None:
        finish_date = add_calendar_dates(results, project_duration, start_date, calendar)
        finish_weekday = WEEKDAY_VI[finish_date.weekday()]

    critical_path = _order_critical_path(results)
    critical_paths = enumerate_critical_paths(results, project_duration)

    return {
        "rows": results,
        "project_duration": project_duration,
        "critical_path": critical_path,
        "critical_paths": critical_paths,
        "finish_date": finish_date,
        "finish_weekday": finish_weekday,
        "calendar": calendar,
        "start_date": start_date,
    }


def _order_critical_path(results: list[dict]) -> list[str]:
    """Sắp các công việc găng theo ES tăng dần rồi nối lại thành chuỗi có quan hệ trước–sau."""
    crit = sorted((r for r in results if r["critical"]), key=lambda r: (r["es"], r["ef"]))
    return [r["name"] for r in crit]


def enumerate_critical_paths(results: list[dict], project_duration: float,
                             limit: int = 50) -> list[list[str]]:
    """Liệt kê mọi đường găng từ đầu tới cuối dự án.

    Một đường găng là chuỗi công việc găng nối tiếp nhau mà không có khe hở:
    công việc đầu có ES = 0, mỗi bước EF(trước) = ES(sau), công việc cuối có
    EF = thời gian dự án. Giới hạn ``limit`` đường để tránh bùng nổ tổ hợp.
    """
    names = [r["name"] for r in results]
    crit = {i for i, r in enumerate(results) if r["critical"]}
    paths: list[list[str]] = []

    def walk(i: int, acc: list[int]):
        if len(paths) >= limit:
            return
        r = results[i]
        nxt = [s for s in r["succ_idx"]
               if s in crit and abs(results[s]["es"] - r["ef"]) < 1e-9]
        if not nxt:
            if abs(r["ef"] - project_duration) < 1e-9:
                paths.append([names[k] for k in acc])
            return
        for s in nxt:
            walk(s, acc + [s])

    starts = [i for i in sorted(crit) if abs(results[i]["es"]) < 1e-9]
    for i in starts:
        walk(i, [i])
    return paths


def format_critical_paths(paths: list[list[str]], arrow: str = " → ") -> str:
    """'A → B → D' hoặc 'A → C → E → G ; A → C → E → H' khi có nhiều đường."""
    if not paths:
        return "—"
    return " ; ".join(arrow.join(p) for p in paths)
