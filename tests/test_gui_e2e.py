# -*- coding: utf-8 -*-
"""Kiểm thử END-TO-END giao diện: lái MainWindow thật như người dùng bấm nút.

Nạp đề (đề mẫu / nhập tay / dán văn bản / .json / .docx / ảnh) → Giải / Giải tất cả →
soát kết quả trên các tab → Xuất .md / .png. Chạy ẩn (Qt offscreen), không hiện cửa sổ;
mọi hộp thoại chọn file / thông báo được thay bằng câu trả lời tự động.

Chạy: python -m pytest tests/test_gui_e2e.py -v
"""

import json
import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QFileDialog, QInputDialog, QMessageBox, QTableWidgetItem,
)

from pertcpm.ui import main_window as mw_mod  # noqa: E402
from pertcpm.ui.main_window import MainWindow  # noqa: E402
from pertcpm.ui.paste_dialog import PasteDialog  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
PNG_SIG = b"\x89PNG\r\n\x1a\n"


# --------------------------------------------------------------------------- #
#  Hạ tầng
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dialogs(monkeypatch):
    """Ghi lại mọi QMessageBox thay vì hiện ra (hiện ra sẽ treo test)."""
    log = []

    def record(kind, answer=None):
        def f(parent, title, text, *a, **k):
            log.append((kind, title, text))
            return answer
        return staticmethod(f)

    monkeypatch.setattr(QMessageBox, "information", record("information"))
    monkeypatch.setattr(QMessageBox, "warning", record("warning"))
    monkeypatch.setattr(QMessageBox, "critical", record("critical"))
    monkeypatch.setattr(QMessageBox, "question", record("question", QMessageBox.Yes))
    return log


@pytest.fixture
def win(qapp, dialogs):
    w = MainWindow()
    w.show()
    qapp.processEvents()
    yield w
    for worker in (w._worker, w._solve_worker, w.result_panel._worker):
        if worker is not None:
            worker.wait(30000)
    w.close()
    w.deleteLater()
    qapp.processEvents()


def click(w, text):
    """Bấm nút trên thanh công cụ theo nhãn (đi qua đúng đường signal/slot thật)."""
    acts = [a for a in w.findChildren(QAction) if a.text().strip() == text]
    assert acts, "Không thấy nút %r" % text
    acts[0].trigger()


def wait_worker(w, attr="_solve_worker", timeout=120):
    """Chờ luồng nền xong và tín hiệu done/failed của nó đã về tới GUI."""
    end = time.monotonic() + timeout
    while True:
        QApplication.processEvents()
        worker = getattr(w, attr)
        if worker is not None and worker.isFinished():
            break
        if time.monotonic() > end:
            raise AssertionError("Quá %ds mà %s chưa xong" % (timeout, attr))
        time.sleep(0.01)
    for _ in range(5):
        QApplication.processEvents()


def table_rows(t):
    return [[t.item(r, c).text() if t.item(r, c) else "" for c in range(t.columnCount())]
            for r in range(t.rowCount())]


def fill_grid(w, rows):
    """Gõ tay vào lưới nhập: mỗi dòng = (Mã, Mô tả, Trước, O, M, P, T cố định)."""
    t = w.input_panel.table
    w.input_panel.clear_rows()
    for row in rows:
        w.input_panel.add_row()
        r = t.rowCount() - 1
        for c, v in enumerate(row):
            t.setItem(r, c, QTableWidgetItem(str(v)))


def pick_example(monkeypatch, name):
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: (name, True)))


def save_to(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(path), "")))


def open_file(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(path), "")))


def assert_solved(w, path_text, days):
    summary = w.result_panel.cpm_summary.text()
    assert path_text in summary, summary
    assert "%d ngày làm việc" % days in summary, summary
    assert w.result_panel.bundle().project_duration == days
    assert w.statusBar().currentMessage().startswith("Xong")


