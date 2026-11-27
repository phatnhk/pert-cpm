# -*- coding: utf-8 -*-
"""Kiểm thử lõi tính toán — chạy: python -m pytest"""

import datetime

import pytest

from pertcpm.core.model import activities_from_records
from pertcpm.core.pert import compute_pert
from pertcpm.core.solve import solve
from pertcpm.ingest.parse_text import parse

DE1 = [
    {"code": "A", "preds": [], "o": 3, "m": 5, "p": 13},
    {"code": "B", "preds": ["A"], "o": 2, "m": 4, "p": 6},
    {"code": "C", "preds": ["A"], "o": 3, "m": 4, "p": 11},
    {"code": "D", "preds": ["B"], "o": 5, "m": 8, "p": 17},
    {"code": "E", "preds": ["C"], "o": 4, "m": 6, "p": 14},
    {"code": "F", "preds": ["D", "E"], "o": 2, "m": 4, "p": 6},
]

DE2 = [
    {"code": "A", "preds": [], "o": 4, "m": 6, "p": 14},
    {"code": "B", "preds": ["A"], "o": 2, "m": 3, "p": 10},
    {"code": "C", "preds": ["B"], "o": 6, "m": 9, "p": 12},
    {"code": "D", "preds": ["B"], "o": 3, "m": 5, "p": 13},
    {"code": "E", "preds": ["C", "D"], "o": 2, "m": 4, "p": 12},
    {"code": "F", "preds": ["E"], "o": 3, "m": 5, "p": 7},
    {"code": "G", "preds": ["F"], "o": 1, "m": 2, "p": 9},
]


def test_pert_values():
    rows = {r["code"]: r["te"] for r in compute_pert(activities_from_records(DE1))}
    assert rows == {"A": 6, "B": 4, "C": 5, "D": 9, "E": 7, "F": 4}


def test_pert_variance_stdev():
    d = compute_pert(activities_from_records(DE1))[3]  # D: (17-5)/6 = 2
    assert d["variance"] == pytest.approx(4.0)
    assert d["stdev"] == pytest.approx(2.0)


def test_de1_critical_path():
    b = solve(activities_from_records(DE1))
    assert b.critical_path == ["A", "B", "D", "F"]
    assert b.project_duration == 23
    slack = {r["name"]: r["total_slack_days"] for r in b.cpm["rows"]}
    assert slack["C"] == 1 and slack["E"] == 1


def test_de2_critical_path_and_slack():
    b = solve(activities_from_records(DE2))
    assert b.critical_path == ["A", "B", "C", "E", "F", "G"]
    assert b.project_duration == 33
    slack = {r["name"]: r["total_slack_days"] for r in b.cpm["rows"]}
    assert slack["D"] == 3


def test_finish_date_5day_calendar():
    b = solve(activities_from_records(DE1), start_date=datetime.date(2026, 9, 8))
    # 23 ngày làm việc kể từ T3 2026-09-08, nghỉ T7/CN
    assert b.cpm["finish_date"] == datetime.date(2026, 10, 8)


def test_fixed_duration_no_pert():
    recs = [
        {"code": "A", "preds": [], "duration": 5},
        {"code": "B", "preds": ["A"], "duration": 8},
        {"code": "C", "preds": ["A"], "duration": 3},
        {"code": "D", "preds": ["B", "C"], "duration": 4},
    ]
    b = solve(activities_from_records(recs))
    assert not b.has_pert
    assert b.project_duration == 17  # A5 -> B8 -> D4
    assert b.critical_path == ["A", "B", "D"]


def test_parse_text_pipe_roundtrip():
    txt = (
        "Cong viec | Truoc | O | M | P\n"
        "A | - | 3 | 5 | 13\n"
        "B | A | 2 | 4 | 6\n"
        "C | A | 3 | 4 | 11\n"
        "D | B | 5 | 8 | 17\n"
        "E | C | 4 | 6 | 14\n"
        "F | D, E | 2 | 4 | 6\n"
    )
    acts = parse(txt)
    assert [a.code for a in acts] == ["A", "B", "C", "D", "E", "F"]
    assert acts[-1].preds == ["D", "E"]
    assert solve(acts).project_duration == 23


