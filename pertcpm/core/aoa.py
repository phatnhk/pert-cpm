# -*- coding: utf-8 -*-
"""Sơ đồ mạng AOA (Activity-on-Arrow — công việc nằm trên mũi tên).

Đầu vào là các dòng kết quả CPM (dạng AON: mỗi công việc kèm danh sách công việc
trước/sau theo MÃ). Đầu ra là một mạng sự kiện:

* Mỗi **nút** là một *sự kiện* (đánh số 1..N theo thứ tự tô-pô) với
  thời điểm sớm nhất ``early`` và muộn nhất ``late``; dự trữ sự kiện = late − early.
* Mỗi **cung** là một công việc (``dummy=False``) hoặc một **công việc giả**
  (``dummy=True``, thời gian 0, vẽ nét đứt) — cần khi quan hệ trước–sau không
  biểu diễn được chỉ bằng việc dùng chung nút, hoặc để hai công việc không cùng
  nút đầu & nút cuối.

Thuật toán dựng (tất định, không cần đồ thị tối thiểu tuyệt đối nhưng gọn):

1. Gom các công việc theo *tập công việc trước*. Mỗi tập khác rỗng ứng với một
   nút "tất cả các việc trong tập đã xong"; tập rỗng = nút Bắt đầu.
2. Công việc mà mọi công việc sau của nó có CÙNG một tập-trước thì kết thúc
   thẳng tại nút của tập đó; công việc không có việc sau kết thúc ở nút Kết thúc;
   còn lại có nút kết thúc riêng + công việc giả nối sang các nút tập cần tới.
3. Tách các cung song song (cùng nút đầu & nút cuối) bằng một nút + việc giả.
4. Bỏ công việc giả thừa (đã có đường đi khác thay thế) và gộp các nút nối với
   nhau chỉ bằng một việc giả, miễn không sinh cung song song.

Mọi con số vẽ lên sơ đồ đều lấy lại từ CPM — module này chỉ đổi cách biểu diễn.
"""

from __future__ import annotations

import io
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch  # noqa: E402

