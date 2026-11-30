# -*- coding: utf-8 -*-
"""OCR OFFLINE, miễn phí — đọc ảnh đề mà không cần Claude hay API key, CÓ dấu tiếng Việt.

Hai tầng:

1. **Engine cơ sở** — tìm vị trí chữ và đọc số / mã công việc (phần quyết định lời giải):

   * **RapidOCR** (gói ``rapidocr_onnxruntime``, model đóng gói sẵn) — đọc bảng rất chắc;
   * **Tesseract** ngôn ngữ ``eng`` — khi không có RapidOCR;
   * **Windows OCR** (gói ``winocr``) — dự phòng cuối.

   Các engine này KHÔNG đọc được dấu tiếng Việt ("Cong viec", "Céng ty"…).

2. **Bổ sung tiếng Việt** — **Tesseract + dữ liệu ``vie``** đọc lại cả ảnh; với mỗi ô
   chữ (lời đề, tiêu đề cột, mô tả — KHÔNG phải số hay mã) của engine cơ sở, lấy chữ
   có dấu của Tesseract ở cùng vị trí, và chỉ thay khi bỏ dấu đi vẫn khớp với chữ
   gốc. Nhờ vậy dấu tiếng Việt được thêm vào mà số liệu không bị đụng tới (Tesseract
   ``vie`` hay đọc nhầm mã đứng một mình, vd "A" → "Ầ").

Kết quả là list[:class:`OcrBox`]; dựng bảng nằm ở :mod:`pertcpm.ingest.ocr_layout`.

Dòng lệnh (dùng trong install.ps1 / build):

    python -m pertcpm.ingest.ocr --status
    python -m pertcpm.ingest.ocr --download-vie [--dest THƯ_MỤC]
"""

from __future__ import annotations

import copy
import difflib
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .ocr_layout import OcrBox

ENGINE_RAPID = "rapidocr"
ENGINE_TESS = "tesseract"
ENGINE_WINDOWS = "windows"
ENGINE_LABELS = {
    ENGINE_RAPID: "RapidOCR",
    ENGINE_TESS: "Tesseract",
    ENGINE_WINDOWS: "Windows OCR",
}

VIE_FILE = "vie.traineddata"
# tessdata_best: chính xác nhất cho chữ có dấu; tessdata_fast / tessdata: dự phòng
VIE_URLS = (
    "https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata",
    "https://github.com/tesseract-ocr/tessdata/raw/main/vie.traineddata",
    "https://github.com/tesseract-ocr/tessdata_fast/raw/main/vie.traineddata",
)
TESS_WINGET_ID = "UB-Mannheim.TesseractOCR"

_rapid_engine = None   # khởi tạo một lần (nạp model mất ~1 giây)
_rapid_lock = threading.Lock()

_CACHE_MAX = 8         # nhớ kết quả vài ảnh gần nhất: mở lại cùng ảnh thì xong ngay
_cache: "OrderedDict[tuple, tuple[list[OcrBox], OcrInfo]]" = OrderedDict()
_cache_lock = threading.Lock()


# --------------------------------------------------------------------------- #
#  Tìm Tesseract & dữ liệu tiếng Việt
# --------------------------------------------------------------------------- #
def _app_dirs() -> list[Path]:
    """Thư mục cạnh file .exe (bản cài) / gốc dự án (chạy từ mã nguồn)."""
    out = []
    if getattr(sys, "frozen", False):
        out.append(Path(sys.executable).resolve().parent)
        if getattr(sys, "_MEIPASS", None):
            out.append(Path(sys._MEIPASS))
    out.append(Path(__file__).resolve().parents[2])
    return out


def user_data_dir() -> Path:
    """Nơi ghi được để tải dữ liệu về: %APPDATA%\\PERT-CPM-Solver (Windows) / ~/.pertcpm."""
    base = os.environ.get("APPDATA")
    return (Path(base) / "PERT-CPM-Solver") if base else (Path.home() / ".pertcpm")


