# -*- coding: utf-8 -*-
"""Cầu nối tùy chọn tới Claude — HAI đường, ưu tiên đường KHÔNG tốn credit API.

Chỉ dùng cho HAI việc:
  1. Đọc đề từ ẢNH chụp — một bảng (:func:`extract_table_from_image`) hoặc
     NHIỀU bài trong cùng một ảnh (:func:`extract_problems_from_image`).
  2. "Giải thích sâu hơn" — diễn giải lại lời giải bằng văn xuôi (:func:`deepen_explanation`).

Toàn bộ SỐ LIỆU vẫn do script tính; mô hình không được sửa số, chỉ trình bày.

──────────────────────────────────────────────────────────────────────────────
HAI BACKEND

  "cli"  — gọi **Claude Code CLI** (`claude -p`) đã cài sẵn trên máy.
           Dùng chính phiên đăng nhập / gói thuê bao Claude Code của bạn,
           **KHÔNG cần ANTHROPIC_API_KEY, không trừ credit Console API**.
           Yêu cầu: máy có `claude` trên PATH và đã đăng nhập.

  "api"   — gọi Anthropic Console API bằng thư viện `anthropic` + API key.
           Tính tiền theo lượng dùng, cần nạp credit ở console.anthropic.com.

  "auto"  (mặc định) — có CLI thì dùng CLI, không thì mới dùng API key.

Đổi lựa chọn ở hộp thoại **Cài đặt** (lưu vào ``config.local.json``, khoá
``backend``). API key: ưu tiên biến môi trường ``ANTHROPIC_API_KEY``, sau đó
``config.local.json`` → ``anthropic_api_key``.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MODEL = "claude-sonnet-5"


def _config_path() -> Path:
    """Nơi lưu config.local.json.

    Khi chạy từ mã nguồn: gốc dự án. Khi đã đóng gói .exe (PyInstaller --onefile):
    ``__file__`` nằm trong thư mục giải nén TẠM (_MEIxxxx) — bị xoá lúc thoát, nên
    phải lưu CẠNH FILE .EXE; nếu chỗ đó không ghi được (vd cài trong Program Files)
    thì lùi về %APPDATA%\\PERT-CPM-Solver\\.
    """
    if getattr(sys, "frozen", False):
        beside_exe = Path(sys.executable).resolve().parent / "config.local.json"
        try:
            beside_exe.parent.mkdir(parents=True, exist_ok=True)
            probe = beside_exe.parent / ".pertcpm_write_test"
            probe.write_text("", encoding="utf-8")
            probe.unlink()
            return beside_exe
        except Exception:
            base = Path(os.environ.get("APPDATA") or Path.home()) / "PERT-CPM-Solver"
            base.mkdir(parents=True, exist_ok=True)
            return base / "config.local.json"
    return Path(__file__).resolve().parents[2] / "config.local.json"


_CONFIG_PATH = _config_path()

BACKEND_AUTO = "auto"
BACKEND_CLI = "cli"
BACKEND_API = "api"
BACKEND_LABELS = {
    BACKEND_AUTO: "Tự động (ưu tiên Claude Code CLI — không tốn credit)",
    BACKEND_CLI: "Claude Code CLI (dùng gói thuê bao, không cần API key)",
    BACKEND_API: "Anthropic API key (tính tiền theo credit)",
}

_CLI_TIMEOUT = 240  # giây

# Cách đọc đề từ ẢNH: OCR offline (mặc định, miễn phí) hoặc nhờ Claude
READER_OCR = "ocr"
READER_CLAUDE = "claude"
READER_LABELS = {
    READER_OCR: "OCR offline — miễn phí, không cần Internet hay key (khuyên dùng)",
    READER_CLAUDE: "Claude (cần Claude Code CLI hoặc API key) — đọc cả đề viết tay / ảnh xấu",
}


# --------------------------------------------------------------------------- #
#  Cấu hình
# --------------------------------------------------------------------------- #
def load_config() -> dict:
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_config(cfg: dict) -> None:
    _CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def save_api_key(key: str) -> None:
    cfg = load_config()
    cfg["anthropic_api_key"] = key.strip()
    _save_config(cfg)


def get_backend() -> str:
    b = str(load_config().get("backend", BACKEND_AUTO)).strip().lower()
    return b if b in (BACKEND_AUTO, BACKEND_CLI, BACKEND_API) else BACKEND_AUTO


def save_backend(backend: str) -> None:
    cfg = load_config()
    cfg["backend"] = backend if backend in (BACKEND_AUTO, BACKEND_CLI, BACKEND_API) else BACKEND_AUTO
    _save_config(cfg)


def get_image_reader() -> str:
    r = str(load_config().get("image_reader", READER_OCR)).strip().lower()
    return r if r in (READER_OCR, READER_CLAUDE) else READER_OCR


def save_image_reader(reader: str) -> None:
    cfg = load_config()
    cfg["image_reader"] = reader if reader in (READER_OCR, READER_CLAUDE) else READER_OCR
    _save_config(cfg)


def get_api_key() -> str | None:
    return os.environ.get("ANTHROPIC_API_KEY") or load_config().get("anthropic_api_key") or None


def api_key_present() -> bool:
    return bool(get_api_key())


def sdk_present() -> bool:
    try:
        import anthropic  # noqa: F401
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- #
#  Backend 1 — Claude Code CLI (không tốn credit API)
# --------------------------------------------------------------------------- #
def cli_path() -> str | None:
    """Đường dẫn tới `claude` (Claude Code CLI), hoặc None nếu không có."""
    p = shutil.which("claude")
    if p:
        return p
    for c in (Path.home() / ".local" / "bin" / "claude.exe",
              Path.home() / ".local" / "bin" / "claude",
              Path.home() / ".claude" / "local" / "claude"):
        if c.exists():
            return str(c)
    return None


def cli_available() -> bool:
    return cli_path() is not None


def _no_window_flags() -> int:
    """Không cho cửa sổ console nháy lên khi chạy từ GUI/.exe trên Windows."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def _run_cli(prompt: str, *, cwd: str | None = None, allow_read: bool = False,
             timeout: int = _CLI_TIMEOUT) -> str:
    exe = cli_path()
    if not exe:
        raise RuntimeError("Không tìm thấy Claude Code CLI (`claude`) trên máy.")
    cmd = [exe, "-p", "--output-format", "text"]
    if allow_read:
        cmd += ["--allowedTools", "Read"]
    # Bỏ ANTHROPIC_API_KEY khỏi môi trường của CLI: nếu biến này có mặt, Claude Code
    # dùng key (tính credit, có thể đã hết) THAY cho phiên đăng nhập claude.ai — đúng
    # điều backend CLI muốn tránh.
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    try:
        # Prompt truyền qua STDIN để không vướng giới hạn độ dài dòng lệnh Windows.
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           cwd=cwd, env=env, creationflags=_no_window_flags())
    except subprocess.TimeoutExpired:
        raise RuntimeError("Claude Code CLI chạy quá %d giây — đã dừng." % timeout) from None
    if r.returncode != 0:
        tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip()[-600:]
        hint = ""
        if "settings.json" in tail:
            hint = ("\n\nGợi ý: file cấu hình Claude Code (~\\.claude\\settings.json) có quy tắc "
                    "quyền không hợp lệ — sửa theo thông báo trên, hoặc chuyển Cài đặt → "
                    "“Đọc đề từ ảnh” sang OCR offline.")
        raise RuntimeError("Claude Code CLI trả về mã lỗi %s.\n%s%s" % (r.returncode, tail, hint))
    out = (r.stdout or "").strip()
    if not out:
        raise RuntimeError("Claude Code CLI không trả về nội dung nào.")
    return out


