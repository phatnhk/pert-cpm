# -*- coding: utf-8 -*-
"""Đường tính CPM thứ hai: điều khiển THẬT Microsoft Project qua COM automation.

Port thu gọn từ ``~/.claude/skills/msproject-cpm/scripts/msproject_com.py``. Chỉ
dùng để ĐỐI CHIẾU với CPM thuần Python — nguyên tắc của bộ skill: nơi có hai
đường tính độc lập thì chạy cả hai và cho thấy trùng khớp.

Mọi thứ bọc trong try/except: máy không có Microsoft Project / chưa cài pywin32
thì :func:`available` trả False và app vẫn chạy bình thường với đường Python.

AN TOÀN (đã sửa 2026-09-07):
  * ``DispatchEx`` — LUÔN mở một TIẾN TRÌNH Microsoft Project RIÊNG, không bám
    vào Project người dùng đang mở (``Dispatch`` cũ bám vào phiên đang chạy, rồi
    ``Quit`` tắt luôn Project của họ + mất dữ liệu chưa lưu).
  * Tắt Planning Wizard + mọi hộp thoại/thông báo lịch — nếu không, hộp thoại
    modal hiện trên cửa sổ ẩn (``Visible = False``) làm treo vô hạn.
  * ``Calculation = manual`` khi thêm task, tính một lần ở cuối.
  * Ngày truyền bằng ĐỐI TƯỢNG datetime (COM tự quy đổi, độc lập locale) — KHÔNG
    dùng ``strftime("%m/%d/%Y")`` (máy để định dạng dd/MM/yyyy sẽ hiểu 09/08 =
    9 tháng 8, lệch cả tháng).
  * ``pythoncom.CoInitialize`` — bắt buộc khi hàm này chạy trong QThread.
  * Thời lượng 1 ngày lấy theo ``HoursPerDay`` thật của dự án, không cứng 480'.
"""

from __future__ import annotations

import datetime

_PJ_MANUAL = 0        # pjManual
_PJ_AUTOMATIC = 1     # pjAutomatic


def available() -> tuple[bool, str]:
    """(dùng được?, lý do). Không khởi động Project, chỉ kiểm tra import được pywin32."""
    try:
        import win32com.client  # noqa: F401
        import pythoncom  # noqa: F401
    except Exception as e:  # pragma: no cover - phụ thuộc máy
        return False, "Chưa cài pywin32 (%s)." % e
    return True, "pywin32 sẵn sàng (sẽ thử khởi động Microsoft Project khi giải)."


def _to_com_datetime(d: datetime.date) -> datetime.datetime:
    """date -> datetime lúc 08:00. pywin32 tự quy đổi datetime -> VT_DATE (một số
    thực), KHÔNG qua chuỗi nên không phụ thuộc định dạng ngày của máy."""
    return datetime.datetime(d.year, d.month, d.day, 8, 0, 0)


def _silence_wizards(app) -> None:
    """Tắt mọi hộp thoại/wizard có thể chặn phiên ẩn. Từng version có/không có
    từng thuộc tính nên bọc riêng từng cái."""
    for name, value in (
        ("DisplayAlerts", False),
        ("DisplayPlanningWizard", False),
        ("DisplayScheduleMessages", False),
        ("DisplayWizardErrors", False),
        ("DisplayWizardScheduling", False),
        ("DisplayWizardUsage", False),
        ("AskToUpdateLinks", False),
        ("DisplayNewFeatures", False),
        ("ShowWelcome", False),
    ):
        try:
            setattr(app, name, value)
        except Exception:
            pass