def tesseract_path() -> str | None:
    env = os.environ.get("PERTCPM_TESSERACT")
    cands = [Path(env)] if env else []
    for d in _app_dirs():
        cands += [d / "tesseract" / "tesseract.exe", d / "tools" / "tesseract" / "tesseract.exe"]
    for c in cands:
        if c.is_file():
            return str(c)
    found = shutil.which("tesseract")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            c = Path(base) / "Tesseract-OCR" / "tesseract.exe"
            if c.is_file():
                return str(c)
    return None


def _tessdata_candidates(exe: str | None) -> list[Path]:
    out = []
    if os.environ.get("PERTCPM_TESSDATA"):
        out.append(Path(os.environ["PERTCPM_TESSDATA"]))
    for d in _app_dirs():
        out += [d / "tessdata", d / "pertcpm" / "models" / "tessdata"]
    out.append(user_data_dir() / "tessdata")
    if exe:
        out.append(Path(exe).resolve().parent / "tessdata")
    if os.environ.get("TESSDATA_PREFIX"):
        p = Path(os.environ["TESSDATA_PREFIX"])
        out += [p, p / "tessdata"]
    out += [Path(p) for p in sorted(map(str, Path("/usr/share/tesseract-ocr").glob("*/tessdata")))]
    out += [Path("/usr/share/tessdata"), Path("/usr/local/share/tessdata")]
    return out


def tessdata_for(lang: str, exe: str | None = None) -> Path | None:
    """Thư mục tessdata có ``<lang>.traineddata``."""
    for d in _tessdata_candidates(exe if exe is not None else tesseract_path()):
        if (d / ("%s.traineddata" % lang)).is_file():
            return d
    return None


def vietnamese_status() -> tuple[bool, str]:
    exe = tesseract_path()
    if not exe:
        return False, ("Chưa có Tesseract → chữ đọc từ ảnh sẽ KHÔNG có dấu. Cài bằng: "
                       "winget install %s" % TESS_WINGET_ID)
    if not tessdata_for("vie", exe):
        return False, ("Có Tesseract nhưng thiếu dữ liệu tiếng Việt (vie.traineddata) → "
                       "bấm “Tải dữ liệu tiếng Việt” trong Cài đặt.")
    return True, "Đọc được dấu tiếng Việt (Tesseract + vie)."


# --------------------------------------------------------------------------- #
#  Engine có sẵn
# --------------------------------------------------------------------------- #
def _has_rapid() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _has_windows() -> bool:
    try:
        import winocr  # noqa: F401
        return True
    except Exception:
        return False


def _tess_base_lang(exe: str) -> str | None:
    if tessdata_for("eng", exe):
        return "eng"
    if tessdata_for("vie", exe):
        return "vie"
    return None


def engines() -> list[str]:
    """Engine cơ sở dùng được trên máy này, theo thứ tự ưu tiên."""
    out = []
    if _has_rapid():
        out.append(ENGINE_RAPID)
    exe = tesseract_path()
    if exe and _tess_base_lang(exe):
        out.append(ENGINE_TESS)
    if _has_windows():
        out.append(ENGINE_WINDOWS)
    return out


def available() -> tuple[bool, str]:
    found = engines()
    if not found:
        return False, ("Chưa có thư viện OCR. Cài bằng:  pip install rapidocr_onnxruntime   "
                       "(hoặc cài Tesseract: winget install %s) — rồi mở lại app." % TESS_WINGET_ID)
    vi_ok, vi_why = vietnamese_status()
    return True, "OCR offline: %s. %s" % (", ".join(ENGINE_LABELS[e] for e in found), vi_why)


# --------------------------------------------------------------------------- #
#  Chạy OCR
# --------------------------------------------------------------------------- #
@dataclass
class OcrInfo:
    engine: str = ""
    vietnamese: bool = False      # đã bổ sung dấu tiếng Việt bằng Tesseract vie
    replaced: int = 0             # số ô chữ được thay bằng bản có dấu
    note: str = ""