# --------------------------------------------------------------------------- #
#  Quy trình 1 bài
# --------------------------------------------------------------------------- #
def test_example_load_solve_and_show_all_tabs(win, monkeypatch, dialogs):
    pick_example(monkeypatch, "de1_dat-lich-kham.json")
    click(win, "Đề mẫu…")
    assert [a.code for a in win.input_panel.activities()] == list("ABCDEF")

    click(win, "▶  Giải")
    wait_worker(win)
    assert not dialogs, dialogs

    rp = win.result_panel
    assert_solved(win, "A → B → D → F", 23)
    assert len(table_rows(rp.tbl_input)) == 6
    pert = {r[0]: r[6] for r in table_rows(rp.tbl_pert)}          # cột TE
    assert pert == {"A": "6", "B": "4", "C": "5", "D": "9", "E": "7", "F": "4"}
    cpm = {r[0]: r for r in table_rows(rp.tbl_cpm)}
    assert [k for k, r in cpm.items() if r[7] == "có"] == ["A", "B", "D", "F"]
    assert cpm["C"][6] == "1" and cpm["E"][6] == "1"                # dự phòng
    for png in (rp.gantt_png(), rp.aon_png(), rp.aoa_png()):
        assert png.startswith(PNG_SIG)
    for view in (rp.gantt_view, rp.aon_view, rp.aoa_view):
        assert not view.pixmap().isNull()
    md = rp.current_markdown()
    assert "TE = (3 + 4·5 + 13) / 6" in md and "23" in md
    assert rp.currentWidget() is rp._expl_tab


def test_export_markdown_gantt_and_diagrams(win, monkeypatch, tmp_path, dialogs):
    pick_example(monkeypatch, "de2_tmdt-noi-bo.json")
    click(win, "Đề mẫu…")
    click(win, "▶  Giải")
    wait_worker(win)
    assert_solved(win, "A → B → C → E → F → G", 33)

    save_to(monkeypatch, tmp_path / "loi-giai.md")
    click(win, "Xuất .md")
    md = (tmp_path / "loi-giai.md").read_text(encoding="utf-8")
    assert md == win.result_panel.current_markdown() and "33" in md

    save_to(monkeypatch, tmp_path / "gantt.png")
    click(win, "Lưu Gantt .png")
    assert (tmp_path / "gantt.png").read_bytes().startswith(PNG_SIG)

    for kind in ("aon", "aoa"):
        save_to(monkeypatch, tmp_path / ("%s.png" % kind))
        win._export_diagram(kind)                    # mục trong menu "Lưu sơ đồ"
        assert (tmp_path / ("%s.png" % kind)).read_bytes().startswith(PNG_SIG)
    assert not dialogs, dialogs


def test_open_diagram_windows(win, monkeypatch, dialogs):
    click(win, "Sơ đồ AON")                         # chưa giải → báo, không mở
    assert dialogs and dialogs[-1][0] == "information"
    dialogs.clear()

    pick_example(monkeypatch, "de1_dat-lich-kham.json")
    click(win, "Đề mẫu…")
    click(win, "▶  Giải")
    wait_worker(win)
    click(win, "Sơ đồ AON")
    click(win, "Sơ đồ AOA")
    rp = win.result_panel
    assert rp._aon_win.isVisible() and rp._aoa_win.isVisible()
    assert rp.currentWidget() is rp.aoa_view
    assert not dialogs, dialogs


def test_manual_entry_fixed_durations(win, dialogs):
    fill_grid(win, [
        ("A", "Phân tích", "-", "", "", "", 5),
        ("B", "Thiết kế", "A", "", "", "", 8),
        ("C", "Mua sắm", "A", "", "", "", 3),
        ("D", "Triển khai", "B, C", "", "", "", 4),
    ])
    win.input_panel.use_dates.setChecked(False)
    click(win, "▶  Giải")
    wait_worker(win)
    assert_solved(win, "A → B → D", 17)
    assert table_rows(win.result_panel.tbl_pert) == [["Đề không có O/M/P — bỏ qua bước PERT."]]
    assert not dialogs, dialogs