# --------------------------------------------------------------------------- #
#  Chọn backend
# --------------------------------------------------------------------------- #
def resolve_backend(pref: str | None = None) -> tuple[str | None, str]:
    """(backend sẽ dùng | None, lý do/mô tả để hiện lên UI).

    ``pref`` = None thì lấy lựa chọn đã lưu; truyền vào để XEM TRƯỚC một lựa
    chọn khác mà không phải ghi config (hộp thoại Cài đặt dùng kiểu này)."""
    pref = pref or get_backend()
    cli_ok = cli_available()
    api_ok = sdk_present() and api_key_present()

    if pref == BACKEND_CLI:
        if cli_ok:
            return BACKEND_CLI, "Dùng Claude Code CLI (không tốn credit API)."
        return None, "Đã chọn Claude Code CLI nhưng không tìm thấy lệnh `claude` trên máy."

    if pref == BACKEND_API:
        if api_ok:
            return BACKEND_API, "Dùng Anthropic API key (tính theo credit)."
        if not sdk_present():
            return None, "Chưa cài thư viện 'anthropic' (pip install anthropic)."
        return None, "Chưa có ANTHROPIC_API_KEY (đặt biến môi trường hoặc mở Cài đặt)."

    # auto
    if cli_ok:
        return BACKEND_CLI, "Dùng Claude Code CLI (không tốn credit API)."
    if api_ok:
        return BACKEND_API, "Không thấy Claude Code CLI — dùng Anthropic API key."
    return None, ("Chưa có Claude Code CLI, cũng chưa có ANTHROPIC_API_KEY. "
                  "Cài Claude Code rồi đăng nhập, hoặc nhập API key trong Cài đặt.")


def ready(pref: str | None = None) -> tuple[bool, str]:
    backend, why = resolve_backend(pref)
    return backend is not None, why