def ocr_image(data: bytes) -> list[OcrBox]:
    return ocr_image_ex(data)[0]


def ocr_image_ex(data: bytes) -> tuple[list[OcrBox], OcrInfo]:
    """Ảnh (bytes) → (list[OcrBox], OcrInfo). Thử lần lượt các engine cơ sở.

    Kết quả được nhớ theo nội dung ảnh + engine sẵn có; trả về BẢN SAO nên bên gọi
    sửa thoải mái.
    """
    names = engines()
    vi_ok, vi_why = vietnamese_status()
    key = (hashlib.sha256(data).hexdigest(), tuple(names), vi_ok)
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return copy.deepcopy(hit)

    boxes, info = _ocr_uncached(_prepare(data), names, vi_ok, vi_why)
    with _cache_lock:
        _cache[key] = copy.deepcopy((boxes, info))
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return boxes, info


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _ocr_uncached(data: bytes, names: list[str], vi_ok: bool, vi_why: str):
    # Tesseract 'vie' đọc lại CẢ trang, độc lập với engine cơ sở → chạy song song
    # (tiến trình riêng) thay vì nối đuôi.
    pool = ThreadPoolExecutor(max_workers=1) if vi_ok else None
    vie_job = pool.submit(tesseract_words, data, "vie", 20.0) if pool else None
    try:
        errors = []
        info = OcrInfo()
        boxes: list[OcrBox] = []
        for name in names:
            try:
                boxes = _ENGINES[name](data)
            except Exception as e:  # noqa: BLE001 - thử engine kế tiếp
                errors.append("%s: %s" % (ENGINE_LABELS[name], e))
                continue
            if boxes:
                info.engine = name
                break
            errors.append("%s: không nhận ra chữ nào." % ENGINE_LABELS[name])
        if not boxes:
            if not errors:
                raise RuntimeError(available()[1])
            raise RuntimeError("Không OCR được ảnh.\n" + "\n".join(errors))

        try:
            info.replaced += repair_digits(data, boxes)
        except Exception:  # noqa: BLE001 - chỉ là bước sửa thêm
            pass

        if vie_job is not None:
            try:
                info.replaced = add_vietnamese(boxes, vie_job.result())
                info.vietnamese = True
            except Exception as e:  # noqa: BLE001 - vẫn dùng kết quả không dấu
                info.note = "Không bổ sung được dấu tiếng Việt: %s" % e
        else:
            info.note = vi_why
        return boxes, info
    finally:
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)


def _prepare(data: bytes) -> bytes:
    """Ảnh nhỏ → phóng to cho OCR dễ đọc; bỏ nền trong suốt; đổi về PNG RGB."""
    try:
        from PIL import Image
    except Exception:
        return data
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        return data
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1])
        img = bg
    if max(img.size) < 1600:
        k = 1600 / max(img.size)
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)
    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG")
    return out.getvalue()


# --------------------------------------------------------------------------- #
#  Tesseract (gọi trực tiếp tesseract.exe, không cần thư viện Python nào)
# --------------------------------------------------------------------------- #
@dataclass
class TessWord:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    line: tuple
    conf: float

    @property
    def h(self) -> float:
        return max(1.0, self.y1 - self.y0)


def _no_window() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def run_tesseract_tsv(data: bytes, lang: str, psm: int = 3, timeout: int = 120) -> str:
    exe = tesseract_path()
    if not exe:
        raise RuntimeError("Không tìm thấy tesseract.exe.")
    cmd = [exe, "stdin", "stdout", "-l", lang, "--psm", str(psm),
           "-c", "tessedit_create_tsv=1", "-c", "tessedit_create_txt=0"]
    tdir = tessdata_for(lang, exe)
    if tdir is not None:
        cmd += ["--tessdata-dir", str(tdir)]
    r = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout,
                       creationflags=_no_window())
    if r.returncode != 0:
        raise RuntimeError("Tesseract lỗi %s: %s" % (r.returncode,
                           r.stderr.decode("utf-8", "replace")[-300:]))
    return r.stdout.decode("utf-8", "replace")