def test_finish_date_uses_start_date_and_calendar(win, monkeypatch, dialogs):
    import datetime
    pick_example(monkeypatch, "de1_dat-lich-kham.json")
    click(win, "Đề mẫu…")
    win.input_panel.set_options({"start_date": datetime.date(2026, 9, 8), "calendar": "5day"})
    click(win, "▶  Giải")
    wait_worker(win)
    assert "Hoàn thành:</b> 2026-10-08" in win.result_panel.cpm_summary.text()

    win.input_panel.set_options({"calendar": "7day"})              # làm cả tuần → xong sớm hơn
    click(win, "▶  Giải")
    wait_worker(win)
    assert "Hoàn thành:</b> 2026-09-30" in win.result_panel.cpm_summary.text()
    assert not dialogs, dialogs


def test_edit_after_solve_resolves_with_new_data(win, monkeypatch, dialogs):
    pick_example(monkeypatch, "de1_dat-lich-kham.json")
    click(win, "Đề mẫu…")
    click(win, "▶  Giải")
    wait_worker(win)
    assert win.result_panel.bundle().project_duration == 23

    t = win.input_panel.table                         # C: M 4 → 10 ⇒ TE 9, đường găng đổi
    t.setItem(2, 4, QTableWidgetItem("10"))
    click(win, "▶  Giải")
    wait_worker(win)
    b = win.result_panel.bundle()
    assert b.durations["C"] == 9
    assert b.project_duration == 26 and b.critical_paths == [["A", "C", "E", "F"]]
    assert not dialogs, dialogs


def test_paste_dialog_flow(win, monkeypatch, dialogs):
    text = ("Công việc | Trước | O | M | P\n"
            "A | - | 3 | 5 | 13\nB | A | 2 | 4 | 6\nC | A | 3 | 4 | 11\n"
            "D | B | 5 | 8 | 17\nE | C | 4 | 6 | 14\nF | D, E | 2 | 4 | 6\n")

    def fake_exec(dlg):
        dlg.editor.setPlainText(text)
        dlg._parse()                                   # nút "Phân tích ↓"
        assert dlg.preview.rowCount() == 6
        return 1                                       # "Nạp vào lưới"

    monkeypatch.setattr(PasteDialog, "exec", fake_exec)
    click(win, "Dán văn bản…")
    assert len(win.input_panel.activities()) == 6
    click(win, "▶  Giải")
    wait_worker(win)
    assert_solved(win, "A → B → D → F", 23)
    assert not dialogs, dialogs


def test_open_json_file(win, monkeypatch, tmp_path, dialogs):
    open_file(monkeypatch, EXAMPLES / "de2_tmdt-noi-bo.json")
    click(win, "Mở .json…")
    assert len(win.input_panel.activities()) == 7

    bad = tmp_path / "hong.json"
    bad.write_text("{ không phải json", encoding="utf-8")
    open_file(monkeypatch, bad)
    click(win, "Mở .json…")
    assert dialogs[-1][:2] == ("critical", "Lỗi đọc JSON")
    assert len(win.input_panel.activities()) == 7    # đề cũ vẫn còn


def test_open_docx_file(win, monkeypatch, tmp_path, dialogs):
    docx = pytest.importorskip("docx")
    doc = docx.Document()
    doc.add_paragraph("Cho bảng công việc sau:")
    rows = [("Công việc", "Công việc trước", "Thời gian (ngày)"),
            ("A", "-", "5"), ("B", "A", "8"), ("C", "A", "3"), ("D", "B, C", "4")]
    table = doc.add_table(rows=len(rows), cols=3)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            table.cell(r, c).text = v
    path = tmp_path / "de.docx"
    doc.save(path)

    open_file(monkeypatch, path)
    click(win, "Mở .docx…")
    assert [a.code for a in win.input_panel.activities()] == list("ABCD")
    click(win, "▶  Giải")
    wait_worker(win)
    assert_solved(win, "A → B → D", 17)
    assert not dialogs, dialogs


