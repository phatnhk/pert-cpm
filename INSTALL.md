# Hướng dẫn cài đặt PERT-CPM Solver

PERT-CPM Solver là app desktop cho **Windows 10/11 (64-bit)**. File chạy của app đã
**gói sẵn Python và mọi thư viện**, nên máy mới **không cần cài Python** hay thư viện nào.

Chọn cách cài theo nhu cầu:

| Bạn là… | Cần file | Làm gì |
|---|---|---|
| **Người dùng** — cách khuyên dùng | `PERT-CPM-Solver-Setup-<phiên bản>.exe` | Bấm đúp → **Next** → **Install**. Xong. |
| Người dùng, không muốn cài đặt | `PERT-CPM-Solver.exe` (bản portable) | Chép vào thư mục bất kỳ, bấm đúp để chạy. |
| Người phát triển (chạy từ mã nguồn, build lại) | Cả thư mục mã nguồn | Chạy **một lệnh** `install.ps1` — xem mục 4. |

---

## 1. Cài bằng bộ cài (khuyên dùng)

1. Chép file `PERT-CPM-Solver-Setup-<phiên bản>.exe` sang máy cần cài (USB, Zalo, Drive…).
2. **Bấm đúp** vào file.
   - Windows có thể hiện *"Windows protected your PC"* (vì app chưa ký số).
     Bấm **More info** → **Run anyway**.
3. Bấm **Next** → (tùy chọn) tích *Tạo biểu tượng ngoài Desktop* → **Install**.
4. Để nguyên dấu tích *Mở PERT-CPM Solver ngay* → **Finish**.

Bộ cài làm sẵn cho bạn:

