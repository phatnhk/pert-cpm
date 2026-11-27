# -*- coding: utf-8 -*-
"""Vẽ biểu đồ Gantt từ kết quả CPM.

Port từ ``~/.claude/skills/msproject-cpm/scripts/gantt_draw.py`` — cùng quy ước
màu đã kiểm chứng ở skill "tieu-luan": đỏ = công việc găng, xanh = công việc
thường, nét đứt gạch chéo = thời gian dự phòng. Thêm ``render_png_bytes()`` để
tầng UI nhúng thẳng ảnh vào QLabel không cần file tạm.
"""

from __future__ import annotations

import datetime
import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Font có dấu tiếng Việt nếu máy có; không thì matplotlib tự thay thế.
matplotlib.rcParams["font.family"] = ["Segoe UI", "Arial", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

CRIT_COLOR = "#c43e1c"
NORM_COLOR = "#4472c4"
SLACK_COLOR = "#c43e1c"


def _to_day_offset(value, base):
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, datetime.datetime):
        return (value - base).total_seconds() / 86400.0
    if isinstance(value, datetime.date):
        return (value - base).days
    raise TypeError("Không nhận diện được kiểu start/finish: %r" % type(value))


def _figure(rows, title=""):
    starts_raw = [r["start"] for r in rows]
    base = 0 if isinstance(starts_raw[0], (int, float)) else min(starts_raw)

    bars = []
    for t in rows:
        s = _to_day_offset(t["start"], base)
        dur = float(t["duration_days"])
        slack = float(t.get("total_slack_days", 0.0))
        bars.append((t["name"], s, dur, slack, bool(t.get("critical", slack < 1e-9))))

    n = len(bars)
    fig_h = max(2.2, 0.42 * n + 1.2)
    fig, ax = plt.subplots(figsize=(12, fig_h))

    ax.set_yticks(range(n))
    ax.set_yticklabels([b[0] for b in bars])
    ax.invert_yaxis()

    for i, (name, s, dur, slack, crit) in enumerate(bars):
        color = CRIT_COLOR if crit else NORM_COLOR
        ax.barh(i, dur, left=s, height=0.5, color=color, edgecolor="#333333", zorder=3)
        ax.text(s + dur / 2, i, "%g" % dur, ha="center", va="center",
                color="white", fontsize=8, fontweight="bold", zorder=4)
        if slack > 1e-9:
            ax.barh(i, slack, left=s + dur, height=0.22, color="none",
                    edgecolor=SLACK_COLOR, hatch="//", linestyle="--", zorder=2)

    ax.set_xlabel("Ngày làm việc kể từ khi dự án bắt đầu")
    ax.grid(axis="x", linestyle=":", alpha=0.5, zorder=0)
    if title:
        ax.set_title(title, fontsize=13, fontweight="bold")

    legend_items = [
        plt.Rectangle((0, 0), 1, 1, color=CRIT_COLOR, label="Công việc găng"),
        plt.Rectangle((0, 0), 1, 1, color=NORM_COLOR, label="Công việc thường"),
        plt.Rectangle((0, 0), 1, 1, facecolor="none", edgecolor=SLACK_COLOR,
                      hatch="//", linestyle="--", label="Thời gian dự phòng"),
    ]
    ax.legend(handles=legend_items, loc="upper right", fontsize=8, framealpha=0.9)
    fig.tight_layout()
    return fig


def draw_gantt(rows, out_path, title=""):
    """Lưu ảnh Gantt ra file (PNG)."""
    fig = _figure(rows, title)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)
    return out_path


def render_png_bytes(rows, title="", dpi=150) -> bytes:
    """Trả về nội dung PNG (bytes) để nhúng vào UI."""
    fig = _figure(rows, title)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor="white")
    plt.close(fig)
    return buf.getvalue()