def parse_tsv(tsv: str, min_conf: float = 0.0) -> list[TessWord]:
    words = []
    for line in tsv.splitlines()[1:]:
        p = line.split("\t")
        if len(p) < 12 or p[0] != "5":
            continue
        text = p[11].strip()
        try:
            conf = float(p[10])
            left, top, w, h = (float(p[k]) for k in (6, 7, 8, 9))
        except ValueError:
            continue
        if not text or conf < min_conf:
            continue
        words.append(TessWord(text, left, top, left + w, top + h, (p[2], p[3], p[4]), conf))
    return words


def tesseract_words(data: bytes, lang: str, min_conf: float = 0.0) -> list[TessWord]:
    return parse_tsv(run_tesseract_tsv(data, lang), min_conf)


def words_to_boxes(words: list[TessWord]) -> list[OcrBox]:
    """Gộp các từ sát nhau trên cùng một dòng thành cụm (giống ô của RapidOCR);
    khoảng trống lớn (đường kẻ / cột bảng) tách cụm."""
    boxes: list[OcrBox] = []
    cur, cur_line = None, None
    for w in sorted(_split_bars(words), key=lambda w: (w.line, w.x0)):
        if w.text in ("|", "BAR"):
            cur = None            # đường kẻ dọc của bảng bị đọc thành "|" → ranh giới ô
            continue
        if re.fullmatch(r"[│┃¦]{1,2}", w.text):
            cur = None
            continue
        if cur is not None and w.line == cur_line and w.x0 - cur.x1 <= 0.8 * w.h:
            cur.text += " " + w.text
            cur.x1, cur.y0, cur.y1 = w.x1, min(cur.y0, w.y0), max(cur.y1, w.y1)
        else:
            cur = OcrBox(w.text, w.x0, w.y0, w.x1, w.y1)
            cur_line = w.line
            boxes.append(cur)
    return boxes


def _split_bars(words: list[TessWord]) -> list[TessWord]:
    """'(ngày)|' hay 'Predecessor|Opt.' → tách tại '|' (đường kẻ dọc dính vào chữ)."""
    out = []
    for w in words:
        if "|" not in w.text or w.text == "|":
            out.append(w)
            continue
        parts = re.split(r"(\|)", w.text)
        total = max(1, len(w.text))
        pos = 0
        for part in parts:
            if not part:
                continue
            x0 = w.x0 + (w.x1 - w.x0) * pos / total
            x1 = w.x0 + (w.x1 - w.x0) * (pos + len(part)) / total
            out.append(TessWord("|" if part == "|" else part.strip(), x0, w.y0, x1, w.y1,
                                w.line, w.conf))
            pos += len(part)
    return [w for w in out if w.text]


def _tesseract_base(data: bytes) -> list[OcrBox]:
    exe = tesseract_path()
    lang = _tess_base_lang(exe) if exe else None
    if not lang:
        raise RuntimeError("Tesseract thiếu dữ liệu ngôn ngữ (eng/vie).")
    # bỏ từ Tesseract không tự tin (thường là rác do đọc nhầm đường kẻ bảng)
    return words_to_boxes(tesseract_words(data, lang))


