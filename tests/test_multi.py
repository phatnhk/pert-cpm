# -*- coding: utf-8 -*-
"""Kiểm thử: nạp NHIỀU bài từ .docx / JSON, giải lần lượt, xuất gộp — và các sửa lỗi nền.

Chạy: python -m pytest
"""

import datetime
import json
import os

import pytest

from pertcpm.core.explain import build_combined_markdown, build_markdown, requirement_hints
from pertcpm.core.export import export_combined, slug
from pertcpm.core.model import activities_from_records
from pertcpm.core.pert import compute_pert, round_half_up
from pertcpm.core.problem import (
    Problem, options_from_text, problems_from_json, problems_to_json, solve_all,
)
from pertcpm.core.solve import solve
from pertcpm.ingest import parse_docx
from pertcpm.ingest.parse_docx import parse_activity_table

HERE = os.path.dirname(__file__)
EXAMPLES = os.path.join(HERE, "..", "examples")


# --------------------------------------------------------------------------- #
#  GĐ0 — sửa lỗi nền
# --------------------------------------------------------------------------- #
def test_round_half_up_not_bankers():
    assert round_half_up(4.5) == 5 and round_half_up(5.5) == 6
    assert round_half_up(2.675, 2) == 2.68
    # O + 4M + P = 27 → TE = 4,5 → làm tròn LÊN thành 5 (round() của Python cho 4)
    rows = compute_pert(activities_from_records([{"code": "A", "o": 1, "m": 5, "p": 6}]))
    assert rows[0]["te_raw"] == 4.5 and rows[0]["te"] == 5


def test_branching_critical_paths():
    recs = [
        {"code": "A", "o": 4, "m": 8, "p": 12}, {"code": "B", "o": 4, "m": 8, "p": 18},
        {"code": "C", "preds": "A", "o": 6, "m": 10, "p": 14},
        {"code": "D", "preds": "A", "o": 6, "m": 12, "p": 20},
        {"code": "E", "preds": "B, C", "o": 5, "m": 10, "p": 14},
        {"code": "F", "preds": "D", "o": 4, "m": 8, "p": 16},
        {"code": "G", "preds": "E", "o": 4, "m": 10, "p": 16},
        {"code": "H", "preds": "E, D", "o": 6, "m": 10, "p": 14},
    ]
    b = solve(activities_from_records(recs))
    assert b.project_duration == 38
    assert b.critical_paths == [["A", "C", "E", "G"], ["A", "C", "E", "H"]]
    assert b.critical_paths_text() == "A → C → E → G ; A → C → E → H"
    assert "Có **2 đường găng**" in build_markdown(b)


def test_single_critical_path_unchanged():
    b = solve(activities_from_records([
        {"code": "A", "duration": 5}, {"code": "B", "preds": ["A"], "duration": 8},
        {"code": "C", "preds": ["A"], "duration": 3}, {"code": "D", "preds": ["B", "C"], "duration": 4},
    ]))
    assert b.critical_paths == [["A", "B", "D"]]


def test_table_columns_read_by_header_not_position():
    # Đề Câu 2: "Công việc | Thời gian | Công việc đi trước" — cột Trước nằm CUỐI
    rows = [["Công việc", "Thời gian (ngày)", "Công việc đi trước"],
            ["A", "5", "-"], ["B", "6", "-"], ["C", "4", "A"], ["D", "3", "A"],
            ["E", "1", "A"], ["F", "4", "E"], ["G", "14", "D, F"], ["H", "12", "B, C"],
            ["I", "2", "G, H"]]
    t = parse_activity_table(rows)
    assert t.roles == {0: "code", 1: "dur", 2: "pred"}
    acts = {a.code: a for a in t.activities}
    assert acts["G"].preds == ["D", "F"] and acts["G"].fixed_duration == 14
    b = solve(t.activities)
    assert b.project_duration == 26
    assert b.critical_paths == [["A", "E", "F", "G", "I"]]