# --------------------------------------------------------------------------- #
#  Đề nhiều bài
# --------------------------------------------------------------------------- #
def test_multi_problem_solve_all_switch_and_export(win, monkeypatch, tmp_path, dialogs):
    pick_example(monkeypatch, "de3_hai-bai.json")
    click(win, "Đề mẫu…")
    pl = win.problem_list
    assert not pl.isHidden() and pl.list.count() == 2

    click(win, "▶▶  Giải tất cả")
    wait_worker(win)
    assert [pl.list.item(i).text()[0] for i in range(2)] == ["✔", "✔"]
    assert win.result_panel.bundle().project_duration == 23        # đang xem Câu 1

    pl.list.setCurrentRow(1)                                         # chuyển sang Câu 2
    QApplication.processEvents()
    assert win._cur == 1
    assert win.result_panel.bundle().project_duration == 33
    assert len(win.input_panel.activities()) == 7

    save_to(monkeypatch, tmp_path / "loi-giai.md")
    click(win, "Xuất .md")
    md = (tmp_path / "loi-giai.md").read_text(encoding="utf-8")
    assert "Câu 1" in md and "Câu 2" in md
    imgs = sorted(p.name for p in (tmp_path / "loi-giai_hinh").iterdir())
    assert len(imgs) == 6 and all(n.endswith(".png") for n in imgs)
    for n in imgs:
        assert "loi-giai_hinh/" + n in md
    assert not dialogs, dialogs


def test_multi_problem_export_asks_when_some_unsolved(win, monkeypatch, tmp_path, dialogs):
    pick_example(monkeypatch, "de3_hai-bai.json")
    click(win, "Đề mẫu…")
    click(win, "▶  Giải")                       # chỉ giải Câu 1
    wait_worker(win)
    save_to(monkeypatch, tmp_path / "x.md")
    click(win, "Xuất .md")
    assert dialogs[-1][:2] == ("question", "Còn bài chưa giải")
    md = (tmp_path / "x.md").read_text(encoding="utf-8")
    assert "Câu 1" in md


# --------------------------------------------------------------------------- #
#  Lỗi & trường hợp biên
# --------------------------------------------------------------------------- #
def test_solve_empty_grid_warns(win, dialogs):
    win.input_panel.clear_rows()
    click(win, "▶  Giải")
    assert dialogs == [("information", "Chưa có dữ liệu", "Bảng công việc đang trống.")]
    assert win._solve_worker is None


def test_export_before_solve_warns(win, dialogs):
    click(win, "Xuất .md")
    click(win, "Lưu Gantt .png")
    assert [d[1] for d in dialogs] == ["Chưa có kết quả", "Chưa có Gantt"]


@pytest.mark.parametrize("rows, needle", [
    ([("A", "", "B", 1, 2, 3, ""), ("B", "", "-", 1, 2, 3, "")], "B"),          # tham chiếu tới sau
    ([("A", "", "-", 1, 2, 3, ""), ("B", "", "Z", 1, 2, 3, "")], "Z"),          # mã không tồn tại
    ([("A", "", "-", "", "", "", ""), ("B", "", "A", 1, 2, 3, "")], "A"),       # thiếu thời gian
    ([("A", "", "-", 1, 2, 3, ""), ("A", "", "-", 1, 2, 3, "")], "trùng"),      # trùng mã
])
def test_invalid_input_reports_error_without_crash(win, dialogs, rows, needle):
    fill_grid(win, rows)
    click(win, "▶  Giải")
    wait_worker(win)
    assert dialogs and dialogs[-1][:2] == ("critical", "Không giải được")
    assert needle in dialogs[-1][2]
    assert win.result_panel.bundle() is None
    assert QApplication.overrideCursor() is None          # con trỏ chờ đã được trả lại


@pytest.mark.parametrize("action", ["▶  Giải", "▶▶  Giải tất cả", "Xuất .md"])
def test_non_numeric_cell_reports_error(win, dialogs, action):
    fill_grid(win, [("A", "", "-", "ba", 2, 3, "")])
    click(win, action)
    assert dialogs == [("critical", "Dữ liệu không hợp lệ",
                        "Dòng 1 (công việc A), cột “O”: “ba” không phải là số.")]
    assert win._solve_worker is None


def test_invalid_cell_blocks_switching_problem(win, monkeypatch, dialogs):
    pick_example(monkeypatch, "de3_hai-bai.json")
    click(win, "Đề mẫu…")
    win.input_panel.table.setItem(0, 3, QTableWidgetItem("x"))
    win.problem_list.list.setCurrentRow(1)
    QApplication.processEvents()
    assert dialogs and dialogs[-1][1] == "Dữ liệu không hợp lệ"
    assert win._cur == 0 and win.problem_list.current_index() == 0
    assert win.input_panel.table.item(0, 3).text() == "x"      # chưa mất chỗ đang sửa


