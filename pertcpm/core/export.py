# -*- coding: utf-8 -*-
"""Xuất lời giải gộp nhiều bài: một file .md + thư mục ảnh (Gantt / AON / AOA) cạnh nó."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .explain import build_combined_markdown

_KINDS = (("gantt_png", "Biểu đồ Gantt", "gantt"),
          ("aon_png", "Sơ đồ mạng AON", "aon"),
          ("aoa_png", "Sơ đồ mạng AOA", "aoa"))


def slug(text: str) -> str:
    """'Câu 1' -> 'cau-1' (bỏ dấu tiếng Việt, chỉ giữ a-z0-9-)."""
    t = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "bai"


def export_combined(results, md_path: str | Path, title: str = "Lời giải đề") -> list[Path]:
    """Ghi ``md_path`` và thư mục ``<tên>_hinh/`` chứa ảnh của từng bài.

    Trả về danh sách file đã ghi (file .md đứng đầu).
    """
    md_path = Path(md_path)
    img_dir = md_path.with_name(md_path.stem + "_hinh")
    written: list[Path] = []
    images: dict[int, list[tuple[str, str]]] = {}
    used: set[str] = set()

    for i, r in enumerate(results):
        if not r.ok:
            continue
        base = slug(r.problem.title)
        while base in used:
            base += "-%d" % (i + 1)
        used.add(base)
        for attr, caption, suffix in _KINDS:
            data = getattr(r.bundle, attr, b"")
            if not data:
                continue
            img_dir.mkdir(parents=True, exist_ok=True)
            f = img_dir / ("%s_%s.png" % (base, suffix))
            f.write_bytes(data)
            written.append(f)
            images.setdefault(i, []).append((caption, "%s/%s" % (img_dir.name, f.name)))

    md = build_combined_markdown(results, images, title=title)
    md_path.write_text(md, encoding="utf-8")
    return [md_path] + written
