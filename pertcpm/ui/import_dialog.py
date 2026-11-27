# -*- coding: utf-8 -*-
"""Hộp thoại xem trước khi nạp một file có NHIỀU bài.

Trái: danh sách bài (tích chọn bài muốn nạp). Phải: lời đề, các ý yêu cầu, cảnh
báo, bảng công việc của bài đang chọn — và (với .docx) ô chọn để đổi bảng công
việc gắn cho bài nếu app gắn nhầm.
"""

from __future__ import annotations

import copy
import html
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser,
    QVBoxLayout, QWidget,
)

from ..core.problem import Problem

_NO_TABLE = -1


class ImportDialog(QDialog):
    def __init__(self, problems: list[Problem], tables=None, source_name: str = "", parent=None):
        """``tables``: list[ingest.parse_docx.ParsedTable] — mọi bảng công việc trong file
        (chỉ có khi nạp .docx) để người dùng đổi bảng cho từng bài."""
        super().__init__(parent)
        self.setWindowTitle("Xem trước các bài trong đề" + (" — " + source_name if source_name else ""))
        self.resize(1000, 640)
        # làm việc trên bản sao để Hủy không đụng vào dữ liệu gốc
        self._problems = [copy.deepcopy(p) for p in problems]
        self._tables = list(tables or [])

        intro = QLabel(
            "App tìm thấy <b>%d bài</b>. Bỏ chọn bài không muốn giải, kiểm tra bảng công "
            "việc từng bài rồi bấm <b>Nạp</b>. Sau khi nạp vẫn sửa được trong lưới."
            % len(problems))
        intro.setWordWrap(True)

        self.list = QListWidget()
        for p in self._problems:
            it = QListWidgetItem()
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if p.activities else Qt.Unchecked)
            self.list.addItem(it)
        self._refresh_items()
        self.list.currentRowChanged.connect(self._show)
        self.list.itemChanged.connect(lambda *_: self._update_ok())

        self.detail = QTextBrowser()
        self.table_pick = QComboBox()
        self.table_pick.currentIndexChanged.connect(self._table_changed)
        pick_row = QHBoxLayout()
        pick_row.addWidget(QLabel("Bảng công việc của bài này:"))
        pick_row.addWidget(self.table_pick, 1)
        self.pick_wrap = QWidget()
        self.pick_wrap.setLayout(pick_row)
        pick_row.setContentsMargins(0, 0, 0, 0)
        self.pick_wrap.setVisible(bool(self._tables))

        self.preview = QTableWidget(0, 0)
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        self.preview.setAlternatingRowColors(True)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.addWidget(self.detail, 2)
        rv.addWidget(self.pick_wrap)
        rv.addWidget(self.preview, 3)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.list)
        split.addWidget(right)
        split.setSizes([260, 740])

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addWidget(split, 1)
        lay.addWidget(self.buttons)

        self.list.setCurrentRow(0)
        self._update_ok()

    # ------------------------------------------------------------------ API
    def selected_problems(self) -> list[Problem]:
        return [p for i, p in enumerate(self._problems)
                if self.list.item(i).checkState() == Qt.Checked]

    # ------------------------------------------------------------------ nội bộ
    def _refresh_items(self):
        for i, p in enumerate(self._problems):
            it = self.list.item(i)
            mark = "  ⚠" if (p.warnings or not p.activities) else ""
            it.setText(p.summary() + mark)

    def _update_ok(self):
        n = sum(1 for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked)
        ok = self.buttons.button(QDialogButtonBox.Ok)
        ok.setText("Nạp %d bài" % n)
        ok.setEnabled(n > 0)

    def _show(self, row: int):
        if not (0 <= row < len(self._problems)):
            return
        p = self._problems[row]
        parts = ["<h3>%s</h3>" % html.escape(p.title)]
        if p.source:
            parts.append("<p style='color:#666'>Nguồn: %s</p>" % html.escape(p.source))
        if p.statement:
            parts.append("<p>%s</p>" % html.escape(p.statement))
        if p.requirements:
            parts.append("<ul>%s</ul>" % "".join(
                "<li>%s</li>" % html.escape(r) for r in p.requirements))
        opts = []
        if "decimals" in p.options:
            opts.append("làm tròn TE %d chữ số" % p.options["decimals"])
        if p.options.get("start_date"):
            opts.append("khởi động %s" % p.options["start_date"].isoformat())
        if p.options.get("calendar"):
            opts.append("làm cả tuần" if p.options["calendar"] == "7day" else "nghỉ T7/CN")
        if opts:
            parts.append("<p><i>Đọc từ đề: %s.</i></p>" % ", ".join(opts))
        if p.warnings:
            parts.append("<p style='color:#b00'>⚠ %s</p>"
                         % "<br>⚠ ".join(html.escape(w) for w in p.warnings))
        self.detail.setHtml("".join(parts))

        if self._tables:
            self.table_pick.blockSignals(True)
            self.table_pick.clear()
            self.table_pick.addItem("(không dùng bảng nào)", _NO_TABLE)
            current = _NO_TABLE
            for k, t in enumerate(self._tables):
                self.table_pick.addItem(t.label, k)
                if p.activities and re.match(r"bảng %d(\D|$)" % t.index, p.source):
                    current = k
            idx = self.table_pick.findData(current)
            self.table_pick.setCurrentIndex(idx if idx >= 0 else 0)
            self.table_pick.blockSignals(False)
        self._fill_preview(p)

    def _table_changed(self, _):
        row = self.list.currentRow()
        if not (0 <= row < len(self._problems)):
            return
        p = self._problems[row]
        k = self.table_pick.currentData()
        if k == _NO_TABLE or k is None:
            p.activities = []
            p.source = ""
        else:
            t = self._tables[k]
            p.activities = [copy.deepcopy(a) for a in t.activities]
            p.source = "bảng %d" % t.index
            p.warnings = [w for w in p.warnings if not w.startswith("Không tìm thấy bảng")] \
                + [w for w in t.warnings if w not in p.warnings]
        self.list.item(row).setCheckState(Qt.Checked if p.activities else Qt.Unchecked)
        self._refresh_items()
        self._fill_preview(p)

    def _fill_preview(self, p: Problem):
        has_omp = p.has_pert
        headers = ["Mã", "Mô tả", "Trước"] + (["O", "M", "P"] if has_omp else ["T"])
        self.preview.clear()
        self.preview.setColumnCount(len(headers))
        self.preview.setHorizontalHeaderLabels(headers)
        self.preview.setRowCount(len(p.activities))
        for r, a in enumerate(p.activities):
            vals = [a.code, a.desc, ", ".join(a.preds) or "—"]
            vals += [_s(a.o), _s(a.m), _s(a.p)] if has_omp else [_s(a.fixed_duration)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c != 1:
                    it.setTextAlignment(Qt.AlignCenter)
                self.preview.setItem(r, c, it)
        self.preview.resizeColumnsToContents()


def _s(v):
    if v is None:
        return ""
    return str(int(v)) if float(v).is_integer() else str(v)
