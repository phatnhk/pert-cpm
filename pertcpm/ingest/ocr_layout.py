# -*- coding: utf-8 -*-
"""Dựng lại đề (các Câu + bảng công việc) từ kết quả OCR: các ô chữ kèm tọa độ.

Không phụ thuộc engine OCR nào — :mod:`pertcpm.ingest.ocr` đổi kết quả của
RapidOCR / Windows OCR thành list[:class:`OcrBox`] rồi gọi :func:`problems_from_boxes`.

Các bước:

1. **Chuẩn hóa chữ** (NFKC, các kiểu gạch ngang → "-", dấu phẩy toàn khổ → ",",
   "1O" → "10" trong ô toàn số).
2. **Gom dòng**: ô nào chồng lấn theo chiều dọc thì cùng một dòng.
3. **Tách ô dính nhau**: OCR đôi khi đọc "4 8 12" hay "A --" thành một ô — tách
   khi mọi từ trong ô là số / mã IN HOA / gạch ngang (không tách "B, C" hay mô tả).
4. **Tìm bảng**: dòng dữ liệu = ô đầu là mã công việc + có ít nhất một số. Các dòng
   dữ liệu liền nhau là một bảng; tối đa 3 dòng ngay trên có chữ tiêu đề cột là
   phần tiêu đề.
5. **Xếp cột**: các ô của dòng dữ liệu chồng lấn nhau theo chiều ngang thì cùng một
   cột; ô của mọi dòng (kể cả tiêu đề gộp 2 dòng) xếp vào cột chồng lấn nhiều nhất. Chữ dài nằm bên phải
   bảng (lời đề "bảng bên") được tách ra thành đoạn văn riêng, đặt sau bảng.
6. Dòng không thuộc bảng là đoạn văn; dòng bị ngắt giữa câu được nối lại.
7. Đọc bảng bằng :func:`parse_docx.parse_activity_table` (nhận cột theo tiêu đề) và
   tách bài bằng :func:`parse_docx.problems_from_blocks` — y hệt khi nạp .docx.
"""

from __future__ import annotations

import re
import statistics
import unicodedata
from dataclasses import dataclass

from .parse_docx import (
    HEADING_RE, TableBlock, TextBlock, _role_of, parse_activity_table, problems_from_blocks,
)


@dataclass(eq=False)
class OcrBox:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    parent: "OcrBox | None" = None      # ô gốc nếu ô này được tách ra từ một ô dính

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def h(self) -> float:
        return max(1.0, self.y1 - self.y0)


_DASHES = "‐‑‒–—―−一ー－_"
_UPCODE = re.compile(r"^[A-ZĐ]{1,3}\d{0,3}$")
_NUMLIKE = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_DASH_TOKEN = re.compile(r"^-{1,3}$")
_CODE_CELL = re.compile(r"^(?:[A-ZĐ]{1,3}\d{0,3}|[a-z]|\d{1,3})$")   # 'c' = C đọc thành chữ thường
_LABEL_START = re.compile(r"^\s*(?:[a-zđ]|\d{1,2}|[ivx]{1,4})\s*[).]\s|^\s*[-•+*]\s", re.IGNORECASE)


