# -*- coding: utf-8 -*-
"""Tối ưu tốc độ OCR: nhớ kết quả, chạy Tesseract 'vie' song song, arena của onnxruntime.

Chạy: python -m pytest tests/test_ocr_speed.py
"""

import time

import pytest

from pertcpm.ingest import ocr
from pertcpm.ingest.ocr import TessWord
from pertcpm.ingest.ocr_layout import OcrBox


@pytest.fixture(autouse=True)
def fresh_cache():
    ocr.clear_cache()
    yield
    ocr.clear_cache()


@pytest.fixture
def fake_engine(monkeypatch):
    """Một engine cơ sở giả (đếm số lần chạy), không có Tesseract."""
    calls = []

    def engine(data):
        calls.append(data)
        return [OcrBox("Cong viec", 0, 0, 100, 20), OcrBox("12", 120, 0, 140, 20)]

    monkeypatch.setattr(ocr, "engines", lambda: ["fake"])
    monkeypatch.setitem(ocr._ENGINES, "fake", engine)
    monkeypatch.setitem(ocr.ENGINE_LABELS, "fake", "Fake")
    monkeypatch.setattr(ocr, "vietnamese_status", lambda: (False, "không có vie"))
    monkeypatch.setattr(ocr, "repair_digits", lambda data, boxes: 0)
    return calls


def test_same_image_is_read_once(fake_engine):
    b1, info1 = ocr.ocr_image_ex(b"anh-1")
    b2, info2 = ocr.ocr_image_ex(b"anh-1")
    assert len(fake_engine) == 1
    assert [b.text for b in b1] == [b.text for b in b2] and info1 == info2


def test_cache_returns_independent_copies(fake_engine):
    b1, _ = ocr.ocr_image_ex(b"anh-1")
    b1[0].text = "đã sửa"                       # bên gọi (dựng bảng) được phép sửa
    b2, _ = ocr.ocr_image_ex(b"anh-1")
    assert b2[0].text == "Cong viec"


def test_different_image_or_engines_miss_cache(fake_engine, monkeypatch):
    ocr.ocr_image_ex(b"anh-1")
    ocr.ocr_image_ex(b"anh-2")
    assert len(fake_engine) == 2
    monkeypatch.setattr(ocr, "vietnamese_status", lambda: (True, ""))   # vừa tải dữ liệu vie
    monkeypatch.setattr(ocr, "tesseract_words", lambda data, lang, min_conf=0.0: [])
    ocr.ocr_image_ex(b"anh-1")
    assert len(fake_engine) == 3


def test_cache_is_bounded(fake_engine):
    for k in range(ocr._CACHE_MAX + 3):
        ocr.ocr_image_ex(b"anh-%d" % k)
    assert len(ocr._cache) == ocr._CACHE_MAX
    ocr.ocr_image_ex(b"anh-0")                  # đã bị đẩy ra → đọc lại
    assert len(fake_engine) == ocr._CACHE_MAX + 4


def test_failure_is_not_cached(fake_engine, monkeypatch):
    monkeypatch.setitem(ocr._ENGINES, "fake", lambda data: [])
    with pytest.raises(RuntimeError):
        ocr.ocr_image_ex(b"trang")
    assert not ocr._cache


def test_vietnamese_pass_runs_in_parallel(fake_engine, monkeypatch):
    """Engine cơ sở và Tesseract 'vie' mỗi bên 0,4 s → song song thì tổng ≈ 0,4 s."""
    def slow_base(data):
        time.sleep(0.4)
        return [OcrBox("Cong viec", 0, 0, 100, 20)]

    def slow_vie(data, lang, min_conf=0.0):
        assert lang == "vie" and min_conf == 20.0
        time.sleep(0.4)
        return [TessWord("Công", 0, 0, 45, 20, (1,), 90.0), TessWord("việc", 50, 0, 100, 20, (1,), 90.0)]

    monkeypatch.setitem(ocr._ENGINES, "fake", slow_base)
    monkeypatch.setattr(ocr, "vietnamese_status", lambda: (True, ""))
    monkeypatch.setattr(ocr, "tesseract_words", slow_vie)
    t = time.perf_counter()
    boxes, info = ocr.ocr_image_ex(b"anh")
    elapsed = time.perf_counter() - t
    assert [b.text for b in boxes] == ["Công việc"]
    assert info.vietnamese and info.replaced == 1
    assert elapsed < 0.7, elapsed


def test_vietnamese_failure_keeps_base_result(fake_engine, monkeypatch):
    def broken(data, lang, min_conf=0.0):
        raise RuntimeError("tesseract hỏng")

    monkeypatch.setattr(ocr, "vietnamese_status", lambda: (True, ""))
    monkeypatch.setattr(ocr, "tesseract_words", broken)
    boxes, info = ocr.ocr_image_ex(b"anh")
    assert [b.text for b in boxes] == ["Cong viec", "12"]
    assert not info.vietnamese and "tesseract hỏng" in info.note


def test_rapid_engine_enables_memory_arena():
    pytest.importorskip("rapidocr_onnxruntime")
    from rapidocr_onnxruntime.utils.infer_engine import OrtInferSession

    before = OrtInferSession.__dict__["_init_sess_opts"]
    seen = []
    real = before.__func__

    def spy(config):
        opts = real(config)
        seen.append(opts)
        return opts

    OrtInferSession._init_sess_opts = staticmethod(spy)
    try:
        engine = ocr._new_rapid_engine()
        assert OrtInferSession.__dict__["_init_sess_opts"].__func__ is spy   # đã trả lại như cũ
    finally:
        OrtInferSession._init_sess_opts = before
    assert seen and all(o.enable_cpu_mem_arena for o in seen)            # det, cls, rec
    assert engine is not None
