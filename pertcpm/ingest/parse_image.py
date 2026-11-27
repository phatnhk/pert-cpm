# -*- coding: utf-8 -*-
"""Nạp đề từ ảnh chụp.

Mặc định đọc bằng **OCR offline** (:mod:`pertcpm.ingest.ocr`, miễn phí, không cần key);
tùy chọn trong Cài đặt cho phép nhờ Claude đọc (ảnh xấu / viết tay).
"""

from __future__ import annotations

from pathlib import Path

from ..core.model import Activity

_MEDIA = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
}


def _reader(reader: str | None) -> str:
    from ..llm import client

    return reader or client.get_image_reader()


def ready(reader: str | None = None) -> tuple[bool, str]:
    """(đọc ảnh được không, lý do) theo cách đọc đang chọn."""
    from ..llm import client

    if _reader(reader) == client.READER_CLAUDE:
        return client.ready()
    from . import ocr
    return ocr.available()


def problems_from_image_bytes(data: bytes, media_type: str = "image/png",
                              source_name: str = "", reader: str | None = None):
    """Ảnh → list[core.problem.Problem]."""
    from ..llm import client

    if _reader(reader) == client.READER_CLAUDE:
        problems = client.extract_problems_from_image(data, media_type)
    else:
        from . import ocr
        from .ocr_layout import problems_from_boxes

        boxes, info = ocr.ocr_image_ex(data)
        problems = problems_from_boxes(boxes)
        if not problems:
            raise RuntimeError(
                "OCR không tìm thấy bảng công việc nào trong ảnh.\n\n"
                "Thử: chụp/cắt ảnh rõ hơn, chỉ lấy phần đề; hoặc gõ/dán bảng bằng "
                "“Dán văn bản…”. Ảnh viết tay / mờ: chọn đọc bằng Claude trong Cài đặt.")
        if info.vietnamese:
            how = ("Tesseract tiếng Việt" if info.engine == ocr.ENGINE_TESS else
                   "%s + Tesseract tiếng Việt" % ocr.ENGINE_LABELS.get(info.engine, info.engine))
            note = ("Đọc bằng OCR (%s, có dấu) — kiểm tra lại mã, công việc trước và các số "
                    "trước khi giải." % how)
        else:
            note = ("Đọc bằng OCR — chữ KHÔNG có dấu tiếng Việt (%s). Kiểm tra lại mã, công việc "
                    "trước và các số trước khi giải." % (info.note or "chưa có Tesseract + vie"))
        for p in problems:
            p.warnings.append(note)
    for p in problems:
        p.source = source_name or p.source
    return problems


def extract(path: str) -> list[Activity]:
    """Kiểu cũ: các công việc của bài đầu tiên."""
    problems = extract_problems(path)
    for p in problems:
        if p.activities:
            return p.activities
    raise RuntimeError("Không đọc được bảng công việc từ ảnh.")


def extract_problems(path: str, reader: str | None = None):
    """Mọi bài trong một file ảnh → list[core.problem.Problem]."""
    p = Path(path)
    media_type = _MEDIA.get(p.suffix.lower(), "image/png")
    return problems_from_image_bytes(p.read_bytes(), media_type, "ảnh %s" % p.name, reader)


def extract_problems_from_images(images: list[tuple[bytes, str]], source: str = "",
                                 reader: str | None = None):
    """Đọc lần lượt nhiều ảnh (vd ảnh nhúng trong .docx), nối các bài lại.

    Bài trùng tiêu đề giữa các ảnh (vd 'Bài 1' ở cả hai ảnh) được đánh số lại.
    """
    out = []
    for k, (data, media_type) in enumerate(images, 1):
        name = "ảnh %d%s" % (k, (" trong " + source) if source else "")
        try:
            out += problems_from_image_bytes(data, media_type, name, reader)
        except RuntimeError:
            if len(images) == 1:
                raise
            continue          # ảnh minh họa không có bảng — bỏ qua, đọc ảnh khác
    if not out:
        raise RuntimeError("Không đọc được bảng công việc nào từ %d ảnh." % len(images))
    seen: dict[str, int] = {}
    for pr in out:
        seen[pr.title] = seen.get(pr.title, 0) + 1
        if seen[pr.title] > 1:
            pr.title = "%s (%d)" % (pr.title, seen[pr.title])
    return out
