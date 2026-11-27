# -*- coding: utf-8 -*-
"""Sinh "lời giải từng bước" dạng Markdown từ một SolutionBundle.

Tất định, offline — không gọi mô hình. Mọi con số lấy thẳng từ bundle (đã do
:mod:`pertcpm.core.pert` / :mod:`pertcpm.core.cpm` tính), ở đây chỉ trình bày lại
các bước thế số để người học theo dõi được cách ra kết quả.
"""

from __future__ import annotations

import re

from .solve import SolutionBundle


def _fmt(x: float) -> str:
    """Bỏ '.0' cho số nguyên, giữ tối đa 2 chữ số thập phân."""
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return ("%.2f" % x).rstrip("0").rstrip(".")


def build_markdown(b: SolutionBundle, problem=None) -> str:
    """Lời giải một bài. ``problem`` (core.problem.Problem) để in thêm phần Đề bài."""
    title = "# %s — Lời giải chi tiết\n" % problem.title if problem is not None else "# Lời giải chi tiết\n"
    parts: list[str] = [title]
    if problem is not None and (problem.statement or problem.requirements):
        parts.append(_section_problem(b, problem))
    parts.append(_section_input(b))
    if b.has_pert:
        parts.append(_section_pert(b))
    parts.append(_section_forward(b))
    parts.append(_section_backward(b))
    parts.append(_section_slack(b))
    if b.aoa:
        parts.append(_section_aoa(b))
    parts.append(_section_conclusion(b))
    if b.warnings:
        parts.append(_section_warnings(b))
    return "\n\n".join(parts).strip() + "\n"


# --------------------------------------------------------------------------- #
#  Đề bài + chỉ dẫn "ý nào trả lời ở mục nào"
# --------------------------------------------------------------------------- #
def section_numbers(b: SolutionBundle) -> dict:
    n: dict = {"input": 1}
    k = 2
    if b.has_pert:
        n["pert"] = k
        k += 1
    for key in ("forward", "backward", "slack"):
        n[key] = k
        k += 1
    if b.aoa:
        n["aoa"] = k
        k += 1
    n["conclusion"] = k
    return n


# (khóa, mẫu nhận diện trong câu hỏi). "Đường gantt" trong đề thường là gõ nhầm
# của "đường găng", nên xét đường găng TRƯỚC biểu đồ Gantt.
_HINTS = [
    ("pert", r"pert|ước\s*lượng|kỳ\s*vọng|expected"),
    ("cpm", r"bắt\s*đầu\s*sớm|kết\s*thúc\s*muộn|sớm\s*nhất|muộn\s*nhất|\bES\b|\bEF\b|\bLS\b|\bLF\b|"
            r"mạng\s*công\s*việc|\bcpm\b"),
    ("slack", r"dự\s*phòng|slack|float|dự\s*trữ"),
    ("critical", r"đường\s*găng|đường\s*gantt|công\s*việc\s*găng|critical"),
    ("gantt", r"biểu\s*đồ\s*(?:thanh\s*ngang|gantt)|thanh\s*ngang|gantt\s*chart"),
    ("finish", r"hoàn\s*thành|thời\s*gian\s*dự\s*kiến|tổng\s*thời\s*gian"),
    ("aoa", r"\baoa\b|trên\s*mũi\s*tên|sơ\s*đồ\s*mạng|lập\s*mạng"),
    ("aon", r"\baon\b|trên\s*nút"),
    ("msp", r"microsoft\s*project|ms\s*project"),
]


def requirement_hints(b: SolutionBundle, requirement: str) -> list[str]:
    n = section_numbers(b)
    text = requirement.lower()
    out: list[str] = []

    def add(s):
        if s not in out:
            out.append(s)

    for key, pat in _HINTS:
        if not re.search(pat, text, re.IGNORECASE):
            continue
        if key == "pert" and "pert" in n:
            add("mục %d (PERT)" % n["pert"])
        elif key == "cpm":
            add("mục %d–%d (CPM lượt đi / lượt về)" % (n["forward"], n["backward"]))
        elif key in ("slack", "critical"):
            add("mục %d (dự phòng & đường găng)" % n["slack"])
        elif key == "gantt":
            add("biểu đồ Gantt (tab Gantt / ảnh kèm theo)")
        elif key == "finish":
            add("mục %d (kết luận)" % n["conclusion"])
        elif key == "aoa" and "aoa" in n:
            add("mục %d (sơ đồ AOA)" % n["aoa"])
        elif key == "aon":
            add("sơ đồ AON (tab Sơ đồ AON / ảnh kèm theo)")
        elif key == "msp":
            add("_app giải bằng CPM thuần Python, không mở Microsoft Project — số liệu "
                "giống hệt lịch ASAP của Project_")
    return out