def repair_digits(data: bytes, boxes: list[OcrBox]) -> int:
    """Ô số bị đọc thành MỘT chữ thường (vd '4' → 'a') nằm sau mã công việc trên cùng dòng:
    cắt riêng ô đó, đọc lại bằng Tesseract chỉ cho phép chữ số. Trả về số ô đã sửa."""
    exe = tesseract_path()
    lang = _tess_base_lang(exe) if exe else None
    if not lang:
        return 0
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("L")
    except Exception:
        return 0
    n = 0
    for b in boxes:
        if not re.fullmatch(r"[a-z]", b.text):
            continue
        same_line = [x for x in boxes if x is not b and abs(x.cy - b.cy) < 0.5 * b.h and x.x1 <= b.x0]
        if not any(re.fullmatch(r"[A-ZĐ]{1,3}\d{0,3}", x.text) for x in same_line):
            continue
        pad = int(0.6 * b.h)
        crop = img.crop((max(0, int(b.x0) - pad), max(0, int(b.y0) - pad),
                         int(b.x1) + pad, int(b.y1) + pad))
        crop = crop.resize((crop.width * 2, crop.height * 2))
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        cmd = [exe, "stdin", "stdout", "-l", lang, "--psm", "7",
               "-c", "tessedit_char_whitelist=0123456789.,"]
        tdir = tessdata_for(lang, exe)
        if tdir is not None:
            cmd += ["--tessdata-dir", str(tdir)]
        try:
            r = subprocess.run(cmd, input=buf.getvalue(), capture_output=True, timeout=20,
                               creationflags=_no_window())
        except Exception:
            continue
        txt = r.stdout.decode("utf-8", "replace").strip()
        if re.fullmatch(r"\d{1,3}(?:[.,]\d+)?", txt):
            b.text = txt
            n += 1
    return n


# --------------------------------------------------------------------------- #
#  Bổ sung dấu tiếng Việt
# --------------------------------------------------------------------------- #
_CODE_OR_NUM = re.compile(r"^(?:[A-ZĐ]{1,3}\d{0,3}|-?\d+(?:[.,]\d+)?|-+|[,;()]+)$")


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", strip_accents(s).lower())


def _is_textlike(text: str) -> bool:
    """Ô chữ cần thêm dấu: có ≥ 3 chữ cái và không chỉ gồm mã / số / gạch."""
    if sum(ch.isalpha() for ch in text) < 3:
        return False
    toks = text.replace(",", " ").split()
    return not all(_CODE_OR_NUM.match(t) for t in toks)


def add_vietnamese(boxes: list[OcrBox], vie_words: list[TessWord],
                   min_ratio: float = 0.55) -> int:
    """Thay chữ của các ô chữ bằng bản có dấu của Tesseract vie ở cùng vị trí.

    Chỉ thay khi (bỏ dấu) hai bản giống nhau ≥ ``min_ratio`` — tránh lấy nhầm chữ của
    ô bên cạnh. Trả về số ô đã thay.
    """
    n = 0
    for b in boxes:
        if not _is_textlike(b.text):
            continue
        pad = 0.35 * (b.y1 - b.y0)
        inside = [w for w in vie_words
                  if b.x0 - pad <= (w.x0 + w.x1) / 2 <= b.x1 + pad
                  and b.y0 <= (w.y0 + w.y1) / 2 <= b.y1]
        if not inside:
            continue
        inside.sort(key=lambda w: (w.line, w.x0))
        vi = " ".join(w.text for w in inside)
        if difflib.SequenceMatcher(None, _key(vi), _key(b.text)).ratio() >= min_ratio:
            if vi != b.text:
                b.text = vi
                n += 1
    return n


# --------------------------------------------------------------------------- #
#  Các engine cơ sở khác
# --------------------------------------------------------------------------- #
def _new_rapid_engine():
    """RapidOCR với arena bộ nhớ của onnxruntime BẬT lại.

    RapidOCR tắt arena (``enable_cpu_mem_arena = False``) nên mỗi ảnh có kích thước mới
    phải cấp phát lại toàn bộ bộ đệm: ảnh đề ~1700 px mất ~9 s thay vì ~5 s, kết quả
    nhận dạng y hệt. Chỉ vá trong lúc tạo session; API nội bộ đổi thì dùng mặc định.
    """
    from rapidocr_onnxruntime import RapidOCR

    try:
        from rapidocr_onnxruntime.utils.infer_engine import OrtInferSession
        orig = OrtInferSession.__dict__["_init_sess_opts"]
    except Exception:  # noqa: BLE001
        return RapidOCR()

    def with_arena(config):
        opts = orig.__func__(config)
        opts.enable_cpu_mem_arena = True
        return opts

    OrtInferSession._init_sess_opts = staticmethod(with_arena)
    try:
        return RapidOCR()
    finally:
        OrtInferSession._init_sess_opts = orig


