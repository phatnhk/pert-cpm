# -*- coding: utf-8 -*-
"""OCR THẬT trên ảnh đề mẫu (examples/de4_anh-qtdapm.png — ảnh chụp đề QTDAPM 2 câu,
Câu 2 có lời đề bên trái, bảng bên phải).

Cần tesseract trên máy (+ dữ liệu vie/eng trong pertcpm/models/tessdata). Máy chưa có
Tesseract thì các test này tự bỏ qua.
"""

import os

import pytest

from pertcpm.core.problem import solve_all
from pertcpm.ingest import ocr, parse_image

HERE = os.path.dirname(__file__)
IMG = os.path.join(HERE, "..", "examples", "de4_anh-qtdapm.png")

pytestmark = pytest.mark.skipif(
    not (ocr.tesseract_path() and ocr.tessdata_for("vie")),
    reason="máy chưa có Tesseract + dữ liệu tiếng Việt")


@pytest.fixture(scope="module")
def problems():
    with open(IMG, "rb") as f:
        return parse_image.problems_from_image_bytes(f.read(), "image/png", "de4", reader="ocr")


def test_two_problems_with_vietnamese_text(problems):
    assert [p.title for p in problems] == ["Câu 1", "Câu 2"]
    c1, c2 = problems
    assert c1.statement.startswith("Câu 1: Công ty phần mềm IMEX")        # có dấu
    assert "thực hiện" in c1.statement
    assert c1.requirements[0].startswith("a. Hãy ước lượng thời gian")
    assert c1.options.get("decimals") == 0
    # Câu 2: lời đề nằm BÊN TRÁI bảng — vẫn tách đúng và có dấu
    assert c2.statement.startswith("Câu 2: Công ty phần mềm SoftNet")
    assert "Bảo hiểm Xã hội" in c2.statement
    assert any(r.startswith("a) Thời gian bắt đầu sớm nhất") for r in c2.requirements)
    assert any("có dấu" in w for w in c1.warnings)


def test_tables_read_exactly(problems):
    c1, c2 = problems
    acts1 = {a.code: (a.preds, a.o, a.m, a.p) for a in c1.activities}
    assert acts1 == {
        "A": ([], 4, 8, 12), "B": ([], 4, 8, 18), "C": (["A"], 6, 10, 14),
        "D": (["A"], 6, 12, 20), "E": (["B", "C"], 5, 10, 14), "F": (["D"], 4, 8, 16),
        "G": (["E"], 4, 10, 16), "H": (["E", "D"], 6, 10, 14)}
    acts2 = {a.code: (a.preds, a.fixed_duration) for a in c2.activities}
    assert acts2 == {
        "A": ([], 5), "B": ([], 6), "C": (["A"], 4), "D": (["A"], 3), "E": (["A"], 1),
        "F": (["E"], 4), "G": (["D", "F"], 14), "H": (["B", "C"], 12), "I": (["G", "H"], 2)}


def test_solves_to_known_answers(problems):
    r1, r2 = solve_all(problems)
    assert r1.bundle.project_duration == 38
    assert r1.bundle.critical_paths == [["A", "C", "E", "G"], ["A", "C", "E", "H"]]
    assert r2.bundle.project_duration == 26
    assert r2.bundle.critical_paths == [["A", "E", "F", "G", "I"]]