def _section_problem(b: SolutionBundle, problem) -> str:
    lines = ["## Đề bài", ""]
    if problem.statement:
        lines += ["> " + problem.statement.replace("\n", "\n> "), ""]
    if problem.requirements:
        lines.append("**Yêu cầu:**")
        lines.append("")
        for r in problem.requirements:
            hints = requirement_hints(b, r)
            lines.append("- %s" % r)
            if hints:
                lines.append("  → Trả lời: " + "; ".join(hints) + ".")
    if problem.options.get("decimals") is not None:
        lines += ["", "_Đề yêu cầu làm tròn TE tới %d chữ số thập phân — đã áp dụng._"
                  % problem.options["decimals"]]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
#  Lời giải gộp nhiều bài
# --------------------------------------------------------------------------- #
def shift_headings(md: str, levels: int = 1) -> str:
    """Hạ cấp mọi tiêu đề Markdown ('# x' → '## x') — dùng khi gộp nhiều bài."""
    return re.sub(r"^(#{1,5}) ", lambda m: "#" * (len(m.group(1)) + levels) + " ",
                  md, flags=re.MULTILINE)


def build_combined_markdown(results, images: dict | None = None,
                            title: str = "Lời giải đề") -> str:
    """Gộp lời giải của nhiều bài.

    results : list[core.problem.ProblemResult]
    images  : {chỉ số bài: [(chú thích, đường dẫn tương đối)]} để chèn ảnh sau mỗi bài.
    """
    images = images or {}
    parts = ["# %s\n" % title]
    ok = sum(1 for r in results if r.ok)
    parts.append("_Gồm %d bài, giải được %d._\n" % (len(results), ok))
    parts.append("\n".join("- [%s](#%s)" % (r.problem.title, _anchor(r.problem.title))
                           for r in results) + "\n")
    for i, r in enumerate(results):
        parts.append("---\n")
        if not r.ok:
            head = "## %s\n\n" % r.problem.title
            if r.problem.statement:
                head += "> %s\n\n" % r.problem.statement
            parts.append(head + "**Không giải được:** %s\n" % r.error)
            continue
        md = build_markdown(r.bundle, r.problem)
        md = md.replace("# %s — Lời giải chi tiết" % r.problem.title, "# %s" % r.problem.title, 1)
        parts.append(shift_headings(md, 1))
        imgs = images.get(i) or []
        if imgs:
            parts.append("### Hình vẽ\n\n" + "\n\n".join(
                "**%s**\n\n![%s](%s)" % (cap, cap, path) for cap, path in imgs) + "\n")
    return "\n".join(parts).strip() + "\n"


def _anchor(title: str) -> str:
    return re.sub(r"\s+", "-", title.strip().lower())


# --------------------------------------------------------------------------- #
def _section_input(b: SolutionBundle) -> str:
    lines = ["## 1. Dữ liệu đề bài", "", "| Mã | Mô tả | Trước |" + (" O | M | P |" if b.has_pert else " Thời gian |"),
             "|---|---|---|" + ("---|---|---|" if b.has_pert else "---|")]
    for a in b.activities:
        pred = ", ".join(a.preds) if a.preds else "—"
        if b.has_pert and a.has_omp:
            lines.append("| %s | %s | %s | %s | %s | %s |"
                         % (a.code, a.desc or "", pred, _fmt(a.o), _fmt(a.m), _fmt(a.p)))
        elif b.has_pert:
            lines.append("| %s | %s | %s | — | — | — |" % (a.code, a.desc or "", pred))
        else:
            lines.append("| %s | %s | %s | %s |"
                         % (a.code, a.desc or "", pred, _fmt(b.durations[a.code])))
    note = ("\n_Đề cho ba mốc O (lạc quan) / M (khả dĩ nhất) / P (bi quan) → phải qua bước PERT._"
            if b.has_pert else
            "\n_Đề chỉ cho một cột thời gian cố định → bỏ qua PERT, dùng thẳng số này cho CPM._")
    return "\n".join(lines) + "\n" + note


