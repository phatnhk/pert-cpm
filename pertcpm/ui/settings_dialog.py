# -*- coding: utf-8 -*-
"""Hộp thoại Cài đặt — cách đọc đề từ ảnh (OCR offline / Claude), backend Claude và API key."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QLabel, QLineEdit, QMessageBox, QPushButton,
    QVBoxLayout,
)

from ..llm import client as llm


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt")
        self.resize(640, 440)

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Mọi tính toán PERT / CPM / Gantt / AON / AOA và đọc đề .docx đều chạy "
            "<b>offline</b>, không cần gì cả."))

        lay.addWidget(QLabel("<b>Đọc đề từ ảnh bằng</b>"))
        self.reader = QComboBox()
        for value in (llm.READER_OCR, llm.READER_CLAUDE):
            self.reader.addItem(llm.READER_LABELS[value], value)
        cur_r = self.reader.findData(llm.get_image_reader())
        self.reader.setCurrentIndex(cur_r if cur_r >= 0 else 0)
        self.reader.currentIndexChanged.connect(self._refresh)
        lay.addWidget(self.reader)
        self.ocr_note = QLabel("")
        self.ocr_note.setWordWrap(True)
        lay.addWidget(self.ocr_note)
        self.btn_vie = QPushButton("Tải dữ liệu tiếng Việt cho OCR (~0,5 MB)")
        self.btn_vie.clicked.connect(self._download_vie)
        lay.addWidget(self.btn_vie)

        lay.addWidget(QLabel(
            "<hr><b>Claude</b> — chỉ cần cho <b>“Giải thích sâu hơn”</b> và khi chọn đọc "
            "ảnh bằng Claude."))

        lay.addWidget(QLabel("<b>Cách gọi Claude</b>"))
        self.backend = QComboBox()
        for value in (llm.BACKEND_AUTO, llm.BACKEND_CLI, llm.BACKEND_API):
            self.backend.addItem(llm.BACKEND_LABELS[value], value)
        cur = self.backend.findData(llm.get_backend())
        self.backend.setCurrentIndex(cur if cur >= 0 else 0)
        self.backend.currentIndexChanged.connect(self._refresh)
        lay.addWidget(self.backend)

        self.cli_note = QLabel("")
        self.cli_note.setWordWrap(True)
        lay.addWidget(self.cli_note)

        lay.addWidget(QLabel(
            "<b>Claude API key</b> — chỉ cần khi dùng backend “Anthropic API key”.<br>"
            "Ưu tiên biến môi trường <code>ANTHROPIC_API_KEY</code>; key nhập ở đây "
            "lưu vào <code>config.local.json</code> (không đưa lên git)."))
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("sk-ant-…")
        saved = llm.load_config().get("anthropic_api_key")
        if saved:
            self.key_edit.setText(saved)
        self.key_edit.textChanged.connect(self._refresh)
        lay.addWidget(self.key_edit)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self._refresh()

    # ------------------------------------------------------------------ #
    def _refresh(self, *_):
        from ..ingest import ocr
        ok_ocr, why_ocr = ocr.available()
        vi_ok, _ = ocr.vietnamese_status()
        self.ocr_note.setText(("✔ " if ok_ocr and vi_ok else "⚠ ") + why_ocr)
        # chỉ hiện nút tải khi đã có tesseract.exe mà thiếu vie.traineddata
        self.btn_vie.setVisible(bool(ocr.tesseract_path()) and not ocr.tessdata_for("vie"))

        path = llm.cli_path()
        if path:
            self.cli_note.setText(
                "✔ Tìm thấy Claude Code CLI: <code>%s</code> — dùng gói thuê bao "
                "Claude Code, <b>không trừ credit API</b>." % path)
        else:
            self.cli_note.setText(
                "✖ Không thấy lệnh <code>claude</code> trên máy. Cài Claude Code và "
                "đăng nhập thì mới dùng được backend CLI.")
        # xem trước kết quả với lựa chọn đang chọn (không ghi config)
        ok, why = llm.ready(self.backend.currentData())
        self.status.setText(("✔ " if ok else "⚠ ") + why)

    def _download_vie(self):
        from ..ingest import ocr
        from .worker import Worker

        self.btn_vie.setEnabled(False)
        self.btn_vie.setText("Đang tải…")
        self._dl = Worker(ocr.download_vietnamese)
        self._dl.done.connect(lambda path: (QMessageBox.information(
            self, "Đã tải", "Đã lưu dữ liệu tiếng Việt vào:\n%s" % path), self._dl_finish()))
        self._dl.failed.connect(lambda m: (QMessageBox.warning(self, "Không tải được", m),
                                           self._dl_finish()))
        self._dl.start()

    def _dl_finish(self):
        self.btn_vie.setEnabled(True)
        self.btn_vie.setText("Tải dữ liệu tiếng Việt cho OCR (~0,5 MB)")
        self._refresh()

    def _save(self):
        key = self.key_edit.text().strip()
        if key:
            llm.save_api_key(key)
        llm.save_backend(self.backend.currentData())
        llm.save_image_reader(self.reader.currentData())
        self.accept()