def normalize_text(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "")
    for d in _DASHES:
        t = t.replace(d, "-")
    t = t.replace("，", ",").replace("、", ",").replace("；", ";").replace("|", " ")
    t = re.sub(r"\s+", " ", t).strip()
    if t in (".", "_", "~", "^", "'", "`", "..", "_-", "-_", "=", "==", "-=", "=-", "~~"):
        # ô 'không có' (gạch ngang) bị OCR đọc nhầm
        t = "-"
    # mã một chữ cái bị đọc lặp hoa/thường ("Cc", "cC")
    m = re.fullmatch(r"([A-Za-z])([A-Za-z])", t)
    if m and m.group(1).lower() == m.group(2).lower() and m.group(1) != m.group(2):
        t = m.group(1).upper()
    # ô toàn số mà OCR đọc nhầm chữ O / l / I
    if re.fullmatch(r"[\dOolI]+(?:[.,][\dOolI]+)?", t) and re.search(r"\d", t):
        t = t.translate(str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1"}))
    return t


# --------------------------------------------------------------------------- #
#  Dòng & ô
# --------------------------------------------------------------------------- #
def group_lines(boxes: list[OcrBox]) -> list[list[OcrBox]]:
    """Gom ô thành dòng (trên → dưới), trong dòng sắp trái → phải.

    So **tâm** theo chiều dọc chứ không so độ chồng lấn: engine như RapidOCR nới khung
    chữ rộng ra nên khung của hai dòng liền nhau có thể chồng lên nhau, nhưng khoảng
    cách giữa hai tâm thì vẫn bằng bước dòng.
    """
    lines: list[list[OcrBox]] = []
    centers: list[float] = []
    heights: list[float] = []
    for b in sorted(boxes, key=lambda b: (b.cy, b.x0)):
        best, best_d = None, None
        for k in range(max(0, len(lines) - 4), len(lines)):   # vài dòng gần nhất
            d = abs(b.cy - centers[k])
            if d <= 0.4 * max(b.h, heights[k]) and (best_d is None or d < best_d):
                best, best_d = k, d
        if best is None:
            lines.append([b])
            centers.append(b.cy)
            heights.append(b.h)
        else:
            lines[best].append(b)
            centers[best] = statistics.median(x.cy for x in lines[best])
            heights[best] = statistics.median(x.h for x in lines[best])
    for ln in lines:
        ln.sort(key=lambda b: b.x0)
    order = sorted(range(len(lines)), key=lambda k: centers[k])
    return [lines[k] for k in order]


def text_height(lines: list[list[OcrBox]]) -> float:
    """Chiều cao chữ 'thật', không bị viền đệm của khung làm phình: không vượt quá
    ~0,6 bước dòng (khoảng cách tâm hai dòng liền nhau)."""
    boxes = [b for ln in lines for b in ln]
    h = statistics.median(b.h for b in boxes) if boxes else 1.0
    cys = [statistics.median(b.cy for b in ln) for ln in lines]
    steps = [b - a for a, b in zip(cys, cys[1:]) if b - a > 0]
    if steps:
        h = min(h, 0.6 * statistics.median(steps))
    return max(1.0, h)


def _split_box(b: OcrBox) -> list[OcrBox]:
    """'4 8 12' → ba ô; 'A --' → hai ô. Không tách 'B, C' hay chữ thường (mô tả)."""
    toks = b.text.split(" ")
    if len(toks) < 2 or "," in b.text or ";" in b.text:
        return [b]
    if not all(_NUMLIKE.match(t) or _UPCODE.match(t) or _DASH_TOKEN.match(t) for t in toks):
        return [b]
    total = sum(len(t) for t in toks) + len(toks) - 1
    w = (b.x1 - b.x0) / max(1, total)
    out, pos = [], 0
    for t in toks:
        x0 = b.x0 + pos * w
        out.append(OcrBox(t, x0, b.y0, x0 + len(t) * w, b.y1, parent=b))
        pos += len(t) + 1
    return out


def _is_numeric(t: str) -> bool:
    return bool(_NUMLIKE.match(t))


def _is_data_line(cells: list[OcrBox]) -> bool:
    return (bool(cells) and bool(_CODE_CELL.match(cells[0].text))
            and any(_is_numeric(c.text) for c in cells[1:]))


def _is_header_line(cells: list[OcrBox]) -> bool:
    return sum(1 for c in cells if _role_of(c.text)) >= 2 or (
        len(cells) >= 2 and any(_role_of(c.text) in ("o", "m", "p", "pred") for c in cells))


def _is_prose(c: OcrBox) -> bool:
    return len(c.text) >= 20 and " " in c.text


# --------------------------------------------------------------------------- #
#  Khối văn bản / bảng
# --------------------------------------------------------------------------- #
def boxes_to_blocks(boxes: list[OcrBox]) -> list:
    boxes = [OcrBox(normalize_text(b.text), b.x0, b.y0, b.x1, b.y1) for b in boxes]
    boxes = [b for b in boxes if b.text]
    blocks: list = []
    for region in split_regions(boxes):
        blocks += _region_blocks(region)
    n = 0
    for b in blocks:
        if isinstance(b, TableBlock):
            n += 1
            b.parsed.index = n
    return blocks


# --------------------------------------------------------------------------- #
#  Tách vùng "bảng bên": bảng một bên, lời đề một bên, cùng chiều cao
# --------------------------------------------------------------------------- #
def _is_short(b: OcrBox) -> bool:
    return len(b.text) <= 4 or bool(re.fullmatch(r"[A-Z0-9, \-]{1,8}", b.text))


def split_regions(boxes: list[OcrBox]) -> list[list[OcrBox]]:
    """Chia trang thành các vùng đọc lần lượt — tách bố cục 'bảng bên'.

    Quét các cụm dòng liên tiếp; nếu trong cụm có một *khe dọc* gần như trống (cho phép
    vài ô rác do OCR đọc nhầm đường kẻ) mà một bên là chữ dài (lời đề) còn bên kia là
    ô ngắn (bảng: mã, số) thì tách cụm đó thành hai vùng: bên trái đọc trước, bên phải
    đọc sau — giống thứ tự khi đọc file Word. Khe giữa các cột của bảng không bị tách
    vì hai bên đều là ô ngắn; dòng chữ chạy hết bề ngang trang làm khe không còn trống.
    """
    if not boxes:
        return []
    lines = group_lines(boxes)
    h = text_height(lines)
    regions: list[list[OcrBox]] = []
    plain: list[OcrBox] = []
    s = 0
    while s < len(lines):
        best = None
        for e in range(s + 4, len(lines) + 1):
            cut = _find_gutter(lines[s:e], h)
            if cut is None:
                if best is not None:
                    break
                continue
            best = (e, cut)
        if best is None:
            plain += lines[s]
            s += 1
            continue
        e, (g0, g1) = best
        if plain:
            regions.append(plain)
            plain = []
        mid = (g0 + g1) / 2
        window = [b for ln in lines[s:e] for b in ln]
        regions.append([b for b in window if b.cx < mid])
        regions.append([b for b in window if b.cx >= mid])
        s = e
    if plain:
        regions.append(plain)
    return [r for r in regions if r]


def _find_gutter(lines: list[list[OcrBox]], h: float):
    """Khe dọc (x0, x1) tách cụm dòng thành 'chữ dài' | 'ô ngắn' (hoặc ngược lại), hoặc None."""
    boxes = [b for ln in lines for b in ln]
    x_lo, x_hi = min(b.x0 for b in boxes), max(b.x1 for b in boxes)
    step = max(2.0, h / 4)
    nbin = int((x_hi - x_lo) / step) + 1
    cover = [0] * nbin
    hard = [False] * nbin          # bị một dòng CHỮ DÀI cắt ngang → không thể là khe
    for ln in lines:
        hit = set()
        for b in ln:
            ks = range(int((b.x0 - x_lo) / step), min(nbin, int((b.x1 - x_lo) / step) + 1))
            hit.update(ks)
            if len(b.text) >= 15:
                for k in ks:
                    hard[k] = True
        for k in hit:
            cover[k] += 1
    allowed = max(1, int(0.12 * len(lines)))     # vài ô rác ngắn do OCR đọc nhầm đường kẻ
    # các khoảng bin liên tiếp có độ phủ thấp
    runs, start = [], None
    for k in range(nbin + 1):
        free = k < nbin and not hard[k] and cover[k] <= allowed
        if free and start is None:
            start = k
        elif not free and start is not None:
            runs.append((start, k))
            start = None
    for a, b in sorted(runs, key=lambda r: r[0] - r[1]):          # khe rộng nhất trước
        g0, g1 = x_lo + a * step, x_lo + b * step
        if g1 - g0 < 0.8 * h or a == 0 or b >= nbin:
            continue
        mid = (g0 + g1) / 2
        left = [x for x in boxes if x.cx < mid]
        right = [x for x in boxes if x.cx >= mid]
        rows_l = sum(1 for ln in lines if any(x.cx < mid for x in ln))
        rows_r = sum(1 for ln in lines if any(x.cx >= mid for x in ln))
        if rows_l < 3 or rows_r < 3:
            continue
        if (_prose_side(left) and _table_side(right)) or (_table_side(left) and _prose_side(right)):
            return (g0, g1)
    return None


def _prose_side(boxes: list[OcrBox]) -> bool:
    """Phần lớn ký tự nằm trong ô chữ dài VÀ ít ô ngắn (một cột số không phải lời đề)."""
    if not boxes:
        return False
    chars = sum(len(b.text) for b in boxes) or 1
    long_share = sum(len(b.text) for b in boxes if len(b.text) >= 15) / chars
    short_share = sum(map(_is_short, boxes)) / len(boxes)
    return long_share >= 0.6 and short_share <= 0.35


def _table_side(boxes: list[OcrBox]) -> bool:
    return bool(boxes) and sum(map(_is_short, boxes)) / len(boxes) >= 0.5


def _region_blocks(boxes: list[OcrBox]) -> list:
    lines = [[c for b in ln for c in _split_box(b)] for ln in group_lines(boxes)]
    kinds = ["data" if _is_data_line(ln) else "text" for ln in lines]
    # dòng bảng bị OCR đọc hỏng số (vd 'C a A') nằm giữa hai dòng dữ liệu → vẫn thuộc bảng
    for k in range(1, len(lines) - 1):
        if (kinds[k] == "text" and kinds[k - 1] == "data" and kinds[k + 1] == "data"
                and len(lines[k]) >= 2 and _CODE_CELL.match(lines[k][0].text)):
            kinds[k] = "data"

    blocks: list = []
    pending_text: list[str] = []          # dòng văn bản chờ nối
    table_no = 0
    i = 0
    while i < len(lines):
        if kinds[i] != "data":
            i += 1
            continue
        # một đoạn dòng dữ liệu liền nhau
        j = i
        while j < len(lines) and kinds[j] == "data":
            j += 1
        # dòng tiêu đề: tối đa 3 dòng text ngay phía trên, có chữ tiêu đề cột
        h = i
        while h > 0 and i - h < 3 and kinds[h - 1] == "text" and _is_header_line(lines[h - 1]):
            h -= 1
        kinds[h:i] = ["header"] * (i - h)
        kinds[i:j] = ["table%d" % table_no] * (j - i)
        for k in range(h, i):
            kinds[k] = "table%d" % table_no
        table_no += 1
        i = j

    k = 0
    while k < len(lines):
        if not kinds[k].startswith("table"):
            pending_text.append(" ".join(c.text for c in lines[k]))
            k += 1
            continue
        _flush_text(pending_text, blocks)
        tag = kinds[k]
        rows = []
        while k < len(lines) and kinds[k] == tag:
            rows.append(lines[k])
            k += 1
        table, side = _build_table(rows)
        if table is not None:
            blocks.append(TableBlock(table))
            _flush_text(side, blocks)
        else:   # không đọc được thành bảng → coi như văn bản
            for r in rows:
                pending_text.append(" ".join(c.text for c in r))
    _flush_text(pending_text, blocks)
    return blocks


def _build_table(rows: list[list[OcrBox]]):
    """Các dòng của một bảng → (ParsedTable | None, các dòng chữ 'bảng bên')."""
    side: list[str] = []
    clean_rows: list[list[OcrBox]] = []
    for r in rows:
        tab = [c for c in r if not _is_prose(c)]
        right = max((c.x1 for c in tab), default=float("-inf"))
        prose = [c for c in r if _is_prose(c) and c.x0 >= right - 1]
        tab = [c for c in r if c not in prose]
        if prose:
            side.append(" ".join(c.text for c in prose))
        clean_rows.append(tab)

    data_rows = [r for r in clean_rows if _is_data_line(r)]
    if not data_rows:
        return None, side
    anchors = _column_anchors(data_rows)
    # ô TIÊU ĐỀ trải qua nhiều cột (OCR gộp "Opt. (O) Normal (M) Pess. (P)") → chia theo từ
    clean_rows = [r if _is_data_line(r) else [w for c in r for w in _split_header(c, anchors)]
                  for r in clean_rows]

    grid: list[list[str]] = []
    for r in clean_rows:
        cells = [""] * len(anchors)
        for c, a in _assign(r, anchors):
            cells[a] = (cells[a] + " " + c.text).strip()
        grid.append(cells)
    return parse_activity_table(grid), side


def _column_anchors(data_rows: list[list[OcrBox]]) -> list[tuple[float, float]]:
    """Các cột của bảng dưới dạng khoảng [x0, x1], gom từ ô OCR NGUYÊN VẸN của mọi dòng
    dữ liệu: ô nào chồng lấn (hoặc sát) khoảng của cột thì thuộc cột đó. Ô tách từ ô
    dính không dùng để dựng cột vì vị trí của chúng chỉ là ước lượng."""
    whole = [c for r in data_rows for c in r if c.parent is None] or \
        [c for r in data_rows for c in r]
    gap = 0.25 * statistics.median(c.h for c in whole)
    cols: list[list[float]] = []
    for c in sorted(whole, key=lambda c: c.x0):
        if cols and c.x0 <= cols[-1][1] + gap:
            cols[-1][1] = max(cols[-1][1], c.x1)
        else:
            cols.append([c.x0, c.x1])
    # cột chỉ do ô dính đóng góp (không có ô nguyên vẹn nào) → thêm từ vị trí ước lượng
    for r in data_rows:
        for c in r:
            if c.parent is not None and not any(_overlap(c.parent, col) > 0 for col in cols):
                cols.append([c.x0, c.x1])
    return sorted((a, b) for a, b in cols)


def _split_header(c: OcrBox, cols) -> list[OcrBox]:
    """Ô tiêu đề chồng lên ≥ 2 cột → các từ, vị trí ước theo số ký tự (để xếp vào cột)."""
    covered = [col for col in cols
               if _overlap(c, col) > 0.3 * max(1.0, col[1] - col[0])]
    words = c.text.split(" ")
    if len(covered) < 2 or len(words) < 2:
        return [c]
    total = max(1, len(c.text))
    out, pos = [], 0
    for w in words:
        x0 = c.x0 + (c.x1 - c.x0) * pos / total
        x1 = c.x0 + (c.x1 - c.x0) * (pos + len(w)) / total
        out.append(OcrBox(w, x0, c.y0, x1, c.y1))
        pos += len(w) + 1
    return out


def _overlap(c: OcrBox, col) -> float:
    return min(c.x1, col[1]) - max(c.x0, col[0])


def _assign(row: list[OcrBox], cols):
    """(ô, chỉ số cột). Mẩu tách từ ô dính được rải lần lượt vào các cột nằm trong ô gốc."""
    out, done = [], set()
    for c in row:
        if c.parent is not None and id(c.parent) not in done:
            parts = [x for x in row if x.parent is c.parent]
            inside = [k for k, col in enumerate(cols) if _overlap(c.parent, col) > 0]
            if len(inside) == len(parts):
                out += list(zip(parts, inside))
            else:
                out += [(x, _nearest(x, cols)) for x in parts]
            done.add(id(c.parent))
        elif c.parent is None:
            out.append((c, _nearest(c, cols)))
    return out


def _nearest(c: OcrBox, cols) -> int:
    """Cột chồng lấn nhiều nhất; không chồng lấn cột nào thì cột có tâm gần nhất."""
    best = max(range(len(cols)), key=lambda k: _overlap(c, cols[k]))
    if _overlap(c, cols[best]) > 0:
        return best
    return min(range(len(cols)), key=lambda k: abs(c.cx - (cols[k][0] + cols[k][1]) / 2))


def _flush_text(lines: list[str], blocks: list):
    """Nối các dòng bị ngắt giữa câu rồi đổ thành đoạn văn."""
    merged: list[str] = []
    for t in lines:
        t = t.strip()
        if not t:
            continue
        starts_new = bool(HEADING_RE.match(t) or _LABEL_START.match(t))
        if merged and not starts_new and not re.search(r"[.:;?!]$", merged[-1]):
            merged[-1] = merged[-1] + " " + t
        else:
            merged.append(t)
    for t in merged:
        blocks.append(TextBlock(t, bool(_LABEL_START.match(t))))
    lines.clear()


def problems_from_boxes(boxes: list[OcrBox], source_name: str = ""):
    """Kết quả OCR một ảnh → list[core.problem.Problem]."""
    return problems_from_blocks(boxes_to_blocks(boxes), source_name)
