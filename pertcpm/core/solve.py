# -*- coding: utf-8 -*-
"""Điều phối: danh sách Activity -> lời giải hoàn chỉnh (SolutionBundle).

Tương ứng skill "bai-tap-cpm-pert": PERT -> map TE làm duration -> CPM -> Gantt + sơ đồ AON/AOA,
tùy chọn đối chiếu Microsoft Project. Chạy được như CLI để kiểm thử nhanh:

    python -m pertcpm.core.solve examples/de1_dat-lich-kham.json --start-date 2026-09-08
    python -m pertcpm.core.solve examples/de3_hai-bai.json        # nhiều bài
    python -m pertcpm.core.solve de-thi.docx                       # đọc mọi Câu trong file Word
"""

from __future__ import annotations

import datetime
import json
import sys
from dataclasses import dataclass, field

from . import aoa as aoa_mod
from . import aon as aon_mod
from . import cpm as cpm_mod
from . import gantt as gantt_mod
from . import msproject as mspj_mod
from . import pert as pert_mod
from .model import Activity


@dataclass
class SolutionBundle:
    activities: list[Activity]
    decimals: int = 0
    start_date: datetime.date | None = None
    calendar: str = "5day"

    has_pert: bool = False
    pert_rows: list[dict] = field(default_factory=list)
    durations: dict = field(default_factory=dict)
    cpm: dict = field(default_factory=dict)
    gantt_png: bytes = b""
    aon_png: bytes = b""
    aoa: dict = field(default_factory=dict)
    aoa_png: bytes = b""
    com_report: dict | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def project_duration(self) -> float:
        return self.cpm.get("project_duration", 0.0)

    @property
    def critical_path(self) -> list[str]:
        """Mọi công việc găng theo ES — KHÔNG phải một chuỗi nếu có nhánh; xem critical_paths."""
        return self.cpm.get("critical_path", [])

    @property
    def critical_paths(self) -> list[list[str]]:
        return self.cpm.get("critical_paths", [])

    def critical_paths_text(self, arrow: str = " → ") -> str:
        return cpm_mod.format_critical_paths(self.critical_paths, arrow)


def solve(
    activities: list[Activity],
    decimals: int = 0,
    start_date: datetime.date | None = None,
    calendar: str = "5day",
    try_com: bool = False,
    com_out_mpp: str | None = None,
) -> SolutionBundle:
    if not activities:
        raise ValueError("Bảng công việc rỗng.")
    _validate_codes(activities)

    b = SolutionBundle(activities=activities, decimals=decimals,
                       start_date=start_date, calendar=calendar)

    b.has_pert = pert_mod.has_any_omp(activities)
    b.pert_rows = pert_mod.compute_pert(activities, decimals) if b.has_pert else []
    b.durations = pert_mod.durations_by_code(activities, decimals)

    b.cpm = cpm_mod.schedule(activities, b.durations, start_date, calendar)

    title = "Biểu đồ Gantt — phương thức triển khai sớm (ASAP)"
    b.gantt_png = gantt_mod.render_png_bytes(b.cpm["rows"], title=title)

    try:
        b.aon_png = aon_mod.render_png_bytes(
            b.cpm["rows"], title="Sơ đồ mạng AON (công việc trên nút)")
    except Exception as e:  # noqa: BLE001 - chỉ là phần hiển thị thêm
        b.aon_png = b""
        b.warnings.append("Không vẽ được sơ đồ AON: %s" % e)

    try:
        b.aoa = aoa_mod.build_aoa(b.cpm["rows"])
        b.aoa_png = aoa_mod.render_png_bytes(b.aoa, title="Sơ đồ mạng AOA (công việc trên mũi tên)")
    except Exception as e:  # noqa: BLE001 - AOA chỉ là phần hiển thị thêm
        b.aoa, b.aoa_png = {}, b""
        b.warnings.append("Không dựng được sơ đồ AOA: %s" % e)

    if try_com:
        ok, _ = mspj_mod.available()
        if ok:
            try:
                tasks = _tasks_for_com(activities, b.durations)
                b.com_report = mspj_mod.compute_via_msproject(
                    tasks, start_date=start_date, calendar=calendar, out_mpp=com_out_mpp)
                b.warnings += mspj_mod.cross_check(b.cpm, b.com_report, calendar)
            except Exception as e:
                b.warnings.append("Không điều khiển được Microsoft Project qua COM: %s" % e)
        else:
            b.warnings.append("Bỏ qua đối chiếu Microsoft Project: %s" % mspj_mod.available()[1])

    return b


def _validate_codes(activities: list[Activity]) -> None:
    seen = set()
    for a in activities:
        if not a.code or a.code == "?":
            raise ValueError("Có công việc thiếu mã.")
        if a.code in seen:
            raise ValueError("Mã công việc %r bị trùng." % a.code)
        seen.add(a.code)