def _section_pert(b: SolutionBundle) -> str:
    d = b.decimals
    lines = [
        "## 2. Ước lượng thời gian kỳ vọng theo PERT",
        "",
        "Công thức (bài giảng QT & PT DAPM):",
        "",
        "- Thời gian kỳ vọng: **TE = (O + 4·M + P) / 6**",
        "- Phương sai: **Var = ((P − O) / 6)²**   •   Độ lệch chuẩn: **σ = (P − O) / 6**",
        "",
        ("Làm tròn TE về **số nguyên**." if d == 0 else "Làm tròn TE tới **%d chữ số thập phân**." % d),
        "",
    ]
    for r in b.pert_rows:
        o, m, p = _fmt(r["o"]), _fmt(r["m"]), _fmt(r["p"])
        te_raw = _fmt(r["te_raw"])
        lines.append(
            "- **%s**: TE = (%s + 4·%s + %s) / 6 = %s / 6 = %s → **%s**"
            % (r["code"], o, m, p, _fmt(r["o"] + 4 * r["m"] + r["p"]), te_raw, _fmt(r["te"]))
        )
        lines.append(
            "  &nbsp;&nbsp;Var = ((%s − %s)/6)² = %s ; σ = %s"
            % (p, o, _fmt(r["variance"]), _fmt(r["stdev"]))
        )
    lines += ["", "**Bảng kết quả PERT:**", "",
              "| Mã | O | M | P | (O+4M+P)/6 | TE | Var | σ |",
              "|---|---|---|---|---|---|---|---|"]
    for r in b.pert_rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (r["code"], _fmt(r["o"]), _fmt(r["m"]), _fmt(r["p"]),
                        _fmt(r["te_raw"]), _fmt(r["te"]), _fmt(r["variance"]), _fmt(r["stdev"])))
    tong = sum(r["te"] for r in b.pert_rows)
    lines.append("")
    lines.append("_Tổng TE nếu làm tuần tự toàn bộ = %s ngày (thường lớn hơn thời gian thực tế "
                 "vì có công việc song song — xem bước sau)._" % _fmt(tong))
    return "\n".join(lines)


def _section_forward(b: SolutionBundle) -> str:
    n = "3" if b.has_pert else "2"
    lines = [
        "## %s. CPM — lượt đi (tính ES, EF)" % n,
        "",
        "Quy tắc: **ES = max(EF của các công việc trước)**, quy ước công việc đầu ES = 0; "
        "**EF = ES + thời gian**.",
        "",
    ]
    rows = {r["name"]: r for r in b.cpm["rows"]}
    for r in b.cpm["rows"]:
        code, dur = r["name"], r["duration_days"]
        if not r["preds"]:
            lines.append("- **%s**: không có công việc trước → ES = 0 ; EF = 0 + %s = **%s**"
                         % (code, _fmt(dur), _fmt(r["ef"])))
        else:
            terms = ", ".join("EF(%s)=%s" % (p, _fmt(rows[p]["ef"])) for p in r["preds"])
            binding = max(r["preds"], key=lambda p: rows[p]["ef"])
            lines.append(
                "- **%s**: ES = max(%s) = %s (do %s) ; EF = %s + %s = **%s**"
                % (code, terms, _fmt(r["es"]), binding, _fmt(r["es"]), _fmt(dur), _fmt(r["ef"]))
            )
    lines.append("")
    lines.append("→ Thời gian hoàn thành dự án = max(EF) = **%s ngày làm việc**."
                 % _fmt(b.project_duration))
    return "\n".join(lines)


def _section_backward(b: SolutionBundle) -> str:
    n = "4" if b.has_pert else "3"
    lines = [
        "## %s. CPM — lượt về (tính LF, LS)" % n,
        "",
        "Quy tắc: **LF = min(LS của các công việc sau)**, công việc cuối LF = thời gian dự án "
        "(%s); **LS = LF − thời gian**." % _fmt(b.project_duration),
        "",
    ]
    rows = {r["name"]: r for r in b.cpm["rows"]}
    for r in reversed(b.cpm["rows"]):
        code, dur = r["name"], r["duration_days"]
        if not r["succs"]:
            lines.append("- **%s**: không có công việc sau → LF = %s ; LS = %s − %s = **%s**"
                         % (code, _fmt(b.project_duration), _fmt(r["lf"]), _fmt(dur), _fmt(r["ls"])))
        else:
            terms = ", ".join("LS(%s)=%s" % (s, _fmt(rows[s]["ls"])) for s in r["succs"])
            binding = min(r["succs"], key=lambda s: rows[s]["ls"])
            lines.append(
                "- **%s**: LF = min(%s) = %s (do %s) ; LS = %s − %s = **%s**"
                % (code, terms, _fmt(r["lf"]), binding, _fmt(r["lf"]), _fmt(dur), _fmt(r["ls"]))
            )
    return "\n".join(lines)


def _section_slack(b: SolutionBundle) -> str:
    n = "5" if b.has_pert else "4"
    lines = [
        "## %s. Thời gian dự phòng & đường găng" % n,
        "",
        "**Dự phòng (Total Float) = LS − ES = LF − EF.** Công việc có dự phòng = 0 là **công việc găng**.",
        "",
        "| Mã | T | ES | EF | LS | LF | Dự phòng | Găng? |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in b.cpm["rows"]:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (r["name"], _fmt(r["duration_days"]), _fmt(r["es"]), _fmt(r["ef"]),
                        _fmt(r["ls"]), _fmt(r["lf"]), _fmt(r["total_slack_days"]),
                        "**có**" if r["critical"] else ""))
    lines += [""] + _critical_lines(b, "→ ")
    non_crit = [r for r in b.cpm["rows"] if not r["critical"]]
    if non_crit:
        lines.append("")
        lines.append("Công việc **không** găng và mức dự phòng: "
                     + ", ".join("%s (%s)" % (r["name"], _fmt(r["total_slack_days"])) for r in non_crit)
                     + ".")
    return "\n".join(lines)