matplotlib.rcParams["font.family"] = ["Segoe UI", "Arial", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

CRIT_COLOR = "#c43e1c"
NORM_COLOR = "#4472c4"
DUMMY_COLOR = "#7f7f7f"

_START = ("S",)
_FINISH = ("F",)
_EPS = 1e-9


# --------------------------------------------------------------------------- #
#  Dựng mạng
# --------------------------------------------------------------------------- #
def build_aoa(rows: list[dict]) -> dict:
    """Dựng mạng AOA từ ``cpm['rows']``.

    Trả về dict:
        nodes : list[{id, early, late, slack, critical}]   (id = 1..N)
        arcs  : list[{tail, head, name, duration, dummy, critical, es, ef, ls, lf}]
        n_dummies : số công việc giả
    """
    if not rows:
        return {"nodes": [], "arcs": [], "n_dummies": 0}

    order = [r["name"] for r in rows]
    info = {r["name"]: r for r in rows}
    predset = {a: frozenset(info[a].get("preds") or []) for a in order}
    succs = {a: list(info[a].get("succs") or []) for a in order}

    # -- bước 2: nút kết thúc của từng công việc
    end: dict[str, tuple] = {}
    for a in order:
        sets = {predset[s] for s in succs[a]}
        if not succs[a]:
            end[a] = _FINISH
        elif len(sets) == 1:
            end[a] = ("P", next(iter(sets)))
        else:
            end[a] = ("E", a)

    def node_for_set(pset: frozenset) -> tuple:
        if not pset:
            return _START
        if len(pset) == 1:
            (only,) = tuple(pset)
            if end[only] == ("E", only):
                return end[only]
        return ("P", pset)

    arcs: list[dict] = []
    for a in order:
        arcs.append({"tail": node_for_set(predset[a]), "head": end[a], "name": a,
                     "duration": float(info[a]["duration_days"]), "dummy": False})

    dummy_pairs: set[tuple] = set()
    for a in order:
        if end[a] != ("E", a):
            continue
        for pset in {predset[s] for s in succs[a]}:
            tgt = node_for_set(pset)
            if tgt != end[a]:
                dummy_pairs.add((end[a], tgt))
    for u, v in sorted(dummy_pairs, key=repr):
        arcs.append(_dummy(u, v))

    # -- bước 3: tách cung song song
    seen: dict[tuple, int] = {}
    extra: list[dict] = []
    for arc in arcs:
        if arc["dummy"]:
            continue
        key = (arc["tail"], arc["head"])
        if key in seen:
            mid = ("X", arc["name"])
            extra.append(_dummy(mid, arc["head"]))
            arc["head"] = mid
        else:
            seen[key] = 1
    arcs += extra

    # -- bước 4: rút gọn việc giả
    arcs = _simplify(arcs)

    # -- đánh số & tính thời điểm sự kiện
    return _finalize(arcs, info)


def _dummy(u, v) -> dict:
    return {"tail": u, "head": v, "name": "", "duration": 0.0, "dummy": True}


def _reachable(arcs, src, dst, skip) -> bool:
    adj: dict = {}
    for a in arcs:
        if a is skip:
            continue
        adj.setdefault(a["tail"], []).append(a["head"])
    stack, seen = [src], {src}
    while stack:
        n = stack.pop()
        if n == dst:
            return True
        for m in adj.get(n, ()):
            if m not in seen:
                seen.add(m)
                stack.append(m)
    return False


def _has_parallel(arcs) -> bool:
    pairs = set()
    for a in arcs:
        if a["tail"] == a["head"]:
            return True
        k = (a["tail"], a["head"])
        if k in pairs:
            return True
        pairs.add(k)
    return False


def _relabel(arcs, old, new) -> list[dict]:
    out = []
    for a in arcs:
        b = dict(a)
        if b["tail"] == old:
            b["tail"] = new
        if b["head"] == old:
            b["head"] = new
        out.append(b)
    return out


def _simplify(arcs: list[dict]) -> list[dict]:
    changed = True
    while changed:
        changed = False
        # (a) bỏ việc giả thừa: đã có đường đi khác từ đầu tới cuối
        for d in [a for a in arcs if a["dummy"]]:
            if _reachable(arcs, d["tail"], d["head"], skip=d):
                arcs = [a for a in arcs if a is not d]
                changed = True
                break
        if changed:
            continue
        # (b) gộp hai nút nối với nhau chỉ bằng một việc giả
        for d in [a for a in arcs if a["dummy"]]:
            u, v = d["tail"], d["head"]
            out_u = [a for a in arcs if a["tail"] == u]
            in_v = [a for a in arcs if a["head"] == v]
            rest = [a for a in arcs if a is not d]
            cand = None
            if len(out_u) == 1 and u != _START:
                cand = _relabel(rest, u, v)          # u chỉ dẫn sang v → u ≡ v
            if (cand is None or _has_parallel(cand)) and len(in_v) == 1 and v != _FINISH:
                cand = _relabel(rest, v, u)          # v chỉ đến từ u → v ≡ u
            if cand is not None and not _has_parallel(cand):
                arcs = cand
                changed = True
                break
    return arcs


def _finalize(arcs: list[dict], info: dict) -> dict:
    nodes = {a["tail"] for a in arcs} | {a["head"] for a in arcs}
    out_arcs: dict = {n: [] for n in nodes}
    in_arcs: dict = {n: [] for n in nodes}
    for a in arcs:
        out_arcs[a["tail"]].append(a)
        in_arcs[a["head"]].append(a)

    # thời điểm sớm theo thứ tự tô-pô (Kahn)
    indeg = {n: len(in_arcs[n]) for n in nodes}
    early = {n: 0.0 for n in nodes}
    ready = [n for n in nodes if indeg[n] == 0]
    topo = []
    while ready:
        # ưu tiên nút có thời điểm sớm nhỏ, rồi theo tên để tất định
        ready.sort(key=lambda n: (early[n], repr(n)))
        n = ready.pop(0)
        topo.append(n)
        for a in out_arcs[n]:
            h = a["head"]
            early[h] = max(early[h], early[n] + a["duration"])
            indeg[h] -= 1
            if indeg[h] == 0:
                ready.append(h)
    if len(topo) != len(nodes):
        raise ValueError("Mạng AOA có chu trình — kiểm tra lại quan hệ trước–sau.")

    t_end = max(early.values()) if early else 0.0
    late = {n: t_end for n in nodes}
    for n in reversed(topo):
        if out_arcs[n]:
            late[n] = min(late[a["head"]] - a["duration"] for a in out_arcs[n])

    num = {n: i + 1 for i, n in enumerate(topo)}
    node_list = [{
        "id": num[n],
        "early": early[n],
        "late": late[n],
        "slack": late[n] - early[n],
        "critical": abs(late[n] - early[n]) < _EPS,
    } for n in topo]

    arc_list = []
    for a in arcs:
        t, h = a["tail"], a["head"]
        if a["dummy"]:
            crit = (abs(late[h] - early[t]) < _EPS)
            extra = {"es": early[t], "ef": early[t], "ls": late[h], "lf": late[h]}
        else:
            r = info[a["name"]]
            crit = bool(r.get("critical"))
            extra = {"es": r["es"], "ef": r["ef"], "ls": r["ls"], "lf": r["lf"]}
        arc_list.append({"tail": num[t], "head": num[h], "name": a["name"],
                         "duration": a["duration"], "dummy": a["dummy"],
                         "critical": crit, **extra})
    # công việc thật theo thứ tự đề, việc giả xếp sau
    order = {name: i for i, name in enumerate(info)}
    arc_list.sort(key=lambda x: (x["dummy"], order.get(x["name"], 0), x["tail"], x["head"]))
    k = 0
    for a in arc_list:
        if a["dummy"]:
            k += 1
            a["name"] = "giả%d" % k
    return {"nodes": node_list, "arcs": arc_list, "n_dummies": k}


# --------------------------------------------------------------------------- #
#  Bố cục & vẽ
# --------------------------------------------------------------------------- #
def _layout(aoa: dict) -> dict[int, tuple[float, float]]:
    ids = [n["id"] for n in aoa["nodes"]]
    preds: dict[int, list[int]] = {i: [] for i in ids}
    succs: dict[int, list[int]] = {i: [] for i in ids}
    for a in aoa["arcs"]:
        preds[a["head"]].append(a["tail"])
        succs[a["tail"]].append(a["head"])

    # tầng = đường dài nhất (đếm số cung) từ nút đầu; ids đã theo thứ tự tô-pô
    level = {i: 0 for i in ids}
    for i in ids:
        for p in preds[i]:
            level[i] = max(level[i], level[p] + 1)
    n_lv = max(level.values()) + 1
    layers: list[list[int]] = [[] for _ in range(n_lv)]
    for i in ids:
        layers[level[i]].append(i)

    crit = {n["id"] for n in aoa["nodes"] if n["critical"]}

    def place(layer):
        h = len(layer)
        return {nid: (h - 1) / 2.0 - k for k, nid in enumerate(layer)}

    ypos: dict[int, float] = {}
    for layer in layers:
        ypos.update(place(layer))
    # vài lượt barycenter để giảm cắt chéo; nút găng được kéo về giữa
    for sweep in range(6):
        rng = range(1, n_lv) if sweep % 2 == 0 else range(n_lv - 2, -1, -1)
        for lv in rng:
            nbr = preds if sweep % 2 == 0 else succs

            def key(nid):
                ys = [ypos[m] for m in nbr[nid]]
                bc = sum(ys) / len(ys) if ys else ypos[nid]
                return (-(bc + (0.35 if nid in crit else 0.0)), nid)
            layers[lv].sort(key=key)
            ypos.update(place(layers[lv]))

    return {i: (level[i] * 2.0, ypos[i] * 1.6) for i in ids}


def _figure(aoa: dict, title: str = ""):
    pos = _layout(aoa)
    r = 0.42
    rads = {id(a): _curvature(pos, a["tail"], a["head"], r) for a in aoa["arcs"]}

    # khung nhìn bao cả nút lẫn phần phồng của mũi tên cong
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    for a in aoa["arcs"]:
        if rads[id(a)]:
            for x, y in _bezier_points(pos[a["tail"]], pos[a["head"]], rads[id(a)]):
                xs.append(x)
                ys.append(y)
    x0, x1_, y0, y1_ = min(xs) - 0.9, max(xs) + 0.9, min(ys) - 0.9, max(ys) + 0.8

    fig_w = max(6.0, 1.05 * (x1_ - x0) + 0.6)
    fig_h = max(3.4, 1.05 * (y1_ - y0) + 1.6)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(x0, x1_)
    ax.set_ylim(y0, y1_)

    circles = {}
    for n in aoa["nodes"]:
        x, y = pos[n["id"]]
        col = CRIT_COLOR if n["critical"] else NORM_COLOR
        c = Circle((x, y), r, facecolor="white", edgecolor=col, linewidth=1.8, zorder=5)
        ax.add_patch(c)
        circles[n["id"]] = c
        # vòng tròn chia 3 ô: trên = số sự kiện; dưới trái = sớm; dưới phải = muộn
        ax.plot([x - r, x + r], [y, y], color=col, linewidth=1.0, zorder=6)
        ax.plot([x, x], [y - r, y], color=col, linewidth=1.0, zorder=6)
        ax.text(x, y + r * 0.45, str(n["id"]), ha="center", va="center",
                fontsize=11, fontweight="bold", zorder=7)
        ax.text(x - r * 0.45, y - r * 0.45, _fmt(n["early"]), ha="center", va="center",
                fontsize=8.5, color="#1a5e1a", zorder=7)
        ax.text(x + r * 0.45, y - r * 0.45, _fmt(n["late"]), ha="center", va="center",
                fontsize=8.5, color="#8a1a1a", zorder=7)

    for a in aoa["arcs"]:
        (x1, y1), (x2, y2) = pos[a["tail"]], pos[a["head"]]
        rad = rads[id(a)]
        if a["dummy"]:
            col = CRIT_COLOR if a["critical"] else DUMMY_COLOR
            style = dict(linestyle=(0, (4, 3)), linewidth=1.3)
        else:
            col = CRIT_COLOR if a["critical"] else NORM_COLOR
            style = dict(linewidth=2.4 if a["critical"] else 1.6)
        arrow = FancyArrowPatch(
            (x1, y1), (x2, y2), patchA=circles[a["tail"]], patchB=circles[a["head"]],
            connectionstyle="arc3,rad=%g" % rad, arrowstyle="-|>", mutation_scale=14,
            color=col, zorder=3, **style)
        ax.add_patch(arrow)
        if not a["dummy"]:
            mx, my = (x1 + x2) / 2 + 0.5 * rad * (y2 - y1), (y1 + y2) / 2 - 0.5 * rad * (x2 - x1)
            ax.text(mx, my, "%s (%s)" % (a["name"], _fmt(a["duration"])),
                    ha="center", va="center", fontsize=9,
                    fontweight="bold" if a["critical"] else "normal",
                    color=CRIT_COLOR if a["critical"] else "#1f3864", zorder=8,
                    bbox=dict(boxstyle="round,pad=0.15", facecolor="white",
                              edgecolor="none", alpha=0.9))

    if title:
        fig.suptitle(title, fontsize=13, fontweight="bold")

    legend_items = [
        plt.Line2D([0], [0], color=CRIT_COLOR, linewidth=2.4, label="Công việc găng"),
        plt.Line2D([0], [0], color=NORM_COLOR, linewidth=1.6, label="Công việc thường"),
        plt.Line2D([0], [0], color=DUMMY_COLOR, linewidth=1.3, linestyle=(0, (4, 3)),
                   label="Công việc giả (0)"),
    ]
    leg = fig.legend(handles=legend_items, loc="lower center", ncol=3, fontsize=8,
                     framealpha=0.9,
                     title="Sự kiện: số thứ tự (trên) · sớm nhất (dưới trái) · muộn nhất (dưới phải)",
                     title_fontsize=7.5)
    leg.get_title().set_color("#555555")
    fig.tight_layout(rect=(0, 0.1, 1, 0.94 if title else 1))
    return fig


def _bezier_points(p1, p2, rad, n=24):
    """Các điểm trên đường cong 'arc3' của matplotlib (trục cân, nên dùng toạ độ dữ liệu được)."""
    (x1, y1), (x2, y2) = p1, p2
    dx, dy = x2 - x1, y2 - y1
    cx, cy = (x1 + x2) / 2 + rad * dy, (y1 + y2) / 2 - rad * dx
    pts = []
    for k in range(n + 1):
        t = k / n
        pts.append(((1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t * t * x2,
                    (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t * t * y2))
    return pts


def _curvature(pos, t, h, r) -> float:
    """Chọn độ cong để mũi tên không đi xuyên qua nút khác (ưu tiên đường thẳng)."""
    others = [p for nid, p in pos.items() if nid not in (t, h)]
    best, best_score = 0.0, None
    for rad in (0.0, 0.2, -0.2, 0.35, -0.35, 0.5, -0.5):
        pts = _bezier_points(pos[t], pos[h], rad)[2:-2]
        hits = 0.0
        for px, py in others:
            d = min(math.hypot(px - x, py - y) for x, y in pts)
            if d < r * 1.7:
                hits += 1 + (r * 1.7 - d)
        score = hits * 10 + abs(rad)
        if best_score is None or score < best_score:
            best, best_score = rad, score
    return best


def _fmt(x: float) -> str:
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return ("%.2f" % x).rstrip("0").rstrip(".")


def draw_aoa(aoa: dict, out_path: str, title: str = "") -> str:
    fig = _figure(aoa, title)
    fig.savefig(out_path, dpi=200, facecolor="white")
    plt.close(fig)
    return out_path


def render_png_bytes(aoa: dict, title: str = "", dpi: int = 150) -> bytes:
    fig = _figure(aoa, title)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor="white")
    plt.close(fig)
    return buf.getvalue()