def _rapid(data: bytes) -> list[OcrBox]:
    global _rapid_engine
    with _rapid_lock:
        if _rapid_engine is None:
            _rapid_engine = _new_rapid_engine()
        result, _ = _rapid_engine(data)
    boxes = []
    for item in result or []:
        pts, text = item[0], item[1]
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
        boxes.append(OcrBox(str(text), min(xs), min(ys), max(xs), max(ys)))
    return boxes


def _windows(data: bytes) -> list[OcrBox]:
    from PIL import Image
    import winocr

    img = Image.open(io.BytesIO(data))
    last = None
    for lang in ("vi", "en-US", "en"):
        try:
            res = winocr.recognize_pil_sync(img, lang)
        except Exception as e:  # noqa: BLE001 - máy chưa cài gói ngôn ngữ OCR đó
            last = e
            continue
        words = []
        for k, line in enumerate(res.get("lines", [])):
            for w in line.get("words", []):
                r = w["bounding_rect"]
                words.append(TessWord(w["text"], r["x"], r["y"], r["x"] + r["width"],
                                      r["y"] + r["height"], (k,), 100.0))
        if words:
            return words_to_boxes(words)
    raise RuntimeError("Windows OCR không chạy được (%s)." % last)


_ENGINES = {ENGINE_RAPID: _rapid, ENGINE_TESS: _tesseract_base, ENGINE_WINDOWS: _windows}


# --------------------------------------------------------------------------- #
#  Tải dữ liệu tiếng Việt
# --------------------------------------------------------------------------- #
def download_vietnamese(dest: str | Path | None = None, progress=None) -> Path:
    """Tải vie.traineddata về ``dest`` (mặc định: thư mục dữ liệu người dùng). Trả về đường dẫn file."""
    import urllib.request

    dest_dir = Path(dest) if dest else (user_data_dir() / "tessdata")
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / VIE_FILE
    errors = []
    for url in VIE_URLS:
        tmp = target.with_suffix(".part")
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
            if tmp.stat().st_size < 500_000:
                raise RuntimeError("file tải về quá nhỏ (%d byte)" % tmp.stat().st_size)
            tmp.replace(target)
            return target
        except Exception as e:  # noqa: BLE001 - thử nguồn kế tiếp
            errors.append("%s: %s" % (url, e))
            try:
                tmp.unlink()
            except OSError:
                pass
    raise RuntimeError("Không tải được dữ liệu tiếng Việt:\n" + "\n".join(errors))


def _main(argv=None) -> int:
    import argparse

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="OCR offline của PERT-CPM Solver.")
    ap.add_argument("--status", action="store_true", help="in tình trạng các engine OCR")
    ap.add_argument("--download-vie", action="store_true", help="tải dữ liệu tiếng Việt cho Tesseract")
    ap.add_argument("--dest", default=None, help="thư mục lưu vie.traineddata")
    ap.add_argument("--image", default=None, help="thử OCR một ảnh và in các ô chữ")
    a = ap.parse_args(argv)
    if a.download_vie:
        if a.dest is None and tessdata_for("vie"):
            print("Đã có:", tessdata_for("vie") / VIE_FILE)
        else:
            print("Đã tải:", download_vietnamese(a.dest))
    if a.image:
        boxes, info = ocr_image_ex(Path(a.image).read_bytes())
        print(info)
        for b in boxes:
            print("%5d %5d  %s" % (b.x0, b.y0, b.text))
    if a.status or not (a.download_vie or a.image):
        print("Tesseract:", tesseract_path() or "(không có)")
        print("Engine cơ sở:", ", ".join(engines()) or "(không có)")
        print(available()[1])
    return 0


if __name__ == "__main__":
    sys.exit(_main())