def _critical_lines(b: SolutionBundle, prefix: str) -> list[str]:
    paths = b.critical_paths
    if not paths:
        return [prefix + "Đường găng: (không xác định)"]
    if len(paths) == 1:
        return [prefix + "Đường găng: **%s**" % " → ".join(paths[0])]
    out = [prefix + "Có **%d đường găng** (cùng dài %s ngày):" % (len(paths), _fmt(b.project_duration))]
    out += ["    %d. **%s**" % (i, " → ".join(p)) for i, p in enumerate(paths, 1)]
    return out


def _section_conclusion(b: SolutionBundle) -> str:
    n = 6 if b.has_pert else 5
    if b.aoa:
        n += 1
    lines = ["## %d. Kết luận" % n, ""]
    lines.append("- Thời gian dự kiến hoàn thành dự án: **%s ngày làm việc**." % _fmt(b.project_duration))
    lines += _critical_lines(b, "- ")
    if b.cpm.get("finish_date"):
        cal = "làm cả tuần" if b.calendar == "7day" else "nghỉ Thứ 7 / Chủ nhật"
        lines.append("- Với ngày khởi động **%s** và lịch %s: dự án hoàn thành ngày **%s (%s)**."
                     % (b.start_date.isoformat(), cal,
                        b.cpm["finish_date"].isoformat(), b.cpm["finish_weekday"]))
    if b.com_report is not None and not any("lệch" in w for w in b.warnings):
        lines.append("- Đối chiếu Microsoft Project (COM): **khớp** với CPM thuần Python.")
    return "\n".join(lines)


def _section_aoa(b: SolutionBundle) -> str:
    n = "6" if b.has_pert else "5"
    g = b.aoa
    lines = [
        "## %s. Sơ đồ mạng AOA (công việc trên mũi tên)" % n,
        "",
        "Mỗi **mũi tên** là một công việc, mỗi **vòng tròn** là một *sự kiện* (mốc mà mọi "
        "công việc đi vào đã xong). Công việc **giả** (thời gian 0, nét đứt) chỉ dùng để "
        "giữ đúng quan hệ trước–sau hoặc tách hai công việc trùng nút đầu & nút cuối.",
        "",
        "- Thời điểm sớm nhất của sự kiện j: **E(j) = max(E(i) + t(i,j))** trên mọi mũi tên đi vào j.",
        "- Thời điểm muộn nhất của sự kiện i: **L(i) = min(L(j) − t(i,j))** trên mọi mũi tên đi ra từ i.",
        "- Sự kiện găng: **L − E = 0**. Đường găng đi qua các sự kiện găng, "
        "dọc theo các công việc có dự phòng 0.",
        "",
        "**Các công việc trên mạng:**",
        "",
        "| Công việc | Cung (i → j) | T | Găng? |",
        "|---|---|---|---|",
    ]
    for a in g["arcs"]:
        name = "_%s_" % a["name"] if a["dummy"] else a["name"]
        lines.append("| %s | %d → %d | %s | %s |"
                     % (name, a["tail"], a["head"], _fmt(a["duration"]),
                        "**có**" if a["critical"] else ""))
    lines += [
        "",
        "**Thời điểm của các sự kiện:**",
        "",
        "| Sự kiện | Sớm nhất E | Muộn nhất L | Dự trữ L − E | Găng? |",
        "|---|---|---|---|---|",
    ]
    for nd in g["nodes"]:
        lines.append("| %d | %s | %s | %s | %s |"
                     % (nd["id"], _fmt(nd["early"]), _fmt(nd["late"]), _fmt(nd["slack"]),
                        "**có**" if nd["critical"] else ""))
    lines.append("")
    if g["n_dummies"]:
        lines.append("_Mạng cần **%d** công việc giả._" % g["n_dummies"])
    else:
        lines.append("_Mạng không cần công việc giả._")
    lines.append("")
    lines.append("_Sự kiện cuối có E = L = %s = thời gian hoàn thành dự án — khớp với CPM._"
                 % _fmt(g["nodes"][-1]["early"]))
    return "\n".join(lines)


def _section_warnings(b: SolutionBundle) -> str:
    return "## ⚠ Cảnh báo\n\n" + "\n".join("- " + w for w in b.warnings)