def test_table_two_row_header_and_empty_expected_column():
    rows = [["Activity", "Predecessor", "Time Estimates", "Time Estimates", "Time Estimates", "Expected time"],
            ["", "", "Opt. (O)", "Normal (M)", "Pess. (P)", ""],
            ["A", "--", "4", "8", "12", ""], ["B", "A", "4", "8", "18", ""]]
    t = parse_activity_table(rows)
    assert [t.roles[c] for c in range(5)] == ["code", "pred", "o", "m", "p"]
    assert t.activities[1].preds == ["A"] and t.activities[1].p == 18


def test_table_without_header_guessed_from_content():
    t = parse_activity_table([["A", "-", "3", "5", "13"], ["B", "A", "2", "4", "6"],
                              ["C", "A, B", "1", "2", "3"]])
    assert t.activities[2].preds == ["A", "B"] and t.activities[0].o == 3


def test_non_activity_table_rejected():
    assert parse_activity_table([["TRƯỜNG ĐẠI HỌC", "ĐỀ KIỂM TRA"],
                                 ["Khoa CNTT", "Thời gian: 120 phút"]]) is None


# --------------------------------------------------------------------------- #
#  .docx nhiều bài — file mẫu tự sinh giống cấu trúc đề thật
# --------------------------------------------------------------------------- #
_TEXTBOX = """
<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
     xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
     xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
     xmlns:v="urn:schemas-microsoft-com:vml">
  <mc:AlternateContent>
    <mc:Choice Requires="wps"><w:drawing><wps:txbx><w:txbxContent>%s</w:txbxContent></wps:txbx></w:drawing></mc:Choice>
    <mc:Fallback><w:pict><v:textbox><w:txbxContent>%s</w:txbxContent></v:textbox></w:pict></mc:Fallback>
  </mc:AlternateContent>
</w:r>"""


def _p(text, numbered=False):
    num = ('<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
           if numbered else "")
    return ('<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '%s<w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (num, text))


def _fill(table, rows):
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            table.cell(r, c).text = val


@pytest.fixture()
def exam_docx(tmp_path):
    docx = pytest.importorskip("docx")
    from docx.oxml import parse_xml

    d = docx.Document()
    head = d.add_table(rows=1, cols=2)
    _fill(head, [["TRƯỜNG ĐẠI HỌC KHOA HỌC", "ĐỀ KIỂM TRA HK1"]])
    d.add_paragraph("NỘI DUNG")
    d.add_paragraph("Câu 1: Công ty IMEX cần thực hiện dự án gồm 8 công việc A đến H.")
    t1 = d.add_table(rows=10, cols=6)
    _fill(t1, [["Activity", "Predecessor", "Time Estimates", "Time Estimates", "Time Estimates", "Expected time"],
               ["", "", "Opt. (O)", "Normal (M)", "Pess. (P)", ""],
               ["A", "--", "4", "8", "12", ""], ["B", "--", "4", "8", "18", ""],
               ["C", "A", "6", "10", "14", ""], ["D", "A", "6", "12", "20", ""],
               ["E", "B, C", "5", "10", "14", ""], ["F", "D", "4", "8", "16", ""],
               ["G", "E", "4", "10", "16", ""], ["H", "E, D", "6", "10", "14", ""]])
    for text in ("Hãy ước lượng thời gian theo PERT (làm tròn đến 0 chữ số thập phân).",
                 "Vẽ biểu đồ thanh ngang, tính thời gian dự phòng và đường găng."):
        body = d.element.body                       # chèn TRƯỚC w:sectPr (phần tử cuối)
        body.insert(len(body) - 1, parse_xml(_p(text, numbered=True)))
    t2 = d.add_table(rows=10, cols=3)
    _fill(t2, [["Công việc", "Thời gian (ngày)", "Công việc đi trước"],
               ["A", "5", "-"], ["B", "6", "-"], ["C", "4", "A"], ["D", "3", "A"],
               ["E", "1", "A"], ["F", "4", "E"], ["G", "14", "D, F"], ["H", "12", "B, C"],
               ["I", "2", "G, H"]])
    # Lời Câu 2 nằm trong text box neo ở ô cuối của bảng (kiểu "bảng bên")
    inner = "".join([
        _p("Câu 2: Công ty SoftNet triển khai dự án gồm 9 công việc A đến I, bắt đầu ngày 07/09/2026."),
        _p("Hãy lập mạng công việc CPM và xác định:"),
        _p("Thời gian bắt đầu sớm nhất, kết thúc muộn nhất.", numbered=True),
        _p("Thời gian dự phòng của các công việc.", numbered=True),
    ])
    t2.cell(9, 2).paragraphs[0]._p.append(parse_xml(_TEXTBOX % (inner, inner)))
    d.add_paragraph("Giáo viên ra đề")
    path = tmp_path / "de_hai_cau.docx"
    d.save(str(path))
    return str(path)


