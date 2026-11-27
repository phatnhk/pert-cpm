# Hướng dẫn build file .exe và bộ cài

Đóng gói PERT-CPM Solver thành:

- `dist\PERT-CPM-Solver.exe` — một file chạy độc lập (bản portable), và
- `dist\PERT-CPM-Solver-Setup-<phiên bản>.exe` — **bộ cài** để gửi cho người dùng: bấm
  đúp → Next → Install, tự tạo lối tắt và mục gỡ cài đặt.

Máy chạy app **không cần cài Python**. Cách cài cho người dùng: xem [INSTALL.md](INSTALL.md).

**Nhanh nhất (máy build mới tinh):** một lệnh cài môi trường + build cả hai file:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Installer
```

## 1. Chuẩn bị (làm một lần)

- Windows 10/11 64-bit.
- Cài môi trường bằng một lệnh. Script tự cài Python 3.12 nếu thiếu, tạo `.venv` và cài
  thư viện:

  ```powershell
  powershell -ExecutionPolicy Bypass -File .\install.ps1
  ```

  Hoặc tự làm với Python có sẵn: `python -m pip install -r requirements.txt`.
  `build_exe.ps1` tự dùng Python trong `.venv` nếu có.

  > Quan trọng: PyInstaller chỉ đóng gói những thư viện đã cài trong Python
  > dùng để build. Thiếu `PySide6` thì vẫn build "thành công" nhưng ra file
  > khoảng 44 MB và **không mở được giao diện**.
  >
  > Từ bản 0.2.0, file .exe kèm **OCR offline** (RapidOCR + onnxruntime + OpenCV + model)
  > nên nặng hơn khoảng 70–90 MB so với trước. Thiếu thư viện OCR thì script vẫn build
  > nhưng in cảnh báo, và "Mở ảnh" trong .exe chỉ đọc được bằng Claude.

- Kiểm tra nhanh:

  ```powershell
  python -c "import PySide6, matplotlib, docx, anthropic; print('OK')"
  ```

## 2. Build

1. **Đóng app PERT-CPM Solver nếu đang mở.** Windows không cho ghi đè file
   .exe đang chạy, nên build sẽ lỗi ở bước cuối.
2. Mở PowerShell tại thư mục gốc dự án và chạy:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
   ```

   Script sẽ tự cài PyInstaller nếu chưa có, rồi build mất khoảng 2–3 phút.
3. Khi xong, dòng cuối sẽ là:

   ```
   Xong. File: ...\dist\PERT-CPM-Solver.exe  (86.2 MB)
   ```

## 2a. OCR tiếng Việt trong bản build

- Dữ liệu `vie`/`eng` nằm sẵn trong `pertcpm/models/tessdata/` và được đóng gói tự động.
- **Bộ cài** mang theo `tesseract.exe` nếu **máy build đã cài Tesseract**
  (`winget install UB-Mannheim.TesseractOCR`; `install.ps1` cũng tự cài). Thiếu thì
  `build_installer.ps1` cảnh báo, và bộ cài đọc ảnh ra chữ không dấu.
- Bản portable `PERT-CPM-Solver.exe` không kèm `tesseract.exe`: chạy trên máy có cài
  Tesseract thì mới có dấu.

## 2b. Tạo bộ cài Setup.exe

```powershell
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1           # dùng dist\PERT-CPM-Solver.exe đã có
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1 -Rebuild  # build lại .exe trước
```

- Cần **Inno Setup 6** trên máy build (chỉ máy build). Chưa có thì script tự cài bằng
  `winget`, hoặc tải ở https://jrsoftware.org/isdl.php.
- Phiên bản lấy từ `pertcpm/__init__.py` (`__version__`). Tăng số này trước khi phát hành
  để bộ cài mới ghi đè bản cũ cho gọn.
- Kết quả: `dist\PERT-CPM-Solver-Setup-<phiên bản>.exe`. Đây là file duy nhất cần gửi
  cho người dùng.
- Cấu hình bộ cài nằm ở `installer\PERT-CPM-Solver.iss`. **Không đổi `AppId`** trong file
  đó, nếu không bản mới sẽ không cài đè/gỡ được bản cũ.

## 3. Kiểm tra sau khi build

- Dung lượng: khoảng 85–100 MB nếu không có OCR, lớn hơn đáng kể nếu có OCR. Nhỏ hơn
  60 MB là đang thiếu thư viện (xem mục 1).
- Thử **Đề mẫu → `de4_anh-qtdapm.png`**: phải ra hộp thoại xem trước 2 câu, lời đề **có dấu**,
  bảng đúng số liệu, không cần Claude.
- Mở `dist\PERT-CPM-Solver.exe` thì phải thấy cửa sổ **"PERT-CPM Solver"**.
- (Tuỳ chọn) chạy test trước khi build: `python -m pip install pytest` rồi `python -m pytest -q tests`
  (`install.ps1` đã tự chạy bước này).
- Bộ cài: cài thử trên một máy, hoặc một tài khoản Windows khác, **chưa có Python**. Mở app
  từ Start menu → nạp *Đề mẫu* → **Giải tất cả** → gỡ cài đặt trong Settings → Apps.

## 4. Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Lỗi `PermissionError` / không ghi được `dist\PERT-CPM-Solver.exe` | App đang chạy. Đóng app (hoặc `Stop-Process -Name PERT-CPM-Solver`) rồi build lại. |
| File .exe chỉ khoảng 44 MB, mở lên không thấy gì | Thiếu `PySide6` lúc build. Chạy `pip install -r requirements.txt` rồi build lại. |
| Log có `missing module named anthropic` | Thiếu SDK anthropic. Backend "Anthropic API key" sẽ không dùng được trong .exe. Cài lại theo mục 1. |
| Script dừng ngay sau dòng `python -m pip install ...` | Đã gọi `.\build_exe.ps1` kèm chuyển hướng `*>&1`, nên PowerShell 5.1 coi cảnh báo của pip là lỗi. Chạy đúng lệnh ở mục 2. |
| Cảnh báo `matplotlib.tests` hoặc `aiohttp` | Không ảnh hưởng, bỏ qua được. |
| `build_installer.ps1`: *Khong tim thay Inno Setup 6* | Cài Inno Setup 6 (`winget install JRSoftware.InnoSetup`) rồi chạy lại. |
| Người dùng báo app bị diệt virus chặn | Báo nhầm hay gặp với PyInstaller. Lâu dài: ký số file .exe và Setup (code signing certificate). |

## 5. Ghi chú

- Cấu hình bộ cài nằm trong `installer\PERT-CPM-Solver.iss`.
- Cấu hình build nằm trong `build_exe.ps1`. File `PERT-CPM-Solver.spec` được sinh lại mỗi lần build, nên sửa trong `build_exe.ps1` chứ không sửa file .spec.
- Thư mục `build\` là file tạm, xoá đi cũng không sao.
- Tính toán PERT/CPM/Gantt chạy offline. Hai chức năng "đọc đề từ ảnh" và
  "giải thích sâu hơn" cần Claude Code CLI đã đăng nhập (`claude` trên PATH)
  hoặc `ANTHROPIC_API_KEY`.
- `config.local.json` được lưu cạnh file .exe (hoặc `%APPDATA%\PERT-CPM-Solver\`).
  Không bao giờ đóng gói API key vào .exe.