def test_double_solve_click_runs_once(win, monkeypatch, dialogs):
    pick_example(monkeypatch, "de1_dat-lich-kham.json")
    click(win, "Đề mẫu…")
    click(win, "▶  Giải")
    first = win._solve_worker
    click(win, "▶  Giải")                        # bấm lần 2 khi đang giải → bỏ qua
    assert win._solve_worker is first
    wait_worker(win)
    assert_solved(win, "A → B → D → F", 23)


def test_double_image_open_runs_once(win, monkeypatch, dialogs):
    import threading
    from pertcpm.core.problem import Problem
    from pertcpm.core.model import Activity
    from pertcpm.ingest import parse_image

    gate, calls = threading.Event(), []

    def slow_extract(path):
        calls.append(path)
        gate.wait(10)
        return [Problem(title="Bài 1", activities=[Activity("A", fixed_duration=2)])]

    monkeypatch.setattr(parse_image, "ready", lambda *a: (True, ""))
    monkeypatch.setattr(parse_image, "extract_problems", slow_extract)
    monkeypatch.setattr(mw_mod.ImportDialog, "exec", lambda self: 1)
    win._read_image("a.png")
    first = win._worker
    win._read_image("b.png")                      # bấm lần 2 khi đang đọc → bỏ qua
    assert win._worker is first
    assert "Đang đọc ảnh trước đó" in win.statusBar().currentMessage()
    gate.set()
    wait_worker(win, "_worker")
    assert calls == ["a.png"]
    assert [a.code for a in win.input_panel.activities()] == ["A"]


def test_double_deepen_click_runs_once(win, monkeypatch, dialogs):
    import threading
    from pertcpm.llm import client as llm

    gate, calls = threading.Event(), []

    def slow_deepen(md):
        calls.append(md)
        gate.wait(10)
        return "Diễn giải thêm."

    monkeypatch.setattr(llm, "ready", lambda *a: (True, ""))
    monkeypatch.setattr(llm, "resolve_backend", lambda *a: (llm.BACKEND_API, ""))
    monkeypatch.setattr(llm, "deepen_explanation", slow_deepen)
    pick_example(monkeypatch, "de1_dat-lich-kham.json")
    click(win, "Đề mẫu…")
    click(win, "▶  Giải")
    wait_worker(win)

    rp = win.result_panel
    assert rp.btn_deepen.isEnabled()
    rp.btn_deepen.click()
    rp._deepen()                                  # gọi lần 2 khi đang chạy → bỏ qua
    click(win, "▶  Giải")                         # giải lại không được bật lại nút giữa chừng
    wait_worker(win)
    assert not rp.btn_deepen.isEnabled()
    gate.set()
    rp._worker.wait(10000)
    for _ in range(5):
        QApplication.processEvents()
    assert len(calls) == 1
    assert rp.btn_deepen.isEnabled()
    assert "Diễn giải thêm." in rp.explain_view.toMarkdown()


# --------------------------------------------------------------------------- #
#  Đọc đề từ ảnh (OCR offline) — bỏ qua nếu máy chưa có engine OCR
# --------------------------------------------------------------------------- #
def test_image_example_via_ocr(win, monkeypatch, dialogs):
    from pertcpm.ingest import parse_image
    from pertcpm.llm import client as llm

    ok, why = parse_image.ready()
    if not ok or llm.get_image_reader() == llm.READER_CLAUDE:
        pytest.skip("Không chạy OCR offline trên máy này: %s" % why)

    monkeypatch.setattr(mw_mod.ImportDialog, "exec", lambda self: 1)
    pick_example(monkeypatch, "de4_anh-qtdapm.png")
    click(win, "Đề mẫu…")
    wait_worker(win, "_worker", timeout=300)
    assert not any(d[0] == "critical" for d in dialogs), dialogs
    assert [len(p.activities) for p in win._problems] == [8, 9]
    click(win, "▶▶  Giải tất cả")
    wait_worker(win)
    assert [r.bundle.project_duration for r in win._results] == [38, 26]
