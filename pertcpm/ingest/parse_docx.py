# -*- coding: utf-8 -*-
"""Nạp đề từ file .docx — một hay NHIỀU bài trong cùng một file.

Hai lối vào:

* :func:`extract_problems` — đọc cả file, tách thành các bài (Câu 1, Câu 2, …),
  mỗi bài kèm lời đề, các ý yêu cầu, bảng công việc và tùy chọn đọc từ lời đề.
* :func:`extract` — kiểu cũ: lấy bảng công việc thứ N (giữ cho tương thích).

Những gì bộ đọc xử lý được (rút từ đề thật của môn QT&PT DAPM):

* Duyệt file **đúng thứ tự trong văn bản**: đoạn văn, bảng, cả nội dung trong
  **text box** (đề hay đặt lời Câu 2 trong text box cạnh bảng). Word lưu mỗi text
  box hai lần (bản mới + bản dự phòng cho Word cũ) — chỉ lấy một.
* Nhận diện cột theo **tiêu đề** (kể cả tiêu đề gộp 2 dòng): Mã / Trước / O / M / P
  / Thời gian / Mô tả, theo tiếng Việt lẫn tiếng Anh. Không có tiêu đề thì đoán
  theo nội dung. Cột trống (vd "Expected time" để học viên tự điền) bị bỏ qua.
* Bảng không phải bảng công việc (vd bảng tiêu đề trường) bị loại; nếu là bảng
  dàn trang thì đọc tiếp nội dung bên trong các ô.
* Gắn bảng vào câu: mỗi câu nhận một bảng; bảng gặp khi câu hiện tại đã có bảng
  thì để dành cho câu kế tiếp (trường hợp "bảng bên" nằm trước lời đề).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lxml import etree

from ..core.model import Activity, split_preds
from ..core.problem import Problem, options_from_text

_NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "v": "urn:schemas-microsoft-com:vml",
}
_W = "{%s}" % _NS["w"]

_CODE_RE = re.compile(r"^[A-Za-zĐđ]{1,4}\d{0,3}'?$")
_INT_RE = re.compile(r"^\d{1,3}$")
_NUM_RE = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_DASH = {"", "-", "--", "—", "–", "none", "n/a", "không", "khong", "x", "/"}

# Nhận cả chữ không dấu ("Cau 1", "Bai tap 2") vì OCR hay làm mất dấu tiếng Việt
HEADING_RE = re.compile(
    # 'ceu', 'cäu', 'c6u'… là 'câu' bị OCR đọc sai dấu
    r"^\s*(câu|cau|c[eäàáă6]u|bài\s*tập|bai\s*tap|bài|bai|question|exercise|problem)\s*(\d+)\s*"
    r"(?:\([^)]*\))?\s*[:.)\-–]?",
    re.IGNORECASE)
_NOISE_RE = re.compile(
    r"giáo\s*viên|ra\s*đề|duyệt\s*đề|trưởng\s*(?:bộ\s*môn|khoa)|ký\s*tên|kí\s*tên|"
    r"^\s*(?:pgs|gs|ts|ths)\b|^\s*-+\s*hết\s*-+|^\s*hết\s*$|^\s*nội\s*dung\s*$|"
    r"^\s*\(?\s*(?:cán\s*bộ|sinh\s*viên|học\s*viên)\s+không",
    re.IGNORECASE)
_LABEL_RE = re.compile(r"^\s*(?:[a-zđ]|\d{1,2}|[ivx]{1,4})\s*[).]\s", re.IGNORECASE)


# --------------------------------------------------------------------------- #
#  Đọc một bảng công việc
# --------------------------------------------------------------------------- #
@dataclass
class ParsedTable:
    index: int                        # thứ tự bảng công việc trong file (1-based)
    activities: list[Activity]
    roles: dict                        # cột -> vai trò, để báo lại cho người dùng
    warnings: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        kind = "O/M/P" if any(a.has_omp for a in self.activities) else "T cố định"
        codes = [a.code for a in self.activities]
        span = "%s…%s" % (codes[0], codes[-1]) if len(codes) > 1 else codes[0]
        return "Bảng %d (%d CV %s, %s)" % (self.index, len(codes), span, kind)


_ROLE_PATTERNS = [   # thứ tự quan trọng: kiểm tra 'trước' trước 'công việc', 'opt' trước 'time'…
    ("pred", r"predecess|preced|immediate|trước|truoc|phụ\s*thuộc|phu\s*thuoc|depend|"
             r"tr\w{1,2}c\b"),                     # OCR mất dấu: 'trudc', 'truec'…
    ("o", r"\bopt|optimis|lạc\s*quan|lac\s*quan|\(\s*o\s*\)|^o$|^a$|^to$|^t_?o$"),
    ("p", r"pess|bi\s*quan|\(\s*p\s*\)|^p$|^b$|^tp$|^t_?p$"),
    ("m", r"normal|most\s*likely|likely|khả\s*dĩ|kha\s*di|bình\s*thường|binh\s*thuong|"
          r"realistic|\(\s*m\s*\)|^m$|^tm$|^t_?m$"),
    ("te", r"expected|kỳ\s*vọng|ky\s*vong|\bte\b|t_e|trung\s*bình"),
    ("desc", r"desc|mô\s*tả|mo\s*ta|nội\s*dung|noi\s*dung|diễn\s*giải|dien\s*giai|"
             r"tên\s*công\s*việc|ten\s*cong\s*viec|name"),
    ("code", r"activit|công\s*việc|cong\s*viec|\bc\wng\s*vi\w{1,2}\b|^cv$|^mã|^ma\b|task|hoạt\s*động|hoat\s*dong|"
             r"ký\s*hiệu|kí\s*hiệu|ky\s*hieu|^id$"),
    ("dur", r"thời\s*gian|thoi\s*gian|\bth\w{1,2}\s*gian|duration|time|ngày|ngay|tuần|tuan|days?|weeks?|^t$|^d$"),
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace(" ", " ")).strip()


def _num(s: str):
    t = _norm(s).replace(",", ".")
    return float(t) if _NUM_RE.match(t) else None


def _role_of(header: str):
    h = _norm(header).lower()
    if not h:
        return None
    for role, pat in _ROLE_PATTERNS:
        if re.search(pat, h, re.IGNORECASE):
            return role
    return None


def _is_pred_like(v: str, codes: set) -> bool:
    t = _norm(v)
    if t.lower() in _DASH:
        return True
    parts = split_preds(t)
    return bool(parts) and all(p in codes or _CODE_RE.match(p) for p in parts)


def parse_activity_table(rows: list[list[str]], index: int = 0) -> ParsedTable | None:
    """Đọc bảng (danh sách hàng, mỗi hàng là list chữ trong ô). None nếu không phải bảng công việc."""
    rows = [[_norm(c) for c in r] for r in rows if any(_norm(c) for c in r)]
    if len(rows) < 2:
        return None
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]

    def is_data(r):
        return (any(_CODE_RE.match(c) or _INT_RE.match(c) for c in r[:2])
                and any(_num(c) is not None for c in r[1:]))

    first = next((i for i, r in enumerate(rows) if is_data(r)), None)
    if first is None or first > 4:
        return None
    header_rows, data = rows[:first], rows[first:]

    # -- vai trò cột theo tiêu đề (gộp các dòng tiêu đề, bỏ phần lặp do ô gộp)
    roles: dict[int, str] = {}
    for c in range(ncol):
        parts = []
        for hr in header_rows:
            if hr[c] and hr[c] not in parts:
                parts.append(hr[c])
        # thử từ dòng tiêu đề dưới cùng (chi tiết nhất) lên trên
        role = None
        for part in reversed(parts):
            role = _role_of(part)
            if role:
                break
        if role is None and parts:
            role = _role_of(" ".join(parts))
        if role and role not in roles.values():
            roles[c] = role
        elif role == "code" and "desc" not in roles.values():
            roles[c] = "desc"

    # -- cột mã
    code_col = next((c for c, r in roles.items() if r == "code"), None)
    if code_col is None:
        for c in range(min(2, ncol)):
            vals = [r[c] for r in data if r[c]]
            if vals and all(_CODE_RE.match(v) for v in vals):
                code_col = c
                roles[c] = "code"
                break
    if code_col is None:
        return None
    numeric_codes = all(_INT_RE.match(r[code_col]) for r in data if r[code_col])
    code_ok = (lambda v: bool(_INT_RE.match(v))) if numeric_codes else (lambda v: bool(_CODE_RE.match(v)))
    data = [r for r in data if r[code_col] and code_ok(r[code_col])]
    if not data:
        return None
    codes = {r[code_col] for r in data}

    # -- không có tiêu đề rõ ràng: đoán theo nội dung
    def mostly_numeric(c):
        # OCR có thể đọc hỏng vài ô số ('8' → 'a') → chấp nhận nếu ≥ 2/3 ô là số
        vals = [r[c] for r in data if r[c]]
        good = sum(1 for v in vals if _num(v) is not None)
        return bool(vals) and good >= max(1, 2 * len(vals) / 3) and \
            all(_num(v) is not None or len(v) <= 2 for v in vals)

    have = set(roles.values())
    if "pred" not in have:
        # cột 'công việc trước' thường chỉ có '-' và mã → đoán được kể cả khi đã có tiêu đề thời gian
        for c in range(ncol):
            if c in roles:
                continue
            vals = [r[c] for r in data]
            if (all(_is_pred_like(v, codes) for v in vals)
                    and any(v and _num(v) is None for v in vals)):
                roles[c] = "pred"
                have.add("pred")
                break
    if not ({"o", "m", "p"} <= have or "dur" in have or "te" in have):
        free = [c for c in range(ncol) if c not in roles]
        numeric = [c for c in free
                   if mostly_numeric(c)
                   and not (numeric_codes and "pred" not in have
                            and all(_is_pred_like(r[c], codes) for r in data))]
        if "pred" not in have:
            for c in free:
                if c in numeric:
                    continue
                vals = [r[c] for r in data]
                if all(_is_pred_like(v, codes) for v in vals):
                    roles[c] = "pred"
                    break
        numeric = [c for c in numeric if c not in roles]
        if len(numeric) >= 3:
            for c, role in zip(numeric[:3], ("o", "m", "p")):
                roles[c] = role
        elif len(numeric) == 1:
            roles[numeric[0]] = "dur"
        else:
            return None
        have = set(roles.values())

    col = {r: c for c, r in roles.items()}
    # cột 'te' chỉ dùng làm thời gian khi không có O/M/P lẫn cột thời gian, và phải có số
    use_te = ("dur" not in col and not {"o", "m", "p"} <= set(col) and "te" in col
              and any(_num(r[col["te"]]) is not None for r in data))

    warnings: list[str] = []
    acts: list[Activity] = []
    for r in data:
        get = (lambda role: r[col[role]] if role in col else "")
        o, m, p = _num(get("o")), _num(get("m")), _num(get("p"))
        dur = _num(get("dur")) if "dur" in col else (_num(get("te")) if use_te else None)
        if None in (o, m, p):
            if {"o", "m", "p"} <= set(col) and any(v is not None for v in (o, m, p)):
                warnings.append("Công việc %s thiếu một trong ba mốc O/M/P." % r[code_col])
            o = m = p = None
        if o is None and dur is None:
            # giữ dòng (ô thời gian để trống) để người dùng điền tay — bỏ đi sẽ làm
            # hỏng quan hệ 'công việc trước' của các dòng khác
            warnings.append("Công việc %s chưa đọc được thời gian — điền tay vào lưới trước khi giải."
                            % r[code_col])
        acts.append(Activity(code=r[code_col], desc=get("desc"), preds=get("pred"),
                             o=o, m=m, p=p, fixed_duration=None if o is not None else dur))

    if not acts or all(a.o is None and a.fixed_duration is None for a in acts):
        return None
    renamed = _fix_ocr_codes(acts)
    for old, new in renamed.items():
        warnings = [re.sub(r"\b%s\b" % re.escape(old), new, w) for w in warnings]
    known = {a.code for a in acts}
    for a in acts:
        bad = [x for x in a.preds if x not in known]
        if bad:
            warnings.append("Công việc %s có công việc trước không có trong bảng: %s."
                            % (a.code, ", ".join(bad)))
    return ParsedTable(index=index, activities=acts,
                       roles={c: roles[c] for c in sorted(roles)}, warnings=warnings)


def _fix_ocr_codes(acts: list[Activity]) -> dict:
    """Sửa lỗi OCR hay gặp ở cột mã / cột 'trước' khi đề dùng mã một chữ cái:
    'c' → 'C'; 'FE' → 'F' (chữ thứ hai là rác); 'GH' → ['G', 'H'] (mất dấu phẩy).
    Trả về {mã cũ: mã mới}."""
    renamed: dict = {}
    singles = [a for a in acts if re.fullmatch(r"[A-Za-zĐđ]", a.code)]
    if len(singles) < 0.7 * len(acts):
        return renamed
    used = {a.code.upper() for a in singles}
    for a in acts:
        old = a.code
        if re.fullmatch(r"[a-zđ]", a.code):
            a.code = a.code.upper()
        elif re.fullmatch(r"[A-Za-zĐđ]{2}", a.code) and a.code[0].upper() not in used:
            a.code = a.code[0].upper()
            used.add(a.code)
        if a.code != old:
            renamed[old] = a.code
    known = {a.code for a in acts}
    for a in acts:
        fixed = []
        for p in a.preds:
            q = p.upper() if re.fullmatch(r"[a-zđ]", p) else p
            if q not in known and re.fullmatch(r"[A-ZĐ]{2,4}", q) and all(ch in known for ch in q):
                fixed += list(q)
            else:
                fixed.append(q)
        a.preds = fixed
    return renamed


# --------------------------------------------------------------------------- #
#  Duyệt file theo thứ tự văn bản
# --------------------------------------------------------------------------- #
@dataclass
class _Text:
    text: str
    numbered: bool = False


@dataclass
class _Table:
    parsed: ParsedTable


# Tên công khai để module khác (OCR) tạo khối
TextBlock = _Text
TableBlock = _Table


def _xp(el, expr, **variables):
    return etree._Element.xpath(el, expr, namespaces=_NS, **variables)


def _para_text(p) -> str:
    """Chữ của một đoạn, KHÔNG gồm chữ trong text box neo bên trong đoạn đó.

    Đoạn có thể tự nằm trong một text box, nên so số text box bao quanh từng
    chữ với số text box bao quanh chính đoạn văn (biến $n).
    """
    n = int(_xp(p, "count(ancestor::w:txbxContent)"))
    out = []
    for node in _xp(p, ".//w:t[count(ancestor::w:txbxContent) = $n] | "
                       ".//w:tab[count(ancestor::w:txbxContent) = $n] | "
                       ".//w:br[count(ancestor::w:txbxContent) = $n]", n=n):
        tag = node.tag
        if tag == _W + "t":
            out.append(node.text or "")
        elif tag == _W + "tab":
            out.append("\t")
        else:
            out.append("\n")
    return "".join(out)


def _table_rows(tbl) -> list[list[str]]:
    """Các hàng của bảng; ô gộp ngang (gridSpan) được lặp lại như python-docx."""
    rows = []
    for tr in _xp(tbl, "./w:tr"):
        cells = []
        for tc in _xp(tr, "./w:tc | ./w:sdt/w:sdtContent/w:tc"):
            text = "\n".join(_para_text(p) for p in _xp(tc, "./w:p"))
            span = _xp(tc, "./w:tcPr/w:gridSpan/@w:val")
            cells += [text] * (int(span[0]) if span else 1)
        rows.append(cells)
    return rows


class _Walker:
    def __init__(self):
        self.blocks: list = []
        self.n_tables = 0

    def container(self, el):
        for child in el:
            tag = child.tag
            if tag == _W + "p":
                self.paragraph(child)
            elif tag == _W + "tbl":
                self.table(child)
            elif tag == _W + "sdt":
                for content in _xp(child, "./w:sdtContent"):
                    self.container(content)

    def paragraph(self, p):
        text = _para_text(p)
        numbered = bool(_xp(p, "./w:pPr/w:numPr"))
        for line in text.split("\n"):
            if line.strip():
                self.blocks.append(_Text(line.strip(), numbered))
        # text box neo trong đoạn này: chỉ lấy bản chính (bỏ mc:Fallback) và chỉ
        # cấp gần nhất — text box lồng sâu hơn sẽ được duyệt khi vào text box ngoài
        n = int(_xp(p, "count(ancestor::w:txbxContent)"))
        for tb in _xp(p, ".//w:txbxContent[not(ancestor::mc:Fallback)]"
                         "[count(ancestor::w:txbxContent) = $n]", n=n):
            self.container(tb)

    def table(self, tbl):
        parsed = parse_activity_table(_table_rows(tbl))
        if parsed is not None:
            self.n_tables += 1
            parsed.index = self.n_tables
            self.blocks.append(_Table(parsed))
            # text box neo trong ô của bảng (lời đề "bảng bên" hay nằm ở đây)
            n = int(_xp(tbl, "count(ancestor::w:txbxContent)"))
            for tb in _xp(tbl, ".//w:txbxContent[not(ancestor::mc:Fallback)]"
                               "[count(ancestor::w:txbxContent) = $n]", n=n):
                self.container(tb)
            return
        # bảng dàn trang / tiêu đề: đọc nội dung bên trong từng ô
        for tc in _xp(tbl, "./w:tr/w:tc"):
            self.container(tc)


def _walk(path: str):
    import docx

    doc = docx.Document(path)
    w = _Walker()
    w.container(doc.element.body)
    return w.blocks, doc


# --------------------------------------------------------------------------- #
#  Tách bài
# --------------------------------------------------------------------------- #
@dataclass
class DocxImport:
    problems: list[Problem]
    tables: list[ParsedTable]          # mọi bảng công việc tìm được (để đổi bảng cho câu)
    image_count: int = 0

    @property
    def has_activity_tables(self) -> bool:
        return bool(self.tables)


@dataclass
class _Segment:
    title: str
    lines: list[_Text] = field(default_factory=list)
    table: ParsedTable | None = None


def extract_problems(path: str) -> DocxImport:
    blocks, doc = _walk(path)
    tables = [b.parsed for b in blocks if isinstance(b, _Table)]
    n_img = len(_image_rids(doc))
    problems = problems_from_blocks(blocks, _basename(path))
    return DocxImport(problems=problems, tables=tables, image_count=n_img)


def problems_from_blocks(blocks: list, source_name: str = "") -> list[Problem]:
    """Dãy khối theo thứ tự văn bản (TextBlock / TableBlock) → các bài.

    Dùng chung cho .docx và cho kết quả OCR ảnh (:mod:`pertcpm.ingest.ocr_layout`).
    """
    has_heading = any(isinstance(b, _Text) and HEADING_RE.match(b.text) for b in blocks)
    segments = _segments_by_heading(blocks) if has_heading else _segments_by_table(blocks)
    problems = [_to_problem(s) for s in segments]
    if source_name:
        for p in problems:
            if p.source:
                p.source = "%s trong %s" % (p.source, source_name)
    return problems


def _segments_by_heading(blocks) -> list[_Segment]:
    segs: list[_Segment] = []
    pending: list[ParsedTable] = []     # bảng chưa có câu nhận
    cur: _Segment | None = None
    for b in blocks:
        if isinstance(b, _Text):
            m = HEADING_RE.match(b.text)
            if m:
                cur = _Segment(title="%s %s" % (_cap(m.group(1)), m.group(2)))
                segs.append(cur)
                cur.lines.append(b)
                if pending:
                    cur.table = pending.pop(0)
            elif cur is not None:
                cur.lines.append(b)
        else:
            if cur is not None and cur.table is None:
                cur.table = b.parsed
            else:
                pending.append(b.parsed)
    # bảng còn thừa: gắn cho câu chưa có bảng (theo thứ tự), còn nữa thì thành bài riêng
    for s in segs:
        if s.table is None and pending:
            s.table = pending.pop(0)
    for t in pending:
        segs.append(_Segment(title="Bảng %d" % t.index, table=t))
    return segs


def _segments_by_table(blocks) -> list[_Segment]:
    segs: list[_Segment] = []
    lines: list[_Text] = []
    for b in blocks:
        if isinstance(b, _Text):
            lines.append(b)
        else:
            segs.append(_Segment(title="Bài %d" % (len(segs) + 1), lines=lines, table=b.parsed))
            lines = []
    if segs and lines:            # chữ sau bảng cuối (thường là yêu cầu) thuộc bài cuối
        segs[-1].lines += lines
    return segs


def _to_problem(seg: _Segment) -> Problem:
    lines = [ln for ln in seg.lines if not _NOISE_RE.search(ln.text)]
    statement = lines[0].text if lines else ""
    reqs: list[str] = []
    k = 0
    for ln in lines[1:]:
        t = ln.text
        if ln.numbered and not _LABEL_RE.match(t):
            t = "%s) %s" % ("abcdefghijklmnopqrstuvwxyz"[k % 26], t)
            k += 1
        reqs.append(t)
    full_text = "\n".join(ln.text for ln in lines)
    p = Problem(
        title=seg.title,
        statement=statement,
        requirements=reqs,
        activities=list(seg.table.activities) if seg.table else [],
        options=options_from_text(full_text),
        source=("bảng %d" % seg.table.index) if seg.table else "",
        warnings=list(seg.table.warnings) if seg.table else [],
    )
    if seg.table is None:
        p.warnings.append("Không tìm thấy bảng công việc cho %s." % seg.title)
    return p


def _cap(word: str) -> str:
    w = _norm(word).lower()
    w = re.sub(r"\s+", " ", w)
    if re.fullmatch(r"c[eäàáă6]u", w):
        w = "câu"
    return {"câu": "Câu", "cau": "Câu", "bài": "Bài", "bai": "Bài", "bài tập": "Bài tập",
            "bai tap": "Bài tập", "question": "Question", "exercise": "Exercise",
            "problem": "Problem"}.get(w, w.capitalize())


def _basename(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


# --------------------------------------------------------------------------- #
#  Ảnh nhúng (đề scan dán vào Word) — để gửi cho Claude đọc
# --------------------------------------------------------------------------- #
def _image_rids(doc) -> list[str]:
    seen, out = set(), []
    for rid in _xp(doc.element.body, ".//a:blip/@r:embed[not(ancestor::mc:Fallback)] | "
                                     ".//v:imagedata/@r:id[not(ancestor::mc:Fallback)]"):
        if rid not in seen:
            seen.add(rid)
            out.append(rid)
    return out


def extract_images(path: str) -> list[tuple[bytes, str]]:
    """Các ảnh trong thân văn bản, theo thứ tự xuất hiện: [(bytes, media_type)]."""
    import docx

    doc = docx.Document(path)
    out = []
    for rid in _image_rids(doc):
        try:
            part = doc.part.related_parts[rid]
        except KeyError:
            continue
        ct = getattr(part, "content_type", "") or ""
        if ct in ("image/png", "image/jpeg", "image/gif", "image/webp"):
            out.append((part.blob, ct))
    return out


# --------------------------------------------------------------------------- #
#  API cũ — giữ cho tương thích
# --------------------------------------------------------------------------- #
def list_tables(path: str) -> list[int]:
    """Chỉ số 1-based của các BẢNG CÔNG VIỆC đọc được (bảng khác đã bị loại)."""
    blocks, _ = _walk(path)
    return [b.parsed.index for b in blocks if isinstance(b, _Table)]


def extract(path: str, table_index_1based: int = 1) -> list[Activity]:
    blocks, _ = _walk(path)
    tables = [b.parsed for b in blocks if isinstance(b, _Table)]
    if not tables:
        raise ValueError("Không tìm thấy bảng công việc nào trong file .docx "
                         "(cần có cột mã công việc và cột thời gian hoặc O/M/P).")
    idx = table_index_1based - 1
    if not (0 <= idx < len(tables)):
        raise ValueError("Không có bảng công việc thứ %d (file có %d bảng công việc)."
                         % (table_index_1based, len(tables)))
    return list(tables[idx].activities)
