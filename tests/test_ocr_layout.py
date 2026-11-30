# -*- coding: utf-8 -*-
"""Kiểm thử dựng lại đề từ kết quả OCR (ô chữ + tọa độ) — không cần engine OCR thật.

Các ô được sinh giả lập theo bố cục đề QTDAPM: bảng tiêu đề trường, Câu 1 có bảng
PERT tiêu đề gộp 2 dòng, Câu 2 có bảng T cố định với lời đề nằm BÊN PHẢI bảng.
"""

from pertcpm.core.problem import solve_all
from pertcpm.ingest.ocr_layout import (
    OcrBox, boxes_to_blocks, group_lines, normalize_text, problems_from_boxes,
)

CHAR_W, LINE_H = 9, 20


def _page(spec):
    """spec: list (y, [(x, text), ...]) → list[OcrBox] (bề rộng ô ~ số ký tự)."""
    out = []
    for y, cells in spec:
        for cell in cells:
            x, text = cell[0], cell[1]
            x1 = cell[2] if len(cell) > 2 else x + CHAR_W * len(text)    # (x, chữ, x1) khi ô dính
            out.append(OcrBox(text, x, y, x1, y + LINE_H))
    return out


# Cột bảng Câu 1:  Activity | Predecessor | O | M | P | Expected time
C1 = [40, 160, 300, 380, 460, 560]
# Cột bảng Câu 2:  Công việc | Thời gian | Trước ; lời đề Câu 2 bắt đầu ở x=520
C2 = [40, 160, 300]

EXAM = [
    (10, [(40, "TRUONG DAI HOC KHOA HOC"), (520, "DE KIEM TRA")]),
    (35, [(520, "QUAN TRI PHAT TRIEN DU AN PHAN MEM HK1-2026")]),
    (70, [(40, "NỘI DUNG")]),
    (100, [(40, "Câu 1: Công ty phần mềm IMEX cần thực hiện một dự án bao gồm 8 công việc")]),
    (125, [(40, "được gán nhãn từ A đến H như bảng dưới đây.")]),
    (160, [(C1[0], "Activity"), (C1[1], "Predecessor"), (C1[3] - 20, "Time Estimates"),
           (C1[5], "Expected time")]),
    (185, [(C1[2], "Opt. (O)"), (C1[3], "Normal (M)"), (C1[4], "Pess. (P)")]),
    # OCR: dấu "--" đọc thành chữ Hán "一", ba số dính thành một ô
    (210, [(C1[0], "A"), (C1[1], "一"), (C1[2], "4 8 12", C1[4] + 18)]),
    (235, [(C1[0], "B"), (C1[1], "--"), (C1[2], "4"), (C1[3], "8"), (C1[4], "18")]),
    (260, [(C1[0], "C"), (C1[1], "A"), (C1[2], "6"), (C1[3], "1O"), (C1[4], "14")]),
    (285, [(C1[0], "D"), (C1[1], "A"), (C1[2], "6"), (C1[3], "12"), (C1[4], "20")]),
    (310, [(C1[0], "E"), (C1[1], "B，C"), (C1[2], "5"), (C1[3], "10"), (C1[4], "14")]),
    (335, [(C1[0], "F"), (C1[1], "D"), (C1[2], "4"), (C1[3], "8"), (C1[4], "16")]),
    (360, [(C1[0], "G"), (C1[1], "E"), (C1[2], "4"), (C1[3], "10"), (C1[4], "16")]),
    (385, [(C1[0], "H"), (C1[1], "E, D"), (C1[2], "6"), (C1[3], "10"), (C1[4], "14")]),
    (420, [(40, "a) Hãy ước lượng thời gian thực hiện của mỗi công việc theo phương pháp PERT")]),
    (445, [(40, "(làm tròn đến 0 chữ số thập phân).")]),
    (470, [(40, "b) Vẽ biểu đồ thanh ngang, tính thời gian dự phòng, đường găng.")]),
    # Câu 2: bảng bên trái, lời đề bên phải cùng hàng
    (510, [(C2[0], "Công việc"), (C2[1], "Thời gian (ngày)"), (C2[2], "Công việc đi trước"),
           (520, "Cau 2: Cong ty phan mem SoftNet trien khai du an")]),
    (535, [(C2[0], "A"), (C2[1], "5"), (C2[2], "-"),
           (520, "gom 9 cong viec tu A den I nhu bang ben.")]),
    (560, [(C2[0], "B"), (C2[1], "6"), (C2[2], "-"),
           (520, "Hay lap mang cong viec CPM va xac dinh:")]),
    (585, [(C2[0], "C"), (C2[1], "4"), (C2[2], "A"),
           (520, "a) Thoi gian bat dau som nhat cua cac cong viec.")]),
    (610, [(C2[0], "D"), (C2[1], "3"), (C2[2], "A"),
           (520, "b) Thoi gian du phong cua cac cong viec du an.")]),
    (635, [(C2[0], "E"), (C2[1], "1"), (C2[2], "A")]),
    (660, [(C2[0], "F"), (C2[1], "4"), (C2[2], "E")]),
    (685, [(C2[0], "G"), (C2[1], "14"), (C2[2], "D, F")]),
    (710, [(C2[0], "H"), (C2[1], "12"), (C2[2], "B, C")]),
    (735, [(C2[0], "I"), (C2[1], "2"), (C2[2], "G, H")]),
    (780, [(520, "Giáo viên ra đề")]),
]