def _client():
    import anthropic

    return anthropic.Anthropic(api_key=get_api_key())


def _api_error(e: Exception) -> RuntimeError:
    """Dịch lỗi hay gặp của Console API sang thông báo dễ hiểu."""
    msg = str(e)
    if "credit balance is too low" in msg:
        return RuntimeError(
            "Tài khoản Anthropic Console đã hết credit.\n\n"
            "• Nạp tiền tại console.anthropic.com → Billing → Purchase credits, HOẶC\n"
            "• Vào Cài đặt và chọn backend “Claude Code CLI” để dùng gói thuê bao "
            "Claude Code (không tốn credit API)."
        )
    if "authentication_error" in msg or "invalid x-api-key" in msg:
        return RuntimeError("API key không hợp lệ hoặc đã bị thu hồi. Kiểm tra lại trong Cài đặt.")
    return RuntimeError(msg)


# --------------------------------------------------------------------------- #
#  1. Đọc bảng từ ảnh
# --------------------------------------------------------------------------- #
_IMG_PROMPT = (
    "Đây là ảnh chụp một đề bài lập lịch dự án. Hãy trích BẢNG CÔNG VIỆC thành JSON "
    "thuần (không giải thích, không markdown fence). MỘT MẢNG các object, mỗi object:\n"
    '  {"code": "A", "desc": "...", "preds": ["B","C"], "o": 3, "m": 5, "p": 13}\n'
    "Quy tắc:\n"
    "- 'preds' là danh sách MÃ công việc trước; không có thì để [].\n"
    "- Nếu đề cho ba mốc O (lạc quan) / M (khả dĩ nhất) / P (bi quan) thì điền o,m,p.\n"
    "- Nếu đề chỉ cho MỘT cột thời gian thì bỏ o,m,p và dùng \"fixed_duration\": <số>.\n"
    "- Giữ nguyên số liệu trong ảnh, không tự tính TE.\n"
    "Chỉ in JSON, bắt đầu bằng '[' và kết thúc bằng ']'."
)


def extract_table_from_image(image_bytes: bytes, media_type: str = "image/png"):
    """Trả về list[Activity]. Ném RuntimeError nếu chưa sẵn sàng / gọi lỗi."""
    backend, why = resolve_backend()
    if backend is None:
        raise RuntimeError(why)
    from ..core.model import activities_from_records

    if backend == BACKEND_CLI:
        text = _image_via_cli(image_bytes, media_type)
    else:
        text = _image_via_api(image_bytes, media_type)
    return activities_from_records(_parse_records(text))


_IMG_PROBLEMS_PROMPT = (
    "Đây là ảnh chụp đề bài lập lịch dự án (PERT / CPM / Gantt). Ảnh có thể chứa "
    "MỘT HOẶC NHIỀU bài (Câu 1, Câu 2, …), mỗi bài có một bảng công việc riêng.\n"
    "Hãy trả về JSON thuần (không giải thích, không markdown fence) dạng:\n"
    '{"problems": [\n'
    '  {"title": "Câu 1",\n'
    '   "statement": "lời dẫn của bài, chép nguyên văn",\n'
    '   "requirements": ["a) ...", "b) ..."],\n'
    '   "activities": [{"code": "A", "desc": "", "preds": ["B","C"], "o": 3, "m": 5, "p": 13}]}\n'
    "]}\n"
    "Quy tắc:\n"
    "- Mỗi bài một phần tử, đúng thứ tự xuất hiện trong ảnh; không có tiêu đề thì đặt "
    "'Bài 1', 'Bài 2', …\n"
    "- 'preds' là danh sách MÃ công việc trước; không có (dấu '-' hoặc trống) thì [].\n"
    "- Đề cho ba mốc O / M / P thì điền o, m, p. Đề chỉ cho MỘT cột thời gian thì bỏ "
    "o, m, p và dùng \"fixed_duration\": <số>. Đọc đúng cột theo TIÊU ĐỀ cột, không "
    "theo vị trí.\n"
    "- Cột 'Expected time'/TE để trống thì bỏ qua. Giữ nguyên số liệu, KHÔNG tự tính.\n"
    "- 'requirements' là các ý hỏi (a, b, c…) chép nguyên văn; không có thì [].\n"
    "Chỉ in JSON, bắt đầu bằng '{' và kết thúc bằng '}'."
)


