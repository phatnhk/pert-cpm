# -*- coding: utf-8 -*-
"""Khung xem ảnh (Gantt, sơ đồ AOA): vừa cửa sổ / thu phóng / mở ra cửa sổ riêng.

Ảnh Gantt do matplotlib dựng ở ~1800px ngang (figsize 12in × dpi 150). Nếu gắn
thẳng vào QLabel thì nó hiện đúng kích thước gốc và tràn khỏi panel — người dùng
chỉ thấy một góc. Widget này giữ ảnh gốc (độ nét cao, dùng khi lưu .png) nhưng
LUÔN vẽ ra ở kích thước đã co giãn theo khung nhìn.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

_MIN_ZOOM = 0.10
_MAX_ZOOM = 8.0
_STEP = 1.25

_EMPTY_TEXT = "Chưa có kết quả."


class GanttView(QWidget):
    """QLabel + QScrollArea có thu phóng. Mặc định: vừa cửa sổ."""

    popout_requested = Signal()

    def __init__(self, parent=None, show_popout: bool = True,
                 what: str = "Gantt"):
        super().__init__(parent)
        self._what = what
        self._pm = QPixmap()
        self._zoom = 1.0
        self._fit = True
        self._show_popout = show_popout

        self.image = QLabel(_EMPTY_TEXT)
        self.image.setAlignment(Qt.AlignCenter)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)      # tự quản kích thước label
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.image)
        self.scroll.viewport().installEventFilter(self)

        self.chk_fit = QCheckBox("Vừa cửa sổ")
        self.chk_fit.setChecked(True)
        self.chk_fit.setToolTip("Tự co ảnh cho vừa khung nhìn")
        self.chk_fit.toggled.connect(self._on_fit_toggled)

        self.btn_out = QPushButton("−")
        self.btn_out.setFixedWidth(34)
        self.btn_out.setToolTip("Thu nhỏ  (Ctrl + lăn chuột)")
        self.btn_out.clicked.connect(lambda: self.zoom_by(1 / _STEP))

        self.btn_100 = QPushButton("100%")
        self.btn_100.setToolTip("Xem đúng kích thước gốc")
        self.btn_100.clicked.connect(lambda: self.set_zoom(1.0))

        self.btn_in = QPushButton("+")
        self.btn_in.setFixedWidth(34)
        self.btn_in.setToolTip("Phóng to  (Ctrl + lăn chuột)")
        self.btn_in.clicked.connect(lambda: self.zoom_by(_STEP))

        self.lbl_zoom = QLabel("—")
        self.lbl_zoom.setMinimumWidth(52)
        self.lbl_zoom.setAlignment(Qt.AlignCenter)

        bar = QHBoxLayout()
        bar.setContentsMargins(4, 4, 4, 0)
        bar.addWidget(self.chk_fit)
        bar.addSpacing(10)
        bar.addWidget(self.btn_out)
        bar.addWidget(self.btn_100)
        bar.addWidget(self.btn_in)
        bar.addWidget(self.lbl_zoom)
        bar.addStretch(1)
        if show_popout:
            self.btn_popout = QPushButton("Mở cửa sổ riêng")
            self.btn_popout.setToolTip(
                "Xem %s trong cửa sổ riêng, phóng to/thu nhỏ được (hoặc nháy đúp lên ảnh)"
                % self._what)
            self.btn_popout.clicked.connect(self.popout_requested.emit)
            bar.addWidget(self.btn_popout)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addLayout(bar)
        lay.addWidget(self.scroll, 1)

    # ------------------------------------------------------------------ API
    def set_png(self, data: bytes) -> None:
        pm = QPixmap()
        if data:
            pm.loadFromData(data, "PNG")
        self.set_pixmap(pm)

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._pm = pm if (pm is not None and not pm.isNull()) else QPixmap()
        if self._pm.isNull():
            self.image.setPixmap(QPixmap())
            self.image.setText("Không dựng được ảnh %s." % self._what)
            self.image.adjustSize()
        # mỗi lần có ảnh mới thì quay lại chế độ vừa cửa sổ
        self._fit = True
        self.chk_fit.blockSignals(True)
        self.chk_fit.setChecked(True)
        self.chk_fit.blockSignals(False)
        self._apply()

    def clear(self) -> None:
        """Về trạng thái chưa có kết quả."""
        self._pm = QPixmap()
        self.image.setPixmap(QPixmap())
        self.image.setText(_EMPTY_TEXT)
        self.image.adjustSize()
        self.lbl_zoom.setText("—")

    def pixmap(self) -> QPixmap:
        return self._pm

    def set_zoom(self, z: float) -> None:
        self._zoom = max(_MIN_ZOOM, min(_MAX_ZOOM, float(z)))
        if self.chk_fit.isChecked():
            self.chk_fit.blockSignals(True)
            self.chk_fit.setChecked(False)
            self.chk_fit.blockSignals(False)
        self._fit = False
        self._apply()

    def zoom_by(self, factor: float) -> None:
        self.set_zoom(self._zoom * factor)

    def refit(self) -> None:
        """Tính lại cỡ vừa khung — gọi sau khi widget đã có kích thước thật."""
        if self._fit:
            self._apply()

    # ------------------------------------------------------------------ nội bộ
    def _on_fit_toggled(self, on: bool) -> None:
        self._fit = bool(on)
        self._apply()

    def _apply(self) -> None:
        pol = Qt.ScrollBarAlwaysOff if self._fit else Qt.ScrollBarAsNeeded
        self.scroll.setHorizontalScrollBarPolicy(pol)
        self.scroll.setVerticalScrollBarPolicy(pol)

        if self._pm.isNull():
            self.lbl_zoom.setText("—")
            self.image.adjustSize()
            return

        if self._fit:
            avail = self.scroll.viewport().size()
            target = self._pm.size().scaled(
                max(48, avail.width() - 4), max(48, avail.height() - 4),
                Qt.KeepAspectRatio)
            self._zoom = (target.width() / self._pm.width()) if self._pm.width() else 1.0
        else:
            target = QSize(max(1, int(self._pm.width() * self._zoom)),
                           max(1, int(self._pm.height() * self._zoom)))

        scaled = self._pm.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image.setPixmap(scaled)
        self.image.resize(scaled.size())
        self.lbl_zoom.setText("%d%%" % round(self._zoom * 100))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fit:
            self._apply()

    def eventFilter(self, obj, ev):
        if obj is self.scroll.viewport():
            if ev.type() == QEvent.Wheel and (ev.modifiers() & Qt.ControlModifier):
                self.zoom_by(_STEP if ev.angleDelta().y() > 0 else 1 / _STEP)
                return True
            if ev.type() == QEvent.MouseButtonDblClick and self._show_popout:
                self.popout_requested.emit()
                return True
        return super().eventFilter(obj, ev)


class GanttWindow(QDialog):
    """Cửa sổ riêng (không chặn app) để xem Gantt to, phóng to/thu nhỏ được."""

    def __init__(self, pm: QPixmap, parent=None, title="Biểu đồ Gantt", what="Gantt"):
        super().__init__(parent)
        self.setWindowTitle(title)
        # Qt.Window -> có nút thu nhỏ / phóng to / đóng như cửa sổ thường
        self.setWindowFlags(Qt.Window | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.setSizeGripEnabled(True)

        self.view = GanttView(self, show_popout=False, what=what)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(self.view)
        self.resize(1100, 720)
        self.view.set_pixmap(pm)

    def showEvent(self, e):
        super().showEvent(e)
        # lúc này cửa sổ mới có kích thước thật -> tính lại cỡ "vừa cửa sổ"
        self.view.refit()