def test_normalize_text():
    assert normalize_text("一") == "-" and normalize_text("B，C") == "B,C"
    assert normalize_text("1O") == "10" and normalize_text("Opt. (O)") == "Opt. (O)"
    assert normalize_text("  A   --  ") == "A --"


def test_group_lines_tolerates_small_vertical_offsets():
    boxes = [OcrBox("A", 0, 100, 10, 120), OcrBox("5", 100, 103, 110, 123),
             OcrBox("B", 0, 130, 10, 150)]
    assert [[b.text for b in ln] for ln in group_lines(boxes)] == [["A", "5"], ["B"]]


def test_exam_layout_two_problems():
    problems = problems_from_boxes(_page(EXAM), "de.png")
    assert [p.title for p in problems] == ["Câu 1", "Câu 2"]
    c1, c2 = problems

    # Câu 1: lời đề bị ngắt dòng được nối lại; bảng PERT 8 công việc đọc đúng cột
    assert c1.statement.endswith("như bảng dưới đây.")
    assert c1.requirements[0].startswith("a) Hãy ước lượng") and "(làm tròn" in c1.requirements[0]
    assert c1.options.get("decimals") == 0
    acts = {a.code: a for a in c1.activities}
    assert list(acts) == list("ABCDEFGH")
    assert (acts["A"].preds, acts["A"].o, acts["A"].m, acts["A"].p) == ([], 4, 8, 12)
    assert acts["C"].m == 10 and acts["E"].preds == ["B", "C"] and acts["H"].preds == ["E", "D"]

    # Câu 2: tiêu đề không dấu, lời đề nằm bên phải bảng; cột Trước ở CUỐI
    assert c2.statement.startswith("Cau 2: Cong ty phan mem SoftNet")
    assert "nhu bang ben." in c2.statement
    assert c2.requirements[1].startswith("a) Thoi gian bat dau")
    assert not any("Giáo viên" in r for r in c2.requirements)
    acts2 = {a.code: a for a in c2.activities}
    assert len(acts2) == 9 and acts2["G"].preds == ["D", "F"] and acts2["G"].fixed_duration == 14

    res = solve_all(problems)
    assert res[0].bundle.project_duration == 38
    assert res[0].bundle.critical_paths == [["A", "C", "E", "G"], ["A", "C", "E", "H"]]
    assert res[1].bundle.project_duration == 26


def test_single_table_without_heading():
    spec = [(0, [(0, "Mã"), (100, "Trước"), (200, "Thời gian")]),
            (25, [(0, "A"), (100, "-"), (200, "3")]),
            (50, [(0, "B"), (100, "A"), (200, "2")]),
            (75, [(0, "C"), (200, "4")])]          # cột Trước để trống (OCR không trả ô)
    problems = problems_from_boxes(_page(spec))
    assert [p.title for p in problems] == ["Bài 1"]
    acts = {a.code: a for a in problems[0].activities}
    assert acts["C"].preds == [] and acts["C"].fixed_duration == 4
    assert acts["B"].preds == ["A"]


def test_text_only_image_gives_no_table():
    blocks = boxes_to_blocks(_page([(0, [(0, "Chỉ có chữ, không có bảng.")])]))
    assert len(blocks) == 1 and not hasattr(blocks[0], "parsed")


def _padded(boxes, pad):
    """Giả lập engine nới khung chữ (RapidOCR): mỗi khung dày thêm pad×chiều cao,
    khung của hai dòng liền nhau chồng lên nhau."""
    return [OcrBox(b.text, b.x0 - pad * LINE_H, b.y0 - pad * LINE_H,
                   b.x1 + pad * LINE_H, b.y1 + pad * LINE_H) for b in boxes]


def test_padded_boxes_keep_side_table():
    for pad in (0.3, 0.6, 0.9):
        probs = problems_from_boxes(_padded(_page(EXAM), pad))
        assert [p.title for p in probs] == ["Câu 1", "Câu 2"], pad
        assert len(probs[1].activities) == 9, pad
        res = solve_all(probs)
        assert [r.bundle.project_duration for r in res] == [38, 26], pad


def test_unaccented_ocr_header_and_heading():
    """OCR không dấu đọc lệch: 'Ceu 2', 'Ceng viec', 'Thdi gian', 'di trudc', ô '8' → 'a'."""
    spec = [
        (10, [(40, "Ceu 2: Cong ty SoftNet trien khai du an nhu bang duoi.")]),
        (40, [(C2[0], "Ceng viec"), (C2[1], "Thdi gian (ngay)"), (C2[2], "Cong viee di trudc")]),
        (65, [(C2[0], "A"), (C2[1], "5"), (C2[2], "-")]),
        (90, [(C2[0], "B"), (C2[1], "6"), (C2[2], "-")]),
        (115, [(C2[0], "C"), (C2[1], "a"), (C2[2], "A")]),
        (140, [(C2[0], "D"), (C2[1], "3"), (C2[2], "A, B")]),
    ]
    (p,) = problems_from_boxes(_page(spec))
    assert p.title == "Câu 2"
    assert [(a.code, a.preds) for a in p.activities] == [
        ("A", []), ("B", []), ("C", ["A"]), ("D", ["A", "B"])]
    assert any("C chưa đọc được thời gian" in w for w in p.warnings)