def test_docx_two_problems(exam_docx):
    imp = parse_docx.extract_problems(exam_docx)
    assert len(imp.tables) == 2                      # bảng tiêu đề trường bị loại
    assert [p.title for p in imp.problems] == ["Câu 1", "Câu 2"]
    c1, c2 = imp.problems
    assert c1.has_pert and len(c1.activities) == 8 and c1.options == {"decimals": 0}
    assert c1.requirements[0].startswith("a) Hãy ước lượng")
    assert c1.requirements[1].startswith("b) Vẽ biểu đồ")
    # Câu 2: lời đề lấy từ text box (chỉ 1 lần dù Word lưu 2 bản), bảng gắn đúng
    assert c2.statement.startswith("Câu 2: Công ty SoftNet")
    assert c2.requirements == ["Hãy lập mạng công việc CPM và xác định:",
                               "a) Thời gian bắt đầu sớm nhất, kết thúc muộn nhất.",
                               "b) Thời gian dự phòng của các công việc."]
    assert not c2.has_pert and len(c2.activities) == 9
    assert c2.options["start_date"] == datetime.date(2026, 9, 7)
    assert not any("Giáo viên" in r for r in c1.requirements + c2.requirements)

    res = solve_all(imp.problems)
    assert [r.ok for r in res] == [True, True]
    b1, b2 = res[0].bundle, res[1].bundle
    assert b1.durations == {"A": 8, "B": 9, "C": 10, "D": 12, "E": 10, "F": 9, "G": 10, "H": 10}
    assert b1.project_duration == 38
    assert b1.critical_paths == [["A", "C", "E", "G"], ["A", "C", "E", "H"]]
    assert b2.project_duration == 26 and b2.critical_paths == [["A", "E", "F", "G", "I"]]
    slack2 = {r["name"]: r["total_slack_days"] for r in b2.cpm["rows"]}
    assert (slack2["B"], slack2["C"], slack2["D"], slack2["H"]) == (6, 3, 2, 3)


def test_docx_legacy_api_still_works(exam_docx):
    assert parse_docx.list_tables(exam_docx) == [1, 2]
    assert [a.code for a in parse_docx.extract(exam_docx, 2)][-1] == "I"
    with pytest.raises(ValueError):
        parse_docx.extract(exam_docx, 3)


def test_docx_without_headings_one_problem_per_table(tmp_path):
    docx = pytest.importorskip("docx")
    d = docx.Document()
    for k in range(2):
        d.add_paragraph("Cho bảng công việc sau:")
        t = d.add_table(rows=3, cols=3)
        _fill(t, [["Mã", "Trước", "Thời gian"], ["A", "-", str(3 + k)], ["B", "A", "2"]])
    path = tmp_path / "khong_tieu_de.docx"
    d.save(str(path))
    imp = parse_docx.extract_problems(str(path))
    assert [p.title for p in imp.problems] == ["Bài 1", "Bài 2"]
    assert [solve(p.activities).project_duration for p in imp.problems] == [5, 6]


