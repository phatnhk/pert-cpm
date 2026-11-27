# -*- coding: utf-8 -*-
"""QThread chạy một hàm nền, phát tín hiệu done(result) / failed(str)."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn, self._args, self._kwargs = fn, args, kwargs

    def run(self):
        try:
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class ProgressWorker(Worker):
    """Như Worker, nhưng truyền thêm ``progress=callback(i, n, nhãn)`` vào hàm nền.

    Tín hiệu ``progress(i, n, nhãn)`` được Qt chuyển về luồng giao diện.
    """

    progress = Signal(int, int, str)

    def run(self):
        try:
            self.done.emit(self._fn(*self._args, progress=self.progress.emit, **self._kwargs))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))