def _tasks_for_com(activities: list[Activity], durations: dict) -> list[dict]:
    index = {a.code: i for i, a in enumerate(activities)}
    out = []
    for a in activities:
        out.append({
            "name": a.code,
            "duration_days": durations[a.code],
            "predecessors": [index[p] + 1 for p in a.preds],
        })
    return out


# --------------------------------------------------------------------------- #
#  CLI kiểm thử
# --------------------------------------------------------------------------- #
def _main(argv=None) -> int:
    import argparse
    import os

    from .problem import merged_options, problems_from_json

    try:  # console Windows hay là cp1252 — ép UTF-8 để in được tiếng Việt
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(
        description="Giải đề PERT+CPM từ file .json (một hay nhiều bài) hoặc .docx (nhiều bài).")
    ap.add_argument("file", help="file .json (mảng công việc hoặc {\"problems\": [...]}) hoặc .docx")
    ap.add_argument("--decimals", type=int, default=None,
                    help="số chữ số làm tròn TE (mặc định: theo đề, không có thì 0)")
    ap.add_argument("--start-date", default=None, help="YYYY-MM-DD")
    ap.add_argument("--calendar", choices=["5day", "7day"], default=None)
    ap.add_argument("--com", action="store_true", help="thử đối chiếu Microsoft Project")
    ap.add_argument("--gantt-out", default=None, help="lưu ảnh Gantt ra đường dẫn này")
    ap.add_argument("--aon-out", default=None, help="lưu ảnh sơ đồ AON ra đường dẫn này")
    ap.add_argument("--aoa-out", default=None, help="lưu ảnh sơ đồ AOA ra đường dẫn này")
    args = ap.parse_args(argv)

    if args.file.lower().endswith(".docx"):
        from ..ingest import parse_docx
        problems = parse_docx.extract_problems(args.file).problems
    else:
        with open(args.file, encoding="utf-8") as f:
            problems = problems_from_json(json.load(f))

    cli_opts = {}
    if args.decimals is not None:
        cli_opts["decimals"] = args.decimals
    if args.start_date:
        cli_opts["start_date"] = datetime.date.fromisoformat(args.start_date)
    if args.calendar:
        cli_opts["calendar"] = args.calendar

    multi = len(problems) > 1
    for k, p in enumerate(problems, 1):
        if multi:
            print("\n" + "=" * 70 + "\n%s\n" % p.title + "=" * 70)
            if p.statement:
                print(p.statement)
        if not p.activities:
            print("[!] %s không có bảng công việc — bỏ qua." % p.title)
            continue
        o = merged_options(p, {})
        o.update(cli_opts)            # tham số dòng lệnh ưu tiên hơn lời đề
        try:
            b = solve(p.activities, o["decimals"], o["start_date"], o["calendar"], try_com=args.com)
        except ValueError as e:
            print("[!] Không giải được %s: %s" % (p.title, e))
            continue
        suffix = "_%d" % k if multi else ""
        _print_bundle(b)
        for path, data, label in ((args.gantt_out, b.gantt_png, "Gantt"),
                                  (args.aon_out, b.aon_png, "sơ đồ AON"),
                                  (args.aoa_out, b.aoa_png, "sơ đồ AOA")):
            if path and data:
                root, ext = os.path.splitext(path)
                out = root + suffix + (ext or ".png")
                with open(out, "wb") as f:
                    f.write(data)
                print("Đã lưu %s: %s" % (label, out))
    return 0


def _print_bundle(b: SolutionBundle) -> None:
    if b.has_pert:
        print("== PERT ==")
        print("%-6s %5s %5s %5s %12s %6s %9s" % ("CV", "O", "M", "P", "(O+4M+P)/6", "TE", "Var"))
        for r in b.pert_rows:
            print("%-6s %5g %5g %5g %12.4f %6s %9.4f"
                  % (r["code"], r["o"], r["m"], r["p"], r["te_raw"], r["te"], r["variance"]))
        print()

    print("== CPM (ASAP) ==")
    print("%-6s %6s %6s %6s %6s %6s %9s %6s" % ("CV", "T", "ES", "EF", "LS", "LF", "Dự phòng", "Găng"))
    for r in b.cpm["rows"]:
        print("%-6s %6g %6g %6g %6g %6g %9g %6s"
              % (r["name"], r["duration_days"], r["es"], r["ef"], r["ls"], r["lf"],
                 r["total_slack_days"], "x" if r["critical"] else ""))
    print("\nĐường găng:", b.critical_paths_text(" -> "))
    print("Tổng thời gian dự án: %g ngày làm việc" % b.project_duration)
    if b.cpm["finish_date"]:
        print("Ngày hoàn thành: %s (%s)" % (b.cpm["finish_date"].isoformat(), b.cpm["finish_weekday"]))
    if b.aoa:
        print("Sơ đồ AOA: %d sự kiện, %d công việc giả"
              % (len(b.aoa["nodes"]), b.aoa["n_dummies"]))
    for w in b.warnings:
        print("[!]", w)


if __name__ == "__main__":
    sys.exit(_main())