# --------------------------------------------------------------------------- #
#  JSON nhiều bài, tùy chọn từ lời đề, giải lần lượt, xuất gộp
# --------------------------------------------------------------------------- #
def test_json_multi_example_and_roundtrip():
    with open(os.path.join(EXAMPLES, "de3_hai-bai.json"), encoding="utf-8") as f:
        problems = problems_from_json(json.load(f))
    assert [p.title for p in problems] == ["Câu 1", "Câu 2"]
    assert problems[1].options["start_date"] == datetime.date(2026, 9, 8)
    again = problems_from_json(json.loads(json.dumps(problems_to_json(problems))))
    assert [len(p.activities) for p in again] == [6, 7]
    # mảng công việc kiểu cũ = 1 bài
    with open(os.path.join(EXAMPLES, "de1_dat-lich-kham.json"), encoding="utf-8") as f:
        assert len(problems_from_json(json.load(f))) == 1


def test_options_from_text():
    assert options_from_text("ước lượng (làm tròn đến 2 chữ số thập phân)") == {"decimals": 2}
    assert options_from_text("làm tròn đến số nguyên") == {"decimals": 0}
    o = options_from_text("Dự án bắt đầu ngày 08/09/2026, làm việc cả tuần.")
    assert o == {"start_date": datetime.date(2026, 9, 8), "calendar": "7day"}
    assert options_from_text("Hạn nộp 01/01/2027") == {}     # ngày không gắn với 'bắt đầu'


def test_solve_all_isolates_errors():
    good = Problem("Câu 1", activities=activities_from_records([{"code": "A", "duration": 2}]))
    bad = Problem("Câu 2", activities=activities_from_records(
        [{"code": "A", "preds": ["Z"], "duration": 2}]))
    empty = Problem("Câu 3")
    seen = []
    res = solve_all([good, bad, empty], progress=lambda i, n, t: seen.append((i, n, t)))
    assert [r.ok for r in res] == [True, False, False]
    assert "Z" in res[1].error and "chưa có bảng" in res[2].error
    assert seen[0] == (0, 3, "Câu 1") and seen[-1] == (3, 3, "")


def test_requirement_hints():
    b = solve(activities_from_records([{"code": "A", "o": 1, "m": 2, "p": 3}]))
    hints = requirement_hints(b, "b) Vẽ biểu đồ thanh ngang; đường gantt và thời gian hoàn thành")
    assert any("Gantt" in h for h in hints) and any("đường găng" in h for h in hints)
    assert any("kết luận" in h for h in hints)


def test_export_combined(tmp_path):
    with open(os.path.join(EXAMPLES, "de3_hai-bai.json"), encoding="utf-8") as f:
        problems = problems_from_json(json.load(f))
    problems.append(Problem("Câu 3"))                      # bài lỗi vẫn có mặt trong file
    res = solve_all(problems)
    files = export_combined(res, tmp_path / "loi-giai.md")
    md = (tmp_path / "loi-giai.md").read_text(encoding="utf-8")
    assert files[0].name == "loi-giai.md" and len(files) == 1 + 2 * 3
    assert "## Câu 1" in md and "## Câu 2" in md and "**Không giải được:**" in md
    assert "### 1. Dữ liệu đề bài" in md                    # tiêu đề con bị hạ cấp
    assert "](loi-giai_hinh/cau-2_aoa.png)" in md
    assert (tmp_path / "loi-giai_hinh" / "cau-1_gantt.png").read_bytes().startswith(b"\x89PNG")
    assert "Gồm 3 bài, giải được 2" in build_combined_markdown(res)


def test_slug():
    assert slug("Câu 1") == "cau-1" and slug("Bài tập 12 (đề B)") == "bai-tap-12-de-b"