def compute_via_msproject(
    tasks: list[dict],
    start_date: datetime.date | None = None,
    calendar: str = "5day",
    out_mpp: str | None = None,
) -> dict:
    """tasks: [{name, duration_days, predecessors:[1-based int]}]. Ném Exception nếu COM lỗi.

    LUÔN chạy trong tiến trình Project riêng (DispatchEx) và Quit(0) ở cuối nên
    an toàn với Project người dùng đang mở.
    """
    import pythoncom
    import win32com.client as win32

    pythoncom.CoInitialize()          # cần khi gọi từ QThread; trên main thread vô hại
    app = None
    try:
        # DispatchEx = ép tiến trình out-of-process MỚI, không bám phiên đang chạy
        app = win32.DispatchEx("MSProject.Application")
        try:
            app.Visible = False
        except Exception:
            pass
        _silence_wizards(app)

        # GIỮ chế độ tính tự động: ở chế độ pjManual, phép gán
        # ``task.Predecessors = "1,2"`` KHÔNG tạo liên kết (mọi việc cùng bắt
        # đầu ngày 0) — đã kiểm chứng. Hộp thoại Planning Wizard đã bị tắt ở
        # :func:`_silence_wizards` nên auto-calc không gây treo.
        try:
            app.Calculation = _PJ_AUTOMATIC
        except Exception:
            pass

        app.FileNew()
        proj = app.ActiveProject

        try:
            proj.ScheduleFromStart = True
        except Exception:
            pass

        if start_date is not None:
            dt = _to_com_datetime(start_date)
            try:
                proj.ProjectStart = dt
            except Exception:
                try:
                    app.ProjectSummaryInfo(StartDate=dt)
                except Exception:
                    pass

        if calendar == "7day":
            try:
                for day in range(1, 8):
                    app.BaseCalendarEditDays(
                        Calendar="Standard", FromDay=day, ToDay=day,
                        Working=True, Shift1="8:00 AM-12:00 PM", Shift2="1:00 PM-5:00 PM")
            except Exception:
                pass

        # số phút = 1 "ngày" theo đúng lịch của dự án (mặc định 8h = 480')
        try:
            mins_per_day = float(proj.HoursPerDay) * 60.0
            if mins_per_day <= 0:
                mins_per_day = 480.0
        except Exception:
            mins_per_day = 480.0

        for t in tasks:
            task = proj.Tasks.Add(t["name"])
            task.Duration = int(round(float(t["duration_days"]) * mins_per_day))
            preds = t.get("predecessors") or []
            if preds:
                task.Predecessors = ",".join(str(p) for p in preds)

        try:
            app.CalculateProject()
        except Exception:
            pass

        rows = []
        for i in range(1, proj.Tasks.Count + 1):
            task = proj.Tasks(i)
            if task is None:
                continue
            rows.append({
                "name": task.Name,
                "duration_days": task.Duration / mins_per_day,
                "start": _com_date(task.Start),
                "finish": _com_date(task.Finish),
                "total_slack_days": task.TotalSlack / mins_per_day,
                "critical": bool(task.Critical),
            })

        report = {
            "project_start": _com_date(proj.ProjectStart),
            "project_finish": _com_date(proj.ProjectFinish),
            "mins_per_day": mins_per_day,
            "tasks": rows,
        }
        if out_mpp:
            try:
                proj.SaveAs(out_mpp)
                report["mpp_path"] = out_mpp
            except Exception:
                pass

        return report
    finally:
        if app is not None:
            try:
                app.Quit(0)  # 0 = pjDoNotSave — an toàn vì đây là tiến trình riêng
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _com_date(v):
    """pywintypes.datetime -> datetime.datetime NAIVE theo giờ ĐỊA PHƯƠNG.

    MS Project trả ngày dạng pywintypes.datetime CÓ tzinfo (UTC); nếu chỉ lấy
    thẳng ``v.year/v.month/v.day`` sẽ ra ngày/giờ UTC (08:00 giờ VN hiện thành
    01:00, có thể lệch NGÀY khi gần nửa đêm). Quy về giờ địa phương trước."""
    try:
        if getattr(v, "tzinfo", None) is not None:
            v = v.astimezone()  # -> giờ địa phương
        return datetime.datetime(
            v.year, v.month, v.day,
            getattr(v, "hour", 0), getattr(v, "minute", 0))
    except Exception:
        return v


def cross_check(python_result: dict, com_report: dict, calendar: str = "5day") -> list[str]:
    """So khớp giữa hai đường. Trả về danh sách cảnh báo (rỗng = khớp)."""
    warnings: list[str] = []

    # 1) Đường găng — tín hiệu chính
    py_crit = set(python_result.get("critical_path", []))
    com_crit = {t["name"] for t in com_report.get("tasks", []) if t["critical"]}
    if py_crit and com_crit and py_crit != com_crit:
        warnings.append(
            "Đường găng lệch: Python = {%s}; Project = {%s}."
            % (", ".join(sorted(py_crit)), ", ".join(sorted(com_crit)))
        )

    # 2) Ngày hoàn thành — so trực tiếp theo .date() nếu cả hai đầu có ngày thật
    py_finish = python_result.get("finish_date")
    com_finish = com_report.get("project_finish")
    if isinstance(py_finish, datetime.date) and isinstance(com_finish, datetime.datetime):
        if py_finish != com_finish.date():
            warnings.append(
                "Ngày hoàn thành lệch: Python = %s; Microsoft Project = %s."
                % (py_finish.isoformat(), com_finish.date().isoformat())
            )
    else:
        # 3) Không có mốc ngày -> so tổng số ngày làm việc
        com_days = _com_project_workdays(com_report, calendar)
        py_days = python_result.get("project_duration")
        if com_days is not None and py_days is not None and abs(com_days - py_days) > 0.5:
            warnings.append(
                "Tổng thời gian lệch: CPM Python = %g ngày làm việc, Microsoft Project = %g."
                % (py_days, com_days)
            )
    return warnings


def _com_project_workdays(com_report: dict, calendar: str):
    """Số ngày làm việc từ ProjectStart tới ProjectFinish (bao gồm cả hai đầu)."""
    d0, d1 = com_report.get("project_start"), com_report.get("project_finish")
    if not isinstance(d0, datetime.datetime) or not isinstance(d1, datetime.datetime):
        return None
    d0, d1 = d0.date(), d1.date()
    if d1 < d0:
        return None
    count = 0
    cur = d0
    while cur <= d1:
        if calendar == "7day" or cur.weekday() < 5:
            count += 1
        cur += datetime.timedelta(days=1)
    return count
