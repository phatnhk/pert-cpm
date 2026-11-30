# -*- coding: utf-8 -*-
"""Panel phải: các tab kết quả (Đề / PERT / CPM / Gantt / Sơ đồ AON / Sơ đồ AOA / Lời giải chi tiết)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core import explain
from ..core.solve import SolutionBundle
from ..llm import client as llm
from .gantt_view import GanttView, GanttWindow
from .worker import Worker


def _fmt(x):
    if x is None or x == "":
        return ""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    return str(int(round(f))) if abs(f - round(f)) < 1e-9 else ("%.2f" % f)


class ResultPanel(QTabWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._bundle: SolutionBundle | None = None
        self._problem = None
        self._worker: Worker | None = None
        self._deepen_busy = False
        self._gantt_win: GanttWindow | None = None
        self._aoa_win: GanttWindow | None = None
        self._aon_win: GanttWindow | None = None

        self.tbl_input = _table()
        self.tbl_pert = _table()
        self.tbl_cpm = _table()

        self.cpm_summary = QLabel("")
        self.cpm_summary.setWordWrap(True)
        self.cpm_summary.setTextFormat(Qt.RichText)
        self.cpm_summary.setStyleSheet("padding:6px;")
        cpm_tab = QWidget()
        cv = QVBoxLayout(cpm_tab)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.addWidget(self.cpm_summary)
        cv.addWidget(self.tbl_cpm, 1)

        self.gantt_view = GanttView(show_popout=True)
        self.gantt_view.popout_requested.connect(self._popout_gantt)

        self.aon_view = GanttView(show_popout=True, what="sơ đồ AON")
        self.aon_view.popout_requested.connect(lambda: self.open_diagram("aon"))
        self.aoa_view = GanttView(show_popout=True, what="sơ đồ AOA")
        self.aoa_view.popout_requested.connect(lambda: self.open_diagram("aoa"))

        self.explain_view = QTextBrowser()
        self.explain_view.setOpenExternalLinks(True)
        self.btn_deepen = QPushButton("Giải thích sâu hơn (Claude)")
        self.btn_deepen.clicked.connect(self._deepen)
        self.deepen_status = QLabel("")
        expl = QWidget()
        ev = QVBoxLayout(expl)
        ev.addWidget(self.explain_view, 1)
        row = QHBoxLayout()
        row.addWidget(self.btn_deepen)
        row.addWidget(self.deepen_status, 1)
        ev.addLayout(row)

        self.addTab(_scroll(self.tbl_input), "Đề đã nhận")
        self.addTab(_scroll(self.tbl_pert), "PERT")
        self.addTab(cpm_tab, "CPM")
        self.addTab(self.gantt_view, "Gantt")
        self.addTab(self.aon_view, "Sơ đồ AON")
        self.addTab(self.aoa_view, "Sơ đồ AOA")
        self.addTab(expl, "Lời giải chi tiết")
        self._expl_tab = expl
        self._refresh_deepen_enabled()

    # ------------------------------------------------------------------ API
    def show_bundle(self, b: SolutionBundle, problem=None):
        """Hiện kết quả một bài. ``problem`` (core.problem.Problem) để in phần Đề bài."""
        self._bundle = b
        self._problem = problem
        self._fill_input(b)
        self._fill_pert(b)
        self._fill_cpm(b)
        self.gantt_view.set_png(b.gantt_png)
        if self._gantt_win is not None and self._gantt_win.isVisible():
            self._gantt_win.view.set_pixmap(self.gantt_view.pixmap())
        self.aon_view.set_png(b.aon_png)
        self.aoa_view.set_png(b.aoa_png)
        for win, view in ((self._aon_win, self.aon_view), (self._aoa_win, self.aoa_view)):
            if win is not None and win.isVisible():
                win.view.set_pixmap(view.pixmap())
        self._base_md = explain.build_markdown(b, problem)
        self.explain_view.setMarkdown(self._base_md)
        self.deepen_status.setText("")
        self._refresh_deepen_enabled()
        self.setCurrentWidget(self._expl_tab)

    def clear_results(self, message: str = "Chưa giải bài này — bấm Giải (Ctrl+Enter)."):
        """Xóa kết quả đang hiện (vd khi chuyển sang một bài chưa giải)."""
        self._bundle = None
        self._problem = None
        self._base_md = ""
        for t in (self.tbl_input, self.tbl_pert, self.tbl_cpm):
            t.clear()
            t.setRowCount(0)
            t.setColumnCount(0)
        self.cpm_summary.setText("")
        for v in (self.gantt_view, self.aon_view, self.aoa_view):
            v.clear()
        self.explain_view.setMarkdown("_%s_" % message)
        self.deepen_status.setText("")
        self._refresh_deepen_enabled()

    def bundle(self):
        return self._bundle

    def current_markdown(self) -> str:
        return getattr(self, "_base_md", "")

    def gantt_png(self) -> bytes:
        return self._bundle.gantt_png if self._bundle else b""

    def aon_png(self) -> bytes:
        return self._bundle.aon_png if self._bundle else b""

    def aoa_png(self) -> bytes:
        return self._bundle.aoa_png if self._bundle else b""

    def open_diagram(self, kind: str) -> bool:
        """Chuyển sang tab sơ đồ và mở nó trong cửa sổ riêng. kind = 'aon' | 'aoa'."""
        if kind == "aon":
            view, label, title = self.aon_view, "sơ đồ AON", "Sơ đồ mạng AON (công việc trên nút)"
        else:
            view, label, title = self.aoa_view, "sơ đồ AOA", "Sơ đồ mạng AOA (công việc trên mũi tên)"
        pm = view.pixmap()
        if pm.isNull():
            QMessageBox.information(self, "Chưa có " + label, "Hãy nạp đề rồi bấm Giải trước.")
            return False
        self.setCurrentWidget(view)
        win = self._aon_win if kind == "aon" else self._aoa_win
        if win is None:
            win = GanttWindow(pm, self, title=title, what=label)
            if kind == "aon":
                self._aon_win = win
            else:
                self._aoa_win = win
        else:
            win.view.set_pixmap(pm)
        win.show()
        win.raise_()
        win.activateWindow()
        return True

    def _popout_gantt(self):
        pm = self.gantt_view.pixmap()
        if pm.isNull():
            QMessageBox.information(self, "Chưa có Gantt", "Hãy bấm Giải trước.")
            return
        if self._gantt_win is None:
            self._gantt_win = GanttWindow(pm, self)
        else:
            self._gantt_win.view.set_pixmap(pm)
        self._gantt_win.show()
        self._gantt_win.raise_()
        self._gantt_win.activateWindow()

    # ------------------------------------------------------------------ fill
    def _fill_input(self, b):
        has_omp = b.has_pert
        cols = ["Mã", "Mô tả", "Trước"] + (["O", "M", "P"] if has_omp else ["Thời gian"])
        _set(self.tbl_input, cols, [
            [a.code, a.desc, ", ".join(a.preds) or "—"] +
            ([_fmt(a.o), _fmt(a.m), _fmt(a.p)] if has_omp else [_fmt(b.durations.get(a.code))])
            for a in b.activities
        ])

    def _fill_pert(self, b):
        if not b.has_pert:
            _set(self.tbl_pert, ["Thông báo"], [["Đề không có O/M/P — bỏ qua bước PERT."]])
            return
        _set(self.tbl_pert, ["Mã", "Trước", "O", "M", "P", "(O+4M+P)/6", "TE", "Var", "σ"], [
            [r["code"], ", ".join(r["preds"]) or "—", _fmt(r["o"]), _fmt(r["m"]), _fmt(r["p"]),
             _fmt(r["te_raw"]), _fmt(r["te"]), _fmt(r["variance"]), _fmt(r["stdev"])]
            for r in b.pert_rows
        ])

    def _fill_cpm(self, b):
        rows = [
            [r["name"], _fmt(r["duration_days"]), _fmt(r["es"]), _fmt(r["ef"]),
             _fmt(r["ls"]), _fmt(r["lf"]), _fmt(r["total_slack_days"]),
             "có" if r["critical"] else "",
             r.get("start_date", ""), r.get("finish_date", "")]
            for r in b.cpm["rows"]
        ]
        _set(self.tbl_cpm,
             ["Mã", "T", "ES", "EF", "LS", "LF", "Dự phòng", "Găng?", "Bắt đầu", "Kết thúc"],
             rows)

        parts = [
            "<b>Đường găng:</b> %s" % b.critical_paths_text(),
            "<b>Tổng thời gian:</b> %s ngày làm việc" % _fmt(b.project_duration),
        ]
        if b.cpm.get("finish_date"):
            parts.append("<b>Hoàn thành:</b> %s (%s)"
                         % (b.cpm["finish_date"].isoformat(), b.cpm["finish_weekday"]))
        if b.com_report is not None:
            parts.append("Đối chiếu Microsoft Project: "
                         + ("<span style='color:#b00'>có lệch — xem lời giải</span>"
                            if any("lệch" in w for w in b.warnings) else "khớp"))
        html = " &nbsp;|&nbsp; ".join(parts)
        if b.warnings:
            html += "<br><span style='color:#b00'>⚠ " + "<br>⚠ ".join(b.warnings) + "</span>"
        self.cpm_summary.setText(html)

    # ------------------------------------------------------------------ deepen
    def _refresh_deepen_enabled(self):
        ok, why = llm.ready()
        self.btn_deepen.setEnabled(ok and self._bundle is not None and not self._deepen_busy)
        self.btn_deepen.setToolTip("" if ok else why)

    def _deepen(self):
        if not self._bundle or self._deepen_busy:
            return
        self._deepen_busy = True
        self.btn_deepen.setEnabled(False)
        backend, _ = llm.resolve_backend()
        self.deepen_status.setText(
            "Đang hỏi Claude qua Claude Code CLI (có thể mất 30–60 giây)…"
            if backend == llm.BACKEND_CLI else "Đang hỏi Claude…")
        self._worker = Worker(llm.deepen_explanation, self.current_markdown())
        self._worker.done.connect(self._deepen_done)
        self._worker.failed.connect(self._deepen_failed)
        self._worker.start()

    def _deepen_done(self, text: str):
        self._deepen_busy = False
        self.explain_view.setMarkdown(
            self._base_md + "\n\n---\n\n# Diễn giải sâu hơn (Claude)\n\n" + text)
        self.deepen_status.setText("Đã bổ sung diễn giải.")
        self._refresh_deepen_enabled()

    def _deepen_failed(self, msg: str):
        self._deepen_busy = False
        self.deepen_status.setText("")
        QMessageBox.warning(self, "Không gọi được Claude", msg)
        self._refresh_deepen_enabled()


# --------------------------------------------------------------------------- #
def _table() -> QTableWidget:
    t = QTableWidget(0, 0)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setAlternatingRowColors(True)
    return t


def _scroll(w):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(w)
    return s


def _set(table: QTableWidget, headers: list[str], rows: list[list[str]]):
    table.clear()
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            it = QTableWidgetItem(str(val))
            if c > 0:
                it.setTextAlignment(Qt.AlignCenter)
            table.setItem(r, c, it)
    table.resizeColumnsToContents()
