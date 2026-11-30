# -*- coding: utf-8 -*-
"""Panel trái: lưới nhập bảng công việc + các tùy chọn giải."""

from __future__ import annotations

import datetime

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QFormLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core.model import Activity

COLS = ["Mã", "Mô tả", "Trước", "O", "M", "P", "T cố định"]


class InputPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)

        lay.addWidget(QLabel("<b>Bảng công việc</b> — điền O/M/P (đề PERT) hoặc chỉ "
                             "cột <i>T cố định</i> (đề cho sẵn thời gian)."))

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (0, 2, 3, 4, 5, 6):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)

        btns = QHBoxLayout()
        for text, slot in (("+ Dòng", self.add_row), ("− Dòng", self.remove_rows),
                           ("Xóa hết", self.clear_rows)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)

        opts = QGroupBox("Tùy chọn giải")
        form = QFormLayout(opts)

        self.decimals = QSpinBox()
        self.decimals.setRange(0, 3)
        form.addRow("Làm tròn TE (số chữ số thập phân):", self.decimals)

        self.use_dates = QCheckBox("Quy ra ngày lịch")
        self.use_dates.setChecked(True)
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDisplayFormat("yyyy-MM-dd")
        self.start_date.setDate(QDate.currentDate())
        self.use_dates.toggled.connect(self.start_date.setEnabled)
        drow = QHBoxLayout()
        drow.addWidget(self.use_dates)
        drow.addWidget(self.start_date, 1)
        form.addRow("Ngày khởi động dự án:", _wrap(drow))

        self.calendar = QComboBox()
        self.calendar.addItem("Nghỉ Thứ 7 / Chủ nhật (5 ngày/tuần)", "5day")
        self.calendar.addItem("Làm cả tuần (7 ngày/tuần)", "7day")
        form.addRow("Lịch làm việc:", self.calendar)

        lay.addWidget(opts)

    # ------------------------------------------------------------------ rows
    def add_row(self, *_):
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c in range(len(COLS)):
            self.table.setItem(r, c, QTableWidgetItem(""))

    def remove_rows(self, *_):
        for idx in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(idx)

    def clear_rows(self, *_):
        self.table.setRowCount(0)

    # ------------------------------------------------------------------ data
    def set_activities(self, activities: list[Activity]):
        self.table.setRowCount(0)
        for a in activities:
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = [
                a.code, a.desc, ", ".join(a.preds),
                _s(a.o), _s(a.m), _s(a.p), _s(a.fixed_duration),
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if c >= 3:
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, item)

    def activities(self) -> list[Activity]:
        out: list[Activity] = []
        for r in range(self.table.rowCount()):
            def cell(c):
                it = self.table.item(r, c)
                return it.text().strip() if it else ""

            code = cell(0)
            if not code:
                continue
            for c in range(3, len(COLS)):
                v = cell(c)
                try:
                    if v:
                        float(v.replace(",", "."))
                except ValueError:
                    raise ValueError("Dòng %d (công việc %s), cột “%s”: “%s” không phải là số."
                                     % (r + 1, code, COLS[c], v)) from None
            out.append(Activity(
                code=code, desc=cell(1), preds=cell(2),
                o=cell(3) or None, m=cell(4) or None, p=cell(5) or None,
                fixed_duration=cell(6) or None,
            ))
        return out

    def options(self) -> dict:
        start = None
        if self.use_dates.isChecked():
            qd = self.start_date.date()
            start = datetime.date(qd.year(), qd.month(), qd.day())
        return {
            "decimals": self.decimals.value(),
            "start_date": start,
            "calendar": self.calendar.currentData(),
        }

    def set_options(self, opts: dict) -> None:
        """Đặt tùy chọn theo bài; khóa nào vắng thì giữ giá trị đang có trên giao diện.

        ``start_date`` = None (có khóa) nghĩa là bài này không quy ra ngày lịch.
        """
        if opts.get("decimals") is not None:
            self.decimals.setValue(int(opts["decimals"]))
        if "start_date" in opts:
            sd = opts["start_date"]
            self.use_dates.setChecked(sd is not None)
            if sd is not None:
                self.start_date.setDate(QDate(sd.year, sd.month, sd.day))
        if opts.get("calendar"):
            i = self.calendar.findData(opts["calendar"])
            if i >= 0:
                self.calendar.setCurrentIndex(i)


def _s(v):
    if v is None:
        return ""
    return str(int(v)) if float(v).is_integer() else str(v)


def _wrap(layout):
    w = QWidget()
    w.setLayout(layout)
    layout.setContentsMargins(0, 0, 0, 0)
    return w
