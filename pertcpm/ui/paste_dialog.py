# -*- coding: utf-8 -*-
"""Hộp thoại dán văn bản đề → xem trước bảng tách được → nạp vào lưới."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from ..core.model import Activity
from ..ingest import parse_text

_SAMPLE = (
    "A | Khảo sát yêu cầu       | -    | 3 | 5 | 13\n"
    "B | Thiết kế CSDL          | A    | 2 | 4 | 6\n"
    "C | Thiết kế giao diện     | A    | 3 | 4 | 11\n"
    "D | Lập trình backend      | B    | 5 | 8 | 17\n"
    "E | Lập trình frontend     | C    | 4 | 6 | 14\n"
    "F | Kiểm thử tích hợp      | D, E | 2 | 4 | 6"
)


class PasteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dán văn bản đề")
        self.resize(680, 520)
        self._activities: list[Activity] = []

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Dán bảng công việc (phân tách bằng | , ; tab hoặc nhiều khoảng trắng). "
            "Ba số cuối mỗi dòng = O/M/P; nếu chỉ một số = thời gian cố định."))

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(_SAMPLE)
        lay.addWidget(self.editor, 1)

        btn_parse = QPushButton("Phân tích ↓")
        btn_parse.clicked.connect(self._parse)
        lay.addWidget(btn_parse)

        self.preview = QTableWidget(0, 0)
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(self.preview, 1)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Nạp vào lưới")
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

    def _parse(self):
        text = self.editor.toPlainText().strip() or _SAMPLE
        self._activities = parse_text.parse(text)
        headers = ["Mã", "Mô tả", "Trước", "O", "M", "P", "T cố định"]
        self.preview.setColumnCount(len(headers))
        self.preview.setHorizontalHeaderLabels(headers)
        self.preview.setRowCount(len(self._activities))
        for r, a in enumerate(self._activities):
            cells = [a.code, a.desc, ", ".join(a.preds),
                     _s(a.o), _s(a.m), _s(a.p), _s(a.fixed_duration)]
            for c, v in enumerate(cells):
                it = QTableWidgetItem(v)
                if c >= 3:
                    it.setTextAlignment(Qt.AlignCenter)
                self.preview.setItem(r, c, it)
        self.preview.resizeColumnsToContents()
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(self._activities))

    def activities(self) -> list[Activity]:
        return self._activities


def _s(v):
    if v is None:
        return ""
    return str(int(v)) if float(v).is_integer() else str(v)
