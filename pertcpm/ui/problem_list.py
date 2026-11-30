# -*- coding: utf-8 -*-
"""Danh sách các bài của đề đang mở (chỉ hiện khi đề có từ 2 bài trở lên)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGroupBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from ..core.problem import Problem

_MARK = {"ok": "✔ ", "error": "✖ ", "none": "○ "}


class ProblemList(QGroupBox):
    """Mỗi dòng: '✔ Câu 1 · PERT + CPM · 8 CV'. Chọn dòng → phát current_changed(i)."""

    current_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__("Các bài trong đề", parent)
        self._problems: list[Problem] = []
        self._status: list[str] = []
        self.list = QListWidget()
        self.list.setMaximumHeight(140)
        self.list.currentRowChanged.connect(self._on_row)
        self.hint = QLabel("○ chưa giải · ✔ đã giải · ✖ lỗi — Ctrl+Shift+Enter để giải tất cả.")
        self.hint.setStyleSheet("color:#666;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.addWidget(self.list)
        lay.addWidget(self.hint)
        self.setVisible(False)

    def set_problems(self, problems: list[Problem], current: int = 0):
        self._problems = problems
        self._status = ["none"] * len(problems)
        self.list.blockSignals(True)
        self.list.clear()
        for _ in problems:
            self.list.addItem(QListWidgetItem())
        self.list.blockSignals(False)
        self.refresh()
        self.setVisible(len(problems) >= 2)
        if problems:
            self.list.blockSignals(True)
            self.list.setCurrentRow(current)
            self.list.blockSignals(False)

    def set_status(self, i: int, status: str, tip: str = ""):
        if 0 <= i < len(self._status):
            self._status[i] = status
            self.list.item(i).setToolTip(tip)
            self.refresh()

    def refresh(self):
        for i, p in enumerate(self._problems):
            self.list.item(i).setText(_MARK.get(self._status[i], "") + p.summary())

    def current_index(self) -> int:
        return self.list.currentRow()

    def select(self, i: int):
        """Chọn dòng ``i`` mà KHÔNG phát current_changed."""
        self.list.blockSignals(True)
        self.list.setCurrentRow(i)
        self.list.blockSignals(False)

    def _on_row(self, row: int):
        if row >= 0:
            self.current_changed.emit(row)