- Cài vào `%LOCALAPPDATA%\Programs\PERT-CPM Solver\` — **không cần quyền Administrator**.
  (Muốn cài cho mọi tài khoản trên máy: chọn *Install for all users* ở hộp thoại đầu.)
- Tạo lối tắt trong **Start menu** (và Desktop nếu chọn).
- Kèm thư mục `examples\` (đề mẫu) và file hướng dẫn này.
- Đăng ký gỡ cài đặt trong **Settings → Apps**.

**Cập nhật bản mới:** chạy file Setup của bản mới, nó cài đè lên bản cũ (app đang mở sẽ
được đề nghị đóng). Cấu hình đã lưu được giữ nguyên.

**Gỡ cài đặt:** **Settings → Apps → PERT-CPM Solver → Uninstall**. Cấu hình
`config.local.json` (có thể chứa API key) cũng bị xóa.

> Lần đầu mở app có thể mất **5–10 giây** (app tự giải nén vào thư mục tạm). Các lần sau
> nhanh hơn. Ổ C cần trống khoảng **500 MB**.

## 2. Bản portable (không cài đặt)

Chép `PERT-CPM-Solver.exe` vào một thư mục bạn có quyền ghi (vd `D:\Apps\`) rồi bấm đúp.
Không tạo lối tắt, không ghi gì vào hệ thống ngoài file cấu hình cạnh file .exe.
Muốn gỡ: xóa thư mục đó.

## 3. Bật các tính năng dùng Claude (tùy chọn)

Những chức năng sau chạy **offline**, không cần cài thêm gì:

- mọi tính toán **PERT / CPM / Gantt / sơ đồ AON, AOA**;
- **đọc đề .docx** nhiều bài;
- **đọc đề từ ảnh** bằng OCR miễn phí có sẵn trong app, **có dấu tiếng Việt**. Bộ cài mang
  theo Tesseract và dữ liệu tiếng Việt; bản portable `.exe` thì cần máy đã cài Tesseract
  (`winget install UB-Mannheim.TesseractOCR`), nếu không chữ đọc từ ảnh sẽ không có dấu.

Chỉ cần Claude và Internet cho **"Giải thích sâu hơn"**, hoặc khi bạn chọn **Cài đặt → Đọc
đề từ ảnh bằng → Claude** (dùng cho ảnh viết tay / mờ). Chọn một trong hai cách, rồi mở
**Cài đặt…** trong app để chọn backend:

| Cách | Cần làm trên máy mới | Chi phí |
|---|---|---|
| **Claude Code CLI** | Cài Claude Code và đăng nhập, sao cho lệnh `claude` chạy được trong PowerShell | Dùng gói thuê bao Claude Code, **không trừ credit API** |
| **Anthropic API key** | Mở **Cài đặt…** trong app → dán key `sk-ant-…` → **Save** | Trả theo lượng dùng ở console.anthropic.com |

Cấu hình lưu ở `config.local.json` cạnh file .exe; nếu thư mục đó không ghi được thì
lưu ở `%APPDATA%\PERT-CPM-Solver\`.

## 4. Cài môi trường từ mã nguồn (người phát triển)

Trên một máy Windows mới, chỉ cần **một lệnh**. Mở PowerShell tại thư mục mã nguồn rồi chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Script tự làm:

1. Tìm Python 3.10+. Chưa có thì **tự cài Python 3.12** cho tài khoản hiện tại (dùng
   `winget`; máy không có winget thì tải bộ cài từ python.org). Không cần quyền Admin.
2. Tạo môi trường ảo `.venv` trong thư mục dự án, không đụng tới Python hệ thống.
3. Cài thư viện trong `requirements.txt` và chạy bộ kiểm thử.
4. Tạo file **`Chay PERT-CPM Solver.cmd`**: bấm đúp để mở app.

Tùy chọn thêm:

```powershell
.\install.ps1 -Run         # cài xong mở app luôn
.\install.ps1 -Build       # cài xong build dist\PERT-CPM-Solver.exe
.\install.ps1 -Installer   # cài xong build cả bộ cài dist\PERT-CPM-Solver-Setup-<phiên bản>.exe
.\install.ps1 -NoTests     # bỏ qua bước kiểm thử
```

(Với các tùy chọn trên, vẫn gõ đầy đủ `powershell -ExecutionPolicy Bypass -File .\install.ps1 -Run` …
nếu PowerShell của máy chặn chạy script.)

Cách build file .exe và bộ cài chi tiết: xem [BUILD.md](BUILD.md).

## 5. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| *"Windows protected your PC"* khi chạy Setup / .exe | App chưa ký số. **More info → Run anyway**. |
| Phần mềm diệt virus chặn hoặc xóa file .exe | Báo nhầm thường gặp với app đóng gói bằng PyInstaller. Thêm thư mục cài vào danh sách ngoại lệ, hoặc dùng bản cài bằng Setup. |
| Bấm đúp mà không thấy cửa sổ | Đợi 5–10 giây ở lần mở đầu. Nếu vẫn không lên: build lại theo BUILD.md (file nhỏ hơn 60 MB là thiếu thư viện). |
| *"Cần Claude"* khi bấm *Giải thích sâu hơn* | Làm theo mục 3. Các chức năng khác vẫn dùng bình thường. |
| Ảnh đọc ra chữ **không dấu** | Thiếu Tesseract: `winget install UB-Mannheim.TesseractOCR`, hoặc dùng bộ cài Setup. Kiểm tra trong Cài đặt → mục *Đọc đề từ ảnh*. |
| Mở ảnh: *"Không OCR được"* / *"không tìm thấy bảng"* | Cắt ảnh chỉ lấy phần đề, chụp thẳng và rõ hơn; hoặc dùng *Dán văn bản…*. Ảnh viết tay: Cài đặt → đọc ảnh bằng Claude. |
| Mở ảnh bằng Claude: *"Claude Code CLI trả về mã lỗi 1 … settings.json"* | File `~\.claude\settings.json` của Claude Code có quy tắc quyền không hợp lệ: sửa theo thông báo, hoặc chuyển về OCR offline. |
| `install.ps1`: *running scripts is disabled* | Gõ đúng lệnh có `-ExecutionPolicy Bypass` như mục 4. |
| `install.ps1`: cài Python xong nhưng báo chưa thấy Python | Đóng cửa sổ PowerShell, mở cửa sổ **mới**, chạy lại lệnh. |
| `install.ps1`: lỗi khi `pip install` | Kiểm tra Internet / proxy công ty. Ở mạng có proxy: đặt biến `HTTPS_PROXY` rồi chạy lại. |