def extract_problems_from_image(image_bytes: bytes, media_type: str = "image/png"):
    """Đọc MỌI bài trong ảnh. Trả về list[core.problem.Problem]."""
    backend, why = resolve_backend()
    if backend is None:
        raise RuntimeError(why)
    from ..core.problem import options_from_text, problems_from_json

    if backend == BACKEND_CLI:
        text = _image_via_cli(image_bytes, media_type, _IMG_PROBLEMS_PROMPT)
    else:
        text = _image_via_api(image_bytes, media_type, _IMG_PROBLEMS_PROMPT, max_tokens=4000)
    data = _parse_json_loose(text)
    problems = problems_from_json(data)
    for p in problems:
        if not p.options:
            p.options = options_from_text("\n".join([p.statement] + p.requirements))
        if not p.activities:
            p.warnings.append("Claude không đọc được bảng công việc cho %s." % p.title)
    return problems


def _parse_json_loose(text: str):
    """JSON object/array; nếu hỏng thì thử kiểu mỗi dòng một object như _parse_records."""
    s = _strip_fence(text)
    try:
        return json.loads(s)
    except Exception:
        return _parse_records(text)


def _image_via_cli(image_bytes: bytes, media_type: str, prompt_text: str = _IMG_PROMPT) -> str:
    ext = {"image/png": ".png", "image/jpeg": ".jpg",
           "image/webp": ".webp", "image/gif": ".gif"}.get(media_type, ".png")
    # Ảnh đặt trong một thư mục tạm RIÊNG và chạy CLI với cwd = thư mục đó,
    # để công cụ Read chắc chắn được phép đọc file.
    tmpdir = tempfile.mkdtemp(prefix="pertcpm_img_")
    try:
        name = "de" + ext
        Path(tmpdir, name).write_bytes(image_bytes)
        prompt = "Đọc file ảnh `%s` trong thư mục hiện tại.\n\n%s" % (name, prompt_text)
        return _run_cli(prompt, cwd=tmpdir, allow_read=True)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _image_via_api(image_bytes: bytes, media_type: str, prompt_text: str = _IMG_PROMPT,
                   max_tokens: int = 2000) -> str:
    try:
        msg = _client().messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {
                        "type": "base64", "media_type": media_type,
                        "data": base64.standard_b64encode(image_bytes).decode("ascii")}},
                    {"type": "text", "text": prompt_text},
                ],
            }],
        )
    except Exception as e:
        raise _api_error(e) from None
    return "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")


def _parse_records(text: str):
    """Chấp nhận cả mảng JSON lẫn kiểu mỗi dòng một object (CLI đôi khi trả vậy)."""
    s = _strip_fence(text)
    try:
        data = json.loads(s)
    except Exception:
        rows = []
        for line in s.splitlines():
            line = line.strip().rstrip(",")
            if line.startswith("{") and line.endswith("}"):
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
        if not rows:
            raise RuntimeError("Không đọc được JSON từ phản hồi:\n\n" + s[:400]) from None
        return rows
    return data if isinstance(data, list) else [data]


def _strip_fence(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        if s.endswith("```"):
            s = s[: -3]
    s = s.strip()
    if s[:1] in ("[", "{"):
        return s                      # đã đúng dạng JSON — KHÔNG cắt gì thêm
    # mô hình lỡ thêm câu dẫn phía trước -> cắt từ dấu mở JSON đầu tiên
    cands = [i for i in (s.find("["), s.find("{")) if i >= 0]
    return s[min(cands):].strip() if cands else s


# --------------------------------------------------------------------------- #
#  2. Giải thích sâu hơn
# --------------------------------------------------------------------------- #
_DEEPEN_SYSTEM = (
    "Bạn là trợ giảng môn Quản trị & Phát triển Dự án Phần mềm. Người học đã có "
    "lời giải với đầy đủ số liệu (do script tính, tuyệt đối không sửa các con số). "
    "Nhiệm vụ: viết phần DIỄN GIẢI bằng tiếng Việt — vì sao làm từng bước, ý nghĩa "
    "đường găng và thời gian dự phòng, lỗi sinh viên hay mắc, và 2 câu hỏi tự kiểm "
    "(kèm đáp án gấp). Ngắn gọn, có cấu trúc, không lặp lại nguyên văn bảng số."
)


def deepen_explanation(solution_markdown: str) -> str:
    backend, why = resolve_backend()
    if backend is None:
        raise RuntimeError(why)

    user_text = ("Lời giải hiện có:\n\n" + solution_markdown +
                 "\n\nViết phần diễn giải bổ sung (Markdown).")

    if backend == BACKEND_CLI:
        return _run_cli(
            _DEEPEN_SYSTEM + "\n\n---\n\n" + user_text +
            "\n\nChỉ in nội dung Markdown của phần diễn giải, không thêm lời dẫn."
        )

    try:
        msg = _client().messages.create(
            model=MODEL,
            max_tokens=1500,
            system=_DEEPEN_SYSTEM,
            messages=[{"role": "user", "content": user_text}],
        )
    except Exception as e:
        raise _api_error(e) from None
    return "".join(b.text for b in msg.content if getattr(b, "type", None) == "text").strip()