def test_cycle_or_forward_reference_raises():
    recs = [
        {"code": "A", "preds": ["B"], "o": 1, "m": 2, "p": 3},
        {"code": "B", "preds": [], "o": 1, "m": 2, "p": 3},
    ]
    with pytest.raises(ValueError):
        solve(activities_from_records(recs))


# --------------------------------------------------------------------------- #
#  Sơ đồ AON / AOA
# --------------------------------------------------------------------------- #
from pertcpm.core.aoa import build_aoa  # noqa: E402


def _aoa_checks(recs):
    """Mạng AOA phải: ES khớp CPM, giữ đủ & không thêm quan hệ trước–sau, không cung song song."""
    b = solve(activities_from_records(recs))
    g = b.aoa
    rows = {r["name"]: r for r in b.cpm["rows"]}
    early = {n["id"]: n["early"] for n in g["nodes"]}
    adj = {}
    for a in g["arcs"]:
        adj.setdefault(a["tail"], []).append(a["head"])

    def reach(s, d):
        st, seen = [s], {s}
        while st:
            n = st.pop()
            if n == d:
                return True
            for m in adj.get(n, []):
                if m not in seen:
                    seen.add(m)
                    st.append(m)
        return False

    def ancestors(x, acc=None):
        acc = set() if acc is None else acc
        for p in rows[x]["preds"]:
            if p not in acc:
                acc.add(p)
                ancestors(p, acc)
        return acc

    real = {a["name"]: a for a in g["arcs"] if not a["dummy"]}
    assert set(real) == set(rows)
    for name, r in rows.items():
        a = real[name]
        assert early[a["tail"]] == pytest.approx(r["es"])
        anc = ancestors(name)
        for other in rows:
            if other == name:
                continue
            assert reach(real[other]["head"], a["tail"]) == (other in anc), (other, name)
    pairs = [(a["tail"], a["head"]) for a in g["arcs"]]
    assert len(pairs) == len(set(pairs))
    assert g["nodes"][-1]["early"] == pytest.approx(b.project_duration)
    assert b.aoa_png.startswith(b"\x89PNG") and b.aon_png.startswith(b"\x89PNG")
    return g


def test_aoa_de1_no_dummy():
    g = _aoa_checks(DE1)
    assert g["n_dummies"] == 0 and len(g["nodes"]) == 6


def test_aoa_de2_one_dummy():
    g = _aoa_checks(DE2)
    assert g["n_dummies"] == 1
    crit = [a["name"] for a in g["arcs"] if a["critical"] and not a["dummy"]]
    assert crit == ["A", "B", "C", "E", "F", "G"]


def test_aoa_dummy_for_shared_predecessor():
    # C chỉ cần A; D cần A và B → bắt buộc có công việc giả
    g = _aoa_checks([
        {"code": "A", "duration": 3}, {"code": "B", "duration": 4},
        {"code": "C", "preds": ["A"], "duration": 2},
        {"code": "D", "preds": ["A", "B"], "duration": 5},
    ])
    assert g["n_dummies"] == 1


def test_aoa_parallel_activities_split():
    # B, C cùng đi từ A tới D → phải tách bằng việc giả để không trùng cặp nút
    g = _aoa_checks([
        {"code": "A", "duration": 2},
        {"code": "B", "preds": ["A"], "duration": 3},
        {"code": "C", "preds": ["A"], "duration": 3},
        {"code": "D", "preds": ["B", "C"], "duration": 1},
    ])
    assert g["n_dummies"] == 1


def test_aoa_complex_network():
    _aoa_checks([
        {"code": "A", "duration": 2}, {"code": "B", "duration": 3}, {"code": "C", "duration": 4},
        {"code": "D", "preds": ["A"], "duration": 3},
        {"code": "E", "preds": ["A", "B"], "duration": 2},
        {"code": "F", "preds": ["B", "C"], "duration": 5},
        {"code": "G", "preds": ["D", "E"], "duration": 4},
        {"code": "H", "preds": ["E", "F"], "duration": 1},
        {"code": "I", "preds": ["G", "H"], "duration": 2},
        {"code": "J", "preds": ["F"], "duration": 6},
    ])


def test_build_aoa_empty():
    assert build_aoa([]) == {"nodes": [], "arcs": [], "n_dummies": 0}
