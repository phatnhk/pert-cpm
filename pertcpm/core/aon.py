# -*- coding: utf-8 -*-
"""Sơ đồ mạng AON (Activity-on-Node — công việc nằm trên nút).

Mỗi công việc là một hộp, mũi tên đi từ công việc trước sang công việc sau.
Hộp chia 3 hàng theo quy ước bài giảng:

    ┌──────┬──────┬──────┐
    │  ES  │  T   │  EF  │
    ├──────┴──────┴──────┤
    │        Mã          │
    ├──────┬──────┬──────┤
    │  LS  │  DP  │  LF  │      DP = dự phòng (LS − ES)
    └──────┴──────┴──────┘

Thêm hai nút "Bắt đầu" / "Kết thúc" (thời gian 0) để mạng có một điểm vào và
một điểm ra. Mọi con số lấy lại từ CPM — module này chỉ vẽ.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from .aoa import _bezier_points, _curvature, _fmt  # dùng chung tiện ích vẽ

matplotlib.rcParams["font.family"] = ["Segoe UI", "Arial", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

CRIT_COLOR = "#c43e1c"
NORM_COLOR = "#4472c4"
TERM_COLOR = "#595959"

_BOX_W = 1.9
_BOX_H = 1.25
_START = "__start__"
_END = "__end__"


def _layout(rows: list[dict]) -> tuple[dict, dict, dict]:
    """Trả về (vị trí tâm, danh sách cung (u, v), tập nút găng)."""
    names = [r["name"] for r in rows]
    info = {r["name"]: r for r in rows}
    preds = {n: list(info[n].get("preds") or []) for n in names}
    succs = {n: list(info[n].get("succs") or []) for n in names}

    edges = []
    for n in names:
        if not preds[n]:
            edges.append((_START, n))
        for p in preds[n]:
            edges.append((p, n))
        if not succs[n]:
            edges.append((n, _END))

    all_nodes = [_START] + names + [_END]
    in_nb = {n: [] for n in all_nodes}
    out_nb = {n: [] for n in all_nodes}
    for u, v in edges:
        out_nb[u].append(v)
        in_nb[v].append(u)

    # tầng = đường dài nhất từ "Bắt đầu" (bảng đã sắp sao cho việc trước đứng trước)
    level = {_START: 0}
    for n in names:
        level[n] = max(level[p] for p in in_nb[n]) + 1
    level[_END] = max(level[p] for p in in_nb[_END]) + 1
    n_lv = level[_END] + 1
    layers = [[] for _ in range(n_lv)]
    for n in all_nodes:
        layers[level[n]].append(n)

    crit = {n for n in names if info[n].get("critical")} | {_START, _END}

    def place(layer):
        h = len(layer)
        return {nid: (h - 1) / 2.0 - k for k, nid in enumerate(layer)}

    ypos = {}
    for layer in layers:
        ypos.update(place(layer))
    for sweep in range(6):
        down = sweep % 2 == 0
        rng = range(1, n_lv) if down else range(n_lv - 2, -1, -1)
        nbr = in_nb if down else out_nb
        for lv in rng:
            def key(nid):
                ys = [ypos[m] for m in nbr[nid]]
                bc = sum(ys) / len(ys) if ys else ypos[nid]
                return (-(bc + (0.35 if nid in crit else 0.0)), names.index(nid)
                        if nid in info else -1)
            layers[lv].sort(key=key)
            ypos.update(place(layers[lv]))

    pos = {n: (level[n] * 3.0, ypos[n] * 2.0) for n in all_nodes}
    return pos, edges, crit


def _figure(rows: list[dict], title: str = ""):
    info = {r["name"]: r for r in rows}
    pos, edges, crit = _layout(rows)
    rads = {e: _curvature(pos, e[0], e[1], 1.0) for e in edges}

    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    for e, rad in rads.items():
        if rad:
            for x, y in _bezier_points(pos[e[0]], pos[e[1]], rad):
                xs.append(x)
                ys.append(y)
    x0, x1, y0, y1 = (min(xs) - _BOX_W * 0.75, max(xs) + _BOX_W * 0.75,
                      min(ys) - _BOX_H * 0.8, max(ys) + _BOX_H * 0.8)

    fig_w = max(6.0, 0.9 * (x1 - x0) + 0.6)
    fig_h = max(3.4, 0.9 * (y1 - y0) + 1.6)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)

    patches = {}
    for n, (cx, cy) in pos.items():
        if n in (_START, _END):
            w, h = _BOX_W * 0.7, _BOX_H * 0.5
            box = FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                                 boxstyle="round,pad=0.02,rounding_size=0.25",
                                 facecolor="#f2f2f2", edgecolor=TERM_COLOR, linewidth=1.4,
                                 zorder=5)
            ax.add_patch(box)
            ax.text(cx, cy, "Bắt đầu" if n == _START else "Kết thúc", ha="center",
                    va="center", fontsize=9, fontweight="bold", color=TERM_COLOR, zorder=7)
            patches[n] = box
            continue

        r = info[n]
        col = CRIT_COLOR if r.get("critical") else NORM_COLOR
        w, h = _BOX_W, _BOX_H
        left, bottom = cx - w / 2, cy - h / 2
        box = FancyBboxPatch((left, bottom), w, h, boxstyle="square,pad=0",
                             facecolor="white", edgecolor=col,
                             linewidth=2.2 if r.get("critical") else 1.5, zorder=5)
        ax.add_patch(box)
        patches[n] = box
        # đường kẻ chia ô
        for yy in (bottom + h / 3, bottom + 2 * h / 3):
            ax.plot([left, left + w], [yy, yy], color=col, linewidth=0.9, zorder=6)
        for yy0 in (bottom + 2 * h / 3, bottom):
            for xx in (left + w / 3, left + 2 * w / 3):
                ax.plot([xx, xx], [yy0, yy0 + h / 3], color=col, linewidth=0.9, zorder=6)
        row_top, row_mid, row_bot = bottom + 5 * h / 6, cy, bottom + h / 6
        cols = (left + w / 6, cx, left + 5 * w / 6)
        for x, txt in zip(cols, (r["es"], r["duration_days"], r["ef"])):
            ax.text(x, row_top, _fmt(txt), ha="center", va="center", fontsize=8.5,
                    color="#1a5e1a", zorder=7)
        ax.text(cx, row_mid, n, ha="center", va="center", fontsize=11,
                fontweight="bold", color=col, zorder=7)
        for x, txt in zip(cols, (r["ls"], r["total_slack_days"], r["lf"])):
            ax.text(x, row_bot, _fmt(txt), ha="center", va="center", fontsize=8.5,
                    color="#8a1a1a", zorder=7)

    for (u, v) in edges:
        on_cp = u in crit and v in crit and (
            u == _START or v == _END
            or abs(info[u]["ef"] - info[v]["es"]) < 1e-9)
        col = CRIT_COLOR if on_cp else "#7f7f7f"
        arrow = FancyArrowPatch(
            pos[u], pos[v], patchA=patches[u], patchB=patches[v],
            connectionstyle="arc3,rad=%g" % rads[(u, v)], arrowstyle="-|>",
            mutation_scale=13, color=col, linewidth=2.0 if on_cp else 1.2, zorder=3)
        ax.add_patch(arrow)

    if title:
        fig.suptitle(title, fontsize=13, fontweight="bold")
    legend_items = [
        plt.Line2D([0], [0], color=CRIT_COLOR, linewidth=2.2, label="Công việc / quan hệ găng"),
        plt.Line2D([0], [0], color=NORM_COLOR, linewidth=1.5, label="Công việc thường"),
    ]
    leg = fig.legend(handles=legend_items, loc="lower center", ncol=2, fontsize=8,
                     framealpha=0.9,
                     title="Hộp: ES · T · EF (trên)  |  Mã (giữa)  |  LS · Dự phòng · LF (dưới)",
                     title_fontsize=7.5)
    leg.get_title().set_color("#555555")
    fig.tight_layout(rect=(0, 0.1, 1, 0.94 if title else 1))
    return fig


def draw_aon(rows: list[dict], out_path: str, title: str = "") -> str:
    fig = _figure(rows, title)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)
    return out_path


def render_png_bytes(rows: list[dict], title: str = "", dpi: int = 150) -> bytes:
    fig = _figure(rows, title)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor="white")
    plt.close(fig)
    return buf.getvalue()
