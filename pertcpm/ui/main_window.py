# -*- coding: utf-8 -*-
"""Cửa sổ chính: nạp đề (một hay NHIỀU bài) → Giải / Giải tất cả → xem lời giải từng
bài, xuất .md (gộp mọi bài kèm ảnh) / .png (Gantt, AON, AOA)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QInputDialog, QMainWindow, QMenu, QMessageBox, QSplitter,
    QToolButton, QVBoxLayout, QWidget,
)

from ..core.problem import Problem, ProblemResult, problems_from_json, solve_all, solve_problem
from ..ingest import parse_docx
from .import_dialog import ImportDialog
from .input_panel import InputPanel
from .paste_dialog import PasteDialog
from .problem_list import ProblemList
from .result_panel import ResultPanel
from .settings_dialog import SettingsDialog
from .worker import ProgressWorker, Worker


def _examples_dir() -> Path:
    """Thư mục examples/ — khi đóng gói .exe thì nằm trong thư mục giải nén tạm."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "examples"
    return Path(__file__).resolve().parents[2] / "examples"


_EXAMPLES = _examples_dir()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PERT-CPM Solver")
        self.resize(1240, 780)
        self._worker: Worker | None = None
        self._solve_worker: Worker | None = None

        # Trạng thái đề: luôn có ít nhất 1 bài (nhập tay = "Bài 1")
        self._problems: list[Problem] = [Problem(title="Bài 1")]
        self._results: list[ProblemResult | None] = [None]
        self._cur = 0
        self._snapshot = None        # dữ liệu bài hiện tại lúc nạp/giải — để biết đã sửa chưa

        self.problem_list = ProblemList()
        self.problem_list.current_changed.connect(self._select_problem)
        self.input_panel = InputPanel()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(4)
        lv.addWidget(self.problem_list)
        lv.addWidget(self.input_panel, 1)

        self.result_panel = ResultPanel()
        split = QSplitter(Qt.Horizontal)
        split.addWidget(left)
        split.addWidget(self.result_panel)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([470, 770])
        self.setCentralWidget(split)

        self._build_toolbar()
        self.statusBar().showMessage("Nạp đề rồi bấm Giải (Ctrl+Enter). Đề nhiều bài: Giải tất cả "
                                     "(Ctrl+Shift+Enter).")
        self.input_panel.add_row()

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self):
        tb = self.addToolBar("Chính")
        tb.setMovable(False)

        for text, slot in (("Đề mẫu…", self._load_example), ("Mở .docx…", self._open_docx),
                           ("Dán văn bản…", self._open_paste), ("Mở ảnh…", self._open_image),
                           ("Mở .json…", self._open_json)):
            act = QAction(text, self)
            act.triggered.connect(slot)
            tb.addAction(act)

        tb.addSeparator()
        act_solve = QAction("▶  Giải", self)
        act_solve.setToolTip("Giải bài đang chọn (Ctrl+Enter)")
        act_solve.setShortcut(QKeySequence("Ctrl+Return"))
        act_solve.triggered.connect(self._solve)
        tb.addAction(act_solve)
        act_all = QAction("▶▶  Giải tất cả", self)
        act_all.setToolTip("Giải lần lượt mọi bài trong đề (Ctrl+Shift+Enter)")
        act_all.setShortcut(QKeySequence("Ctrl+Shift+Return"))
        act_all.triggered.connect(self._solve_all)
        tb.addAction(act_all)

        tb.addSeparator()
        act_aon = QAction("Sơ đồ AON", self)
        act_aon.setToolTip("Mở sơ đồ mạng AON — công việc trên nút (Ctrl+1)")
        act_aon.setShortcut(QKeySequence("Ctrl+1"))
        act_aon.triggered.connect(lambda: self.result_panel.open_diagram("aon"))
        tb.addAction(act_aon)
        act_aoa = QAction("Sơ đồ AOA", self)
        act_aoa.setToolTip("Mở sơ đồ mạng AOA — công việc trên mũi tên (Ctrl+2)")
        act_aoa.setShortcut(QKeySequence("Ctrl+2"))
        act_aoa.triggered.connect(lambda: self.result_panel.open_diagram("aoa"))
        tb.addAction(act_aoa)

        tb.addSeparator()
        act_md = QAction("Xuất .md", self)
        act_md.setToolTip("Xuất lời giải. Đề nhiều bài: gộp mọi bài đã giải + thư mục ảnh")
        act_md.triggered.connect(self._export_md)
        tb.addAction(act_md)
        act_png = QAction("Lưu Gantt .png", self)
        act_png.triggered.connect(self._export_png)
        tb.addAction(act_png)

        save_menu = QMenu(self)
        save_menu.addAction("Sơ đồ AON .png", lambda: self._export_diagram("aon"))
        save_menu.addAction("Sơ đồ AOA .png", lambda: self._export_diagram("aoa"))
        btn_save = QToolButton(self)
        btn_save.setText("Lưu sơ đồ")
        btn_save.setToolTip("Lưu ảnh sơ đồ mạng AON / AOA")
        btn_save.setMenu(save_menu)
        btn_save.setPopupMode(QToolButton.InstantPopup)
        tb.addWidget(btn_save)

        tb.addSeparator()
        act_set = QAction("Cài đặt…", self)
        act_set.triggered.connect(self._open_settings)
        tb.addAction(act_set)

    # ------------------------------------------------------------------ quản lý nhiều bài
    def _set_problems(self, problems: list[Problem], message: str = ""):
        """Thay toàn bộ đề đang mở bằng ``problems`` và hiện bài đầu tiên."""
        if not problems:
            return
        self._problems = problems
        self._results = [None] * len(problems)
        self._cur = 0
        self.problem_list.set_problems(problems, 0)
        self._load_into_panel(0)
        self.result_panel.clear_results("Chưa giải — bấm Giải (Ctrl+Enter)%s."
                                        % (" hoặc Giải tất cả (Ctrl+Shift+Enter)"
                                           if len(problems) > 1 else ""))
        if message:
            self.statusBar().showMessage(message)

    def _load_into_panel(self, i: int):
        p = self._problems[i]
        self.input_panel.set_activities(p.activities)
        self.input_panel.set_options(p.options)
        self._snapshot = self._panel_state()

    def _panel_state(self):
        acts = [a.to_dict() for a in self.input_panel.activities()]
        return json.dumps([acts, self.input_panel.options()], default=str, sort_keys=True)

    def _sync_current(self):
        """Lưu lưới + tùy chọn đang hiện vào bài hiện tại; đã sửa thì kết quả cũ hết hiệu lực."""
        if not self._problems:
            return
        p = self._problems[self._cur]
        p.activities = self.input_panel.activities()
        p.options = dict(self.input_panel.options())
        state = self._panel_state()
        if state != self._snapshot:
            self._snapshot = state
            if self._results[self._cur] is not None:
                self._results[self._cur] = None
                self.problem_list.set_status(self._cur, "none", "Đã sửa sau lần giải trước")
        self.problem_list.refresh()

    def _try_sync(self) -> bool:
        """_sync_current(), nhưng ô nhập sai thì báo lỗi cho người dùng thay vì ném ra."""
        try:
            self._sync_current()
        except ValueError as e:
            QMessageBox.critical(self, "Dữ liệu không hợp lệ", str(e))
            return False
        return True

    def _select_problem(self, i: int):
        if i == self._cur or not (0 <= i < len(self._problems)):
            return
        if not self._try_sync():
            self.problem_list.select(self._cur)
            return
        self._cur = i
        self._load_into_panel(i)
        self._show_result(i)

    def _show_result(self, i: int):
        r = self._results[i]
        p = self._problems[i]
        if r is None:
            self.result_panel.clear_results("%s chưa giải — bấm Giải (Ctrl+Enter)." % p.title)
        elif r.ok:
            self.result_panel.show_bundle(r.bundle, p)
        else:
            self.result_panel.clear_results("%s không giải được: %s" % (p.title, r.error))

    def _single_problem(self, activities, title="Bài 1", message=""):
        self._set_problems([Problem(title=title, activities=list(activities))], message)

    # ------------------------------------------------------------------ nạp đề
    def _load_example(self):
        files = sorted(list(_EXAMPLES.glob("*.json")) + list(_EXAMPLES.glob("*.png")))
        if not files:
            QMessageBox.information(self, "Đề mẫu", "Không tìm thấy file mẫu trong examples/.")
            return
        name, ok = QInputDialog.getItem(
            self, "Đề mẫu", "Chọn đề (file .png được đọc bằng OCR):",
            [f.name for f in files], 0, False)
        if not ok:
            return
        if name.lower().endswith(".png"):
            self._read_image(str(_EXAMPLES / name))
            return
        self._load_json_data(json.loads((_EXAMPLES / name).read_text(encoding="utf-8")), name)

    def _open_json(self):
        path, _ = QFileDialog.getOpenFileName(self, "Mở .json", "", "JSON (*.json)")
        if not path:
            return
        try:
            self._load_json_data(json.loads(Path(path).read_text(encoding="utf-8")), Path(path).name)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Lỗi đọc JSON", str(e))

    def _load_json_data(self, data, name: str):
        problems = problems_from_json(data)
        n_act = sum(len(p.activities) for p in problems)
        if len(problems) > 1:
            self._set_problems(problems, "Đã nạp %d bài (%d công việc) từ %s." % (len(problems), n_act, name))
        else:
            self._set_problems(problems, "Đã nạp %d công việc từ %s." % (n_act, name))

    def _open_docx(self):
        path, _ = QFileDialog.getOpenFileName(self, "Mở đề .docx", "", "Word (*.docx)")
        if not path:
            return
        name = Path(path).name
        try:
            imp = parse_docx.extract_problems(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Lỗi đọc .docx", str(e))
            return

        if not imp.has_activity_tables:
            if imp.image_count:
                self._offer_docx_images(path, imp.image_count)
            else:
                QMessageBox.warning(
                    self, "Không thấy bảng công việc",
                    "File %s không có bảng công việc nào đọc được (cần cột mã công việc và "
                    "cột thời gian hoặc O/M/P).\n\nThử chép bảng rồi dùng “Dán văn bản…”." % name)
            return

        problems = imp.problems
        clean = len(problems) == 1 and problems[0].activities and not problems[0].warnings
        if not clean:
            dlg = ImportDialog(problems, imp.tables, name, self)
            if not dlg.exec():
                return
            problems = dlg.selected_problems()
            if not problems:
                return
        if len(problems) == 1:
            msg = "Đã nạp %s (%d công việc) từ %s." % (problems[0].title, len(problems[0].activities), name)
        else:
            msg = ("Đã nạp %d bài từ %s — bấm Giải tất cả (Ctrl+Shift+Enter) để giải lần lượt."
                   % (len(problems), name))
        self._set_problems(problems, msg)

    def _reading_image(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self.statusBar().showMessage("Đang đọc ảnh trước đó — đợi xong rồi mở ảnh khác.")
            return True
        return False

    def _offer_docx_images(self, path: str, n: int):
        from ..ingest import parse_image
        from ..llm import client as llm

        if self._reading_image():
            return
        ok, why = parse_image.ready()
        if not ok:
            QMessageBox.warning(
                self, "Đề nằm trong ảnh",
                "File không có bảng công việc dạng chữ nhưng có %d ảnh (có lẽ đề được chụp/dán "
                "vào Word). Chưa đọc ảnh được:\n\n%s" % (n, why))
            return
        how = "Claude" if llm.get_image_reader() == llm.READER_CLAUDE else "OCR offline"
        ans = QMessageBox.question(
            self, "Đề nằm trong ảnh",
            "File không có bảng công việc dạng chữ nhưng có %d ảnh.\n"
            "Đọc đề từ các ảnh này bằng %s?" % (n, how))
        if ans != QMessageBox.Yes:
            return
        images = parse_docx.extract_images(path)
        name = Path(path).name
        self.statusBar().showMessage("Đang đọc %d ảnh trong %s bằng %s…" % (len(images), name, how))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self._worker = Worker(parse_image.extract_problems_from_images, images, name)
        self._worker.done.connect(lambda ps: self._problems_from_image(ps, name))
        self._worker.failed.connect(self._image_failed)
        self._worker.start()

    def _open_paste(self):
        dlg = PasteDialog(self)
        if dlg.exec() and dlg.activities():
            self._single_problem(dlg.activities(), message="Đã nạp %d công việc từ văn bản dán."
                                 % len(dlg.activities()))

    def _open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Mở ảnh chụp đề", "", "Ảnh (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if path:
            self._read_image(path)

    def _read_image(self, path: str):
        from ..ingest import parse_image
        from ..llm import client as llm

        if self._reading_image():
            return
        ok, why = parse_image.ready()
        if not ok:
            QMessageBox.warning(self, "Chưa đọc ảnh được", why + "\n\nMở Cài đặt để đổi cách đọc ảnh.")
            return
        how = "Claude" if llm.get_image_reader() == llm.READER_CLAUDE else "OCR offline"
        self.statusBar().showMessage("Đang đọc đề từ ảnh bằng %s (ảnh có thể chứa nhiều bài)…" % how)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        name = Path(path).name
        self._worker = Worker(parse_image.extract_problems, path)
        self._worker.done.connect(lambda ps: self._problems_from_image(ps, name))
        self._worker.failed.connect(self._image_failed)
        self._worker.start()

    def _image_failed(self, msg: str):
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Không đọc được ảnh.")
        QMessageBox.critical(self, "Không đọc được ảnh", msg)

    def _problems_from_image(self, problems: list[Problem], name: str):
        """Kết quả đọc ảnh (OCR hoặc Claude): LUÔN cho soát lại trong hộp thoại xem trước."""
        QApplication.restoreOverrideCursor()
        problems = [p for p in problems if p.activities or p.statement]
        if not problems:
            QMessageBox.warning(self, "Không đọc được đề", "Không tìm thấy bài nào trong %s." % name)
            return
        dlg = ImportDialog(problems, None, name, self)
        if not dlg.exec():
            self.statusBar().showMessage("Đã hủy nạp đề từ ảnh.")
            return
        problems = dlg.selected_problems()
        if not problems:
            return
        self._set_problems(problems, "Đã nạp %d bài từ %s — kiểm tra lại số liệu đọc từ ảnh "
                                     "trước khi giải." % (len(problems), name))

    # ------------------------------------------------------------------ giải
    def _busy(self) -> bool:
        return self._solve_worker is not None and self._solve_worker.isRunning()

    def _solve(self):
        if self._busy() or not self._try_sync():
            return
        p = self._problems[self._cur]
        if not p.activities:
            QMessageBox.information(self, "Chưa có dữ liệu", "Bảng công việc đang trống.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Đang giải %s…" % p.title)
        # Chạy trong QThread để GUI không đứng khi vẽ Gantt / sơ đồ.
        # KHÔNG đối chiếu Microsoft Project: app chỉ dùng CPM thuần Python.
        i = self._cur
        self._solve_worker = Worker(solve_problem, p, {})
        self._solve_worker.done.connect(lambda b: self._solve_done(i, b))
        self._solve_worker.failed.connect(lambda m: self._solve_failed(i, m))
        self._solve_worker.start()

    def _solve_done(self, i: int, bundle):
        QApplication.restoreOverrideCursor()
        self._results[i] = ProblemResult(self._problems[i], bundle=bundle)
        self.problem_list.set_status(i, "ok", "%s ngày — đường găng %s"
                                     % (bundle.project_duration, bundle.critical_paths_text()))
        self._snapshot = self._panel_state() if i == self._cur else self._snapshot
        if i == self._cur:
            self._show_result(i)
        msg = "Xong %s. Đường găng %s — %g ngày làm việc." % (
            self._problems[i].title, bundle.critical_paths_text(), bundle.project_duration)
        if bundle.warnings:
            msg += "  (có %d cảnh báo)" % len(bundle.warnings)
        self.statusBar().showMessage(msg)

    def _solve_failed(self, i: int, m: str):
        QApplication.restoreOverrideCursor()
        self._results[i] = ProblemResult(self._problems[i], error=m)
        self.problem_list.set_status(i, "error", m)
        QMessageBox.critical(self, "Không giải được", "%s: %s" % (self._problems[i].title, m))
        self.statusBar().showMessage("Lỗi khi giải %s." % self._problems[i].title)

    def _solve_all(self):
        if self._busy() or not self._try_sync():
            return
        if len(self._problems) == 1:
            self._solve()
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self._solve_worker = ProgressWorker(solve_all, list(self._problems), self.input_panel.options())
        self._solve_worker.progress.connect(self._solve_all_progress)
        self._solve_worker.done.connect(self._solve_all_done)
        self._solve_worker.failed.connect(lambda m: self._solve_failed(self._cur, m))
        self._solve_worker.start()

    def _solve_all_progress(self, i: int, n: int, title: str):
        if i < n:
            self.statusBar().showMessage("Đang giải %s (%d/%d)…" % (title, i + 1, n))

    def _solve_all_done(self, results: list[ProblemResult]):
        QApplication.restoreOverrideCursor()
        self._results = list(results)
        for i, r in enumerate(results):
            if r.ok:
                self.problem_list.set_status(
                    i, "ok", "%s ngày — đường găng %s"
                    % (r.bundle.project_duration, r.bundle.critical_paths_text()))
            else:
                self.problem_list.set_status(i, "error", r.error)
        self._snapshot = self._panel_state()
        self._show_result(self._cur)
        ok = sum(1 for r in results if r.ok)
        self.statusBar().showMessage(
            "Đã giải %d/%d bài. Chọn từng bài trong danh sách để xem lời giải; "
            "Xuất .md để lưu tất cả." % (ok, len(results)))
        errors = [r for r in results if not r.ok]
        if errors:
            QMessageBox.warning(self, "Có bài không giải được", "\n".join(
                "• %s: %s" % (r.problem.title, r.error) for r in errors))

    # ------------------------------------------------------------------ xuất
    def _export_md(self):
        if not self._try_sync():
            return
        solved = [r for r in self._results if r is not None]
        if len(self._problems) > 1 and solved:
            self._export_combined(solved)
            return
        md = self.result_panel.current_markdown()
        if not md:
            QMessageBox.information(self, "Chưa có kết quả", "Hãy bấm Giải trước.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Xuất lời giải", "loi-giai.md", "Markdown (*.md)")
        if path:
            Path(path).write_text(md, encoding="utf-8")
            self.statusBar().showMessage("Đã xuất " + path)

    def _export_combined(self, results: list[ProblemResult]):
        from ..core.export import export_combined

        missing = [p.title for p, r in zip(self._problems, self._results) if r is None]
        if missing:
            ans = QMessageBox.question(
                self, "Còn bài chưa giải",
                "Chưa giải: %s.\n\nXuất các bài đã giải thôi? (Chọn No rồi bấm Giải tất cả "
                "để giải hết trước.)" % ", ".join(missing))
            if ans != QMessageBox.Yes:
                return
        path, _ = QFileDialog.getSaveFileName(
            self, "Xuất lời giải các bài", "loi-giai.md", "Markdown (*.md)")
        if not path:
            return
        try:
            files = export_combined(results, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Không xuất được", str(e))
            return
        self.statusBar().showMessage(
            "Đã xuất %s (%d bài) và %d ảnh vào thư mục %s"
            % (Path(path).name, len(results), len(files) - 1, Path(path).stem + "_hinh"))

    def _export_png(self):
        png = self.result_panel.gantt_png()
        if not png:
            QMessageBox.information(self, "Chưa có Gantt", "Hãy bấm Giải trước.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Lưu Gantt", "gantt.png", "PNG (*.png)")
        if path:
            Path(path).write_bytes(png)
            self.statusBar().showMessage("Đã lưu " + path)

    def _export_diagram(self, kind: str):
        png = self.result_panel.aon_png() if kind == "aon" else self.result_panel.aoa_png()
        label = "AON" if kind == "aon" else "AOA"
        if not png:
            QMessageBox.information(self, "Chưa có sơ đồ " + label, "Hãy bấm Giải trước.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Lưu sơ đồ " + label, "%s.png" % kind, "PNG (*.png)")
        if path:
            Path(path).write_bytes(png)
            self.statusBar().showMessage("Đã lưu " + path)

    def _open_settings(self):
        SettingsDialog(self).exec()
        self.result_panel._refresh_deepen_enabled()
