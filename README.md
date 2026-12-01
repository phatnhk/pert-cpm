# PERT-CPM Solver

App desktop (Windows) giải bài tập **PERT + CPM**: nạp đề → bấm **Giải** → nhận **lời
giải từng bước** và đáp án:

- ước lượng thời gian theo PERT: `TE = (O + 4·M + P) / 6`
- bảng ES / EF / LS / LF, thời gian dự phòng, **đường găng**
- biểu đồ **Gantt**, sơ đồ mạng **AON** và **AOA**
- ngày hoàn thành dự án theo lịch (nghỉ T7/CN hoặc làm cả tuần)

Nạp đề bằng cách gõ tay, dán văn bản, mở file **Word (.docx)**, **ảnh chụp đề** (OCR
offline, có dấu tiếng Việt) hoặc **.json**. Một đề có nhiều câu thì app tách ra và giải
lần lượt. Mọi tính toán chạy **offline, miễn phí**.

---

## Mục lục

1. [Bạn cần làm gì? (chọn một)](#1-bạn-cần-làm-gì-chọn-một)
2. [Dùng app có sẵn (.exe), không cần Python](#2-dùng-app-có-sẵn-exe-không-cần-python)
3. [Chạy từ mã nguồn](#3-chạy-từ-mã-nguồn)
4. [Cập nhật thư viện lên bản mới nhất](#4-cập-nhật-thư-viện-lên-bản-mới-nhất)
5. [Build file .exe và bộ cài Setup](#5-build-file-exe-và-bộ-cài-setup)
6. [Phát hành bản mới](#6-phát-hành-bản-mới)
7. [Hướng dẫn sử dụng app](#7-hướng-dẫn-sử-dụng-app)
8. [Đọc đề từ ảnh (OCR) và Claude](#8-đọc-đề-từ-ảnh-ocr-và-claude)
9. [Kiểm thử](#9-kiểm-thử)
10. [Lỗi thường gặp](#10-lỗi-thường-gặp)
11. [Cấu trúc mã nguồn](#11-cấu-trúc-mã-nguồn)

---

## 1. Bạn cần làm gì? (chọn một)

| Bạn muốn… | Làm theo | Cần Python? |
|---|---|---|
| **Chỉ dùng app** để giải bài | [Mục 2](#2-dùng-app-có-sẵn-exe-không-cần-python): bấm đúp file Setup hoặc .exe | Không |
| **Chạy từ mã nguồn** / sửa code | [Mục 3](#3-chạy-từ-mã-nguồn): clone rồi chạy 1 lệnh `install.ps1` | Có (script tự cài) |
| **Đóng gói** .exe / bộ cài để gửi người khác | [Mục 5](#5-build-file-exe-và-bộ-cài-setup) rồi [Mục 6](#6-phát-hành-bản-mới) | Có |

> Mọi lệnh trong README đều chạy trong **PowerShell**, tại **thư mục gốc dự án** (thư mục
> có file `run.py`). Mở nhanh: vào thư mục đó trong File Explorer, gõ `powershell` vào
> thanh địa chỉ rồi Enter.

---

## 2. Dùng app có sẵn (.exe), không cần Python

Có hai loại file, cả hai đều đã gói sẵn Python và mọi thư viện:

| File | Cách dùng |
|---|---|
| `PERT-CPM-Solver-Setup-<phiên bản>.exe` (**khuyên dùng**) | Bấm đúp → **Next** → **Install** → **Finish**. Có lối tắt ở Start menu, gỡ được trong *Settings → Apps*. Không cần quyền Admin. |
| `PERT-CPM-Solver.exe` (bản portable) | Chép vào thư mục bất kỳ rồi bấm đúp. Không cài gì vào máy. |

- Windows báo *"Windows protected your PC"* (do app chưa ký số): bấm **More info → Run anyway**.
- Lần mở đầu mất 5–10 giây (app tự giải nén), các lần sau nhanh hơn.
- **Cập nhật:** chạy file Setup của bản mới, nó cài đè lên bản cũ và giữ cấu hình.
- Bản Setup có sẵn OCR tiếng Việt **có dấu**. Bản portable chỉ có dấu khi máy đã cài
  Tesseract: `winget install UB-Mannheim.TesseractOCR`.

Chi tiết cài đặt cho người dùng: [INSTALL.md](INSTALL.md).

---

## 3. Chạy từ mã nguồn

### 3.1. Cài lần đầu: một lệnh

```powershell
git clone https://github.com/phatnhk/pert-cpm.git pert-cpm-solver
cd pert-cpm-solver
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Run
```

`install.ps1` tự làm hết các bước sau, **không cần quyền Admin**:

1. Tìm Python 3.10+. Chưa có thì tự cài **Python 3.12**.
2. Tạo môi trường ảo `.venv`, không đụng tới Python của hệ thống.
3. Cài thư viện trong `requirements.txt` và chạy bộ kiểm thử.
4. Cài **Tesseract** để OCR đọc được dấu tiếng Việt (Windows có thể hỏi quyền).
5. Tạo file **`Chay PERT-CPM Solver.cmd`**: lần sau bấm đúp file này là mở app.

Cờ `-Run` mở app ngay sau khi cài xong. Các cờ khác:

| Lệnh | Tác dụng |
|---|---|
| `.\install.ps1` | Chỉ cài, không mở app |
| `.\install.ps1 -Build` | Cài xong build luôn `dist\PERT-CPM-Solver.exe` |
| `.\install.ps1 -Installer` | Cài xong build cả bộ cài Setup |
| `.\install.ps1 -NoTests` | Bỏ qua bước chạy kiểm thử |
| `.\install.ps1 -NoTesseract` | Không cài Tesseract (OCR sẽ ra chữ không dấu) |

(PowerShell chặn chạy script thì gõ đầy đủ `powershell -ExecutionPolicy Bypass -File .\install.ps1 -Build` …)

### 3.2. Những lần sau

Bấm đúp **`Chay PERT-CPM Solver.cmd`**, hoặc chạy:

```powershell
.\.venv\Scripts\python.exe run.py
```

### 3.3. Tự cài bằng tay (nếu không muốn dùng `install.ps1`)

```powershell
py -3.12 -m venv .venv                                      # tạo môi trường ảo (chỉ lần đầu)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass  # cho phép chạy Activate.ps1
.\.venv\Scripts\Activate.ps1                                # đầu dòng lệnh hiện (.venv) là đúng
python -m pip install -r requirements.txt
python run.py
```

Dùng **Python 3.12**: RapidOCR (OCR đọc bảng chắc nhất) chưa hỗ trợ Python 3.13 trở lên.
Với 3.13+, app vẫn chạy nhưng OCR dùng Windows OCR thay thế. Kiểm tra bằng
`python --version`.

---

## 4. Cập nhật thư viện lên bản mới nhất

`install.ps1` chỉ cài những gì **còn thiếu**, không nâng cấp thư viện đã có. Muốn lấy bản
mới nhất của mọi thư viện (PySide6, matplotlib, RapidOCR, anthropic…):

```powershell
git pull                                                              # lấy mã nguồn mới nhất
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --upgrade pytest pyinstaller
.\.venv\Scripts\python.exe -m pytest -q                               # chắc chắn mọi thứ vẫn chạy
```

- **Luôn chạy `pytest` sau khi nâng cấp.** Bản mới của thư viện có thể đổi hành vi; test bắt
  được lỗi trước khi bạn build và gửi đi.
- Nâng cấp xong mà test hỏng, muốn quay về bản cũ: xem phiên bản đang dùng bằng
  `.\.venv\Scripts\python.exe -m pip freeze`, rồi cài lại đúng bản cũ, ví dụ
  `pip install "PySide6-Essentials==6.8.1"`.
- Muốn làm lại môi trường từ đầu: xóa thư mục `.venv` rồi chạy lại `install.ps1`.
- Kiểm tra OCR sau khi nâng cấp: `.\.venv\Scripts\python.exe -m pertcpm.ingest.ocr --status`.

---

## 5. Build file .exe và bộ cài Setup

> **Đóng app PERT-CPM Solver trước khi build.** Windows không cho ghi đè file .exe đang chạy.

### 5.1. File .exe (bản portable)

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

- Mất khoảng 2–3 phút. Script tự dùng Python trong `.venv` và tự cài PyInstaller nếu thiếu.
- Kết quả: **`dist\PERT-CPM-Solver.exe`**, khoảng 85 MB trở lên (có OCR thì lớn hơn).
  **Nhỏ hơn 60 MB là thiếu thư viện**: chạy lại mục 4 rồi build lại.
- Thử: `.\dist\PERT-CPM-Solver.exe`

### 5.2. Bộ cài Setup (để gửi cho người dùng)

```powershell
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1 -Rebuild
```

- `-Rebuild` build lại file .exe trước rồi mới đóng gói. **Bỏ `-Rebuild`** thì script dùng
  file .exe cũ có sẵn, nghĩa là các thay đổi mới nhất sẽ không có trong bộ cài.
- Cần **Inno Setup 6** trên máy build. Chưa có thì script tự cài bằng `winget`.
- Muốn bộ cài đọc ảnh **có dấu tiếng Việt** thì máy build phải có Tesseract
  (`winget install UB-Mannheim.TesseractOCR`). Thiếu thì script in cảnh báo.
- Kết quả: **`dist\PERT-CPM-Solver-Setup-<phiên bản>.exe`**. Đây là file duy nhất cần gửi
  cho người dùng.

> **Không** thêm `*>&1` vào sau lệnh build. PowerShell 5.1 sẽ coi cảnh báo của pip là lỗi
> và dừng script giữa chừng.

Chi tiết và cách xử lý lỗi khi build: [BUILD.md](BUILD.md).

---

## 6. Phát hành bản mới

Làm lần lượt từ trên xuống:

```powershell
# 1) Lấy mã nguồn và thư viện mới nhất, chạy test (xem mục 4)
git pull
.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q

# 2) Tăng số phiên bản trong pertcpm\__init__.py, ví dụ:  __version__ = "0.2.2"

# 3) Build bộ cài (đóng app trước)
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1 -Rebuild

# 4) Commit, gắn tag và đẩy lên GitHub
git add pertcpm/__init__.py
git commit -m "Phát hành 0.2.2"
git tag v0.2.2
git push origin master --tags

# 5) (Tùy chọn) Tạo GitHub Release và đính kèm file cài
gh release create v0.2.2 dist\PERT-CPM-Solver-Setup-0.2.2.exe dist\PERT-CPM-Solver.exe `
   --title "PERT-CPM Solver 0.2.2" --notes "Mô tả thay đổi…"
```

- Bước 5 cần [GitHub CLI](https://cli.github.com/) (`winget install GitHub.cli`, rồi
  `gh auth login`). Không có thì vào trang repo trên GitHub → **Releases → Draft a new
  release** → chọn tag → kéo thả 2 file trong `dist\` vào.
- **Phải tăng phiên bản** mỗi lần phát hành, để bộ cài mới ghi đè bản cũ cho gọn.
- **Không commit** thư mục `build\`, `dist\` và file `config.local.json` (có thể chứa API
  key). Cả ba đã nằm trong `.gitignore`.
- Trước khi gửi bộ cài đi, nên cài thử trên một máy (hoặc tài khoản Windows khác) **chưa có
  Python**: mở app → *Đề mẫu* → **Giải tất cả** → gỡ cài đặt.

---

## 7. Hướng dẫn sử dụng app

### 7.1. Giải một bài trong 4 bước

1. **Nạp đề**: bấm **Đề mẫu…** để thử ngay, hoặc dùng một trong các cách ở mục 7.2.
2. **Soát lại lưới** bên trái: Mã · Mô tả · Trước · O · M · P · T cố định. Sửa trực tiếp
   nếu cần. Đề không có O/M/P thì điền cột *T cố định*.
3. Chọn **tùy chọn** ở dưới lưới: làm tròn TE (0–3 chữ số), ngày khởi động, lịch làm việc.
4. Bấm **▶ Giải** (`Ctrl+Enter`). Kết quả hiện ở các tab bên phải; tab *Lời giải chi
   tiết* trình bày từng bước thế số.

### 7.2. Các cách nạp đề

| Nút | Dùng khi | Ghi chú |
|---|---|---|
| **Đề mẫu…** | Muốn thử app | 3 đề .json và 1 ảnh chụp đề trong `examples\` |
| *(gõ tay vào lưới)* | Đề ngắn | `+ Dòng` / `− Dòng` / `Xóa hết` |
| **Dán văn bản…** | Copy bảng từ Word / PDF / Excel | Phân tách bằng `\|` `,` `;` tab hoặc nhiều khoảng trắng; xem trước rồi mới nạp |
| **Mở .docx…** | File Word đề bài | Đọc **mọi câu** (Câu 1, Câu 2…), cả chữ trong text box; nhận cột theo tiêu đề |
| **Mở ảnh…** | Ảnh chụp / scan đề | OCR offline, mỗi ảnh khoảng 5–6 giây; luôn cho xem trước để soát số |
| **Mở .json…** | Đề đã lưu dạng dữ liệu | Một bài hoặc nhiều bài, xem `examples\de3_hai-bai.json` |

App còn đọc được từ lời đề: *làm tròn đến N chữ số thập phân*, ngày khởi động (vd
*bắt đầu ngày 08/09/2026*), *làm cả tuần* / *nghỉ thứ 7*.

### 7.3. Đề có nhiều câu

- Sau khi nạp, **hộp thoại xem trước** liệt kê các câu tìm được. Bỏ chọn câu không cần
  giải; với .docx có thể đổi bảng công việc gắn cho từng câu.
- Bên trái hiện **danh sách bài**: ○ chưa giải · ✔ đã giải · ✖ lỗi. Bấm vào bài nào thì
  lưới và kết quả chuyển sang bài đó; mỗi bài giữ tùy chọn riêng.
- **▶▶ Giải tất cả** (`Ctrl+Shift+Enter`) giải lần lượt mọi bài; bài lỗi không chặn bài sau.
- Sửa số liệu của một bài sau khi giải thì kết quả cũ của bài đó bị xóa, cần giải lại.

### 7.4. Kết quả và xuất file

| Tab | Nội dung |
|---|---|
| Đề đã nhận | Bảng công việc app đã hiểu |
| PERT | O, M, P, TE, phương sai, độ lệch chuẩn |
| CPM | ES, EF, LS, LF, dự phòng, găng, ngày bắt đầu / kết thúc |
| Gantt | Biểu đồ thanh ngang: đỏ = găng, xanh = thường, gạch chéo = dự phòng |
| Sơ đồ AON | Công việc trên nút: `ES · T · EF` / mã / `LS · dự phòng · LF` |
| Sơ đồ AOA | Công việc trên mũi tên; app tự thêm **công việc giả** (nét đứt) khi cần |
| Lời giải chi tiết | Từng bước thế số + kết luận, dạng Markdown |

| Nút | Kết quả |
|---|---|
| **Xuất .md** | Lưu lời giải. Đề nhiều bài: một file gộp + thư mục `<tên>_hinh\` chứa ảnh Gantt/AON/AOA |
| **Lưu Gantt .png** | Ảnh Gantt ở độ nét gốc |
| **Lưu sơ đồ ▾** | Ảnh sơ đồ AON hoặc AOA |
| **Giải thích sâu hơn (Claude)** | Thêm phần diễn giải bằng văn xuôi (cần Claude, xem mục 8) |

Xem ảnh: **Vừa cửa sổ**, nút **− / 100% / +**, `Ctrl + lăn chuột`, nháy đúp để mở cửa sổ
riêng. `Ctrl+1` / `Ctrl+2` mở nhanh sơ đồ AON / AOA.

### 7.5. Quy ước tính toán

- **Làm tròn TE**: số .5 luôn làm tròn **lên** như cách chấm bài (4,5 → 5).
- **Đường găng có nhánh** được liệt kê đủ, vd *A → C → E → G ; A → C → E → H*.
- Mỗi công việc chỉ được phụ thuộc công việc **đứng trước nó trong bảng**; sai thứ tự,
  thiếu mã hoặc trùng mã thì app báo lỗi rõ ràng.

### 7.6. Phím tắt

| Phím | Việc |
|---|---|
| `Ctrl+Enter` | Giải bài đang chọn |
| `Ctrl+Shift+Enter` | Giải tất cả các bài |
| `Ctrl+1` / `Ctrl+2` | Mở sơ đồ AON / AOA |
| `Ctrl + lăn chuột` | Phóng to / thu nhỏ ảnh |

---

## 8. Đọc đề từ ảnh (OCR) và Claude

### OCR offline (mặc định, miễn phí)

Không cần Internet hay API key. Mỗi ảnh mất khoảng **5–6 giây**; mở lại ảnh vừa đọc thì
gần như tức thì.

- **RapidOCR** đọc vị trí chữ, số và mã công việc. Không có RapidOCR thì app dùng Tesseract,
  cuối cùng là Windows OCR.
- **Tesseract + dữ liệu tiếng Việt** thêm dấu cho lời đề và tiêu đề cột. Số liệu không bị
  đụng tới.
- Kiểm tra máy: `python -m pertcpm.ingest.ocr --status`. Cần có dòng *Đọc được dấu tiếng
  Việt*; nếu không, cài Tesseract: `winget install UB-Mannheim.TesseractOCR`.
- Thử một ảnh: `python -m pertcpm.ingest.ocr --image examples/de4_anh-qtdapm.png`.
- Ảnh mờ, nghiêng, viết tay: **Cài đặt… → Đọc đề từ ảnh bằng → Claude**.

### Claude (tùy chọn)

Chỉ cần cho **Giải thích sâu hơn** và khi chọn đọc ảnh bằng Claude. Chọn cách gọi trong
**Cài đặt…**:

| Cách | Cần gì | Chi phí |
|---|---|---|
| **Claude Code CLI** | Đã cài Claude Code và đăng nhập (lệnh `claude` chạy được) | Dùng gói thuê bao Claude Code, **không trừ credit API** |
| **Anthropic API key** | Dán key `sk-ant-…` trong Cài đặt, hoặc đặt biến `ANTHROPIC_API_KEY` | Trả theo lượng dùng ở console.anthropic.com |
| **Tự động** (mặc định) | — | Có CLI thì dùng CLI, không thì dùng API key |

- Gặp lỗi *"Your credit balance is too low"*: chuyển sang **Claude Code CLI**, hoặc nạp
  credit ở Console. Gói Claude Code và credit API là hai thứ tính tiền riêng.
- Cấu hình lưu ở `config.local.json` (cạnh file .exe, hoặc `%APPDATA%\PERT-CPM-Solver\`).
  File này có thể chứa API key: **không chia sẻ, không commit**.
- Số liệu luôn do app tính; Claude chỉ diễn giải lại.

---

## 9. Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest -q                         # toàn bộ, khoảng 1 phút
.\.venv\Scripts\python.exe -m pytest tests/test_gui_e2e.py -v   # chỉ test giao diện
```

| File test | Kiểm tra |
|---|---|
| `test_core.py`, `test_multi.py` | Công thức PERT/CPM, làm tròn, đường găng có nhánh, đọc .docx, đề nhiều bài, xuất file |
| `test_ocr_layout.py`, `test_ocr_speed.py` | Dựng bảng từ kết quả OCR; bộ nhớ đệm, chạy song song, tốc độ OCR |
| `test_ocr_real.py` | OCR ảnh thật (chỉ chạy khi máy có Tesseract + dữ liệu tiếng Việt) |
| `test_gui_e2e.py` | Lái **giao diện thật** như người dùng bấm nút: nạp đề mọi cách → Giải → kiểm tra các tab → xuất file; báo lỗi đầu vào; bấm 2 lần. Chạy ẩn, không hiện cửa sổ |

Thử nhanh không cần giao diện:

```powershell
python -m pertcpm.core.solve examples/de1_dat-lich-kham.json --start-date 2026-09-08
python -m pertcpm.core.solve examples/de2_tmdt-noi-bo.json --aon-out aon.png --aoa-out aoa.png
```

Đáp án đúng của các đề mẫu:

| Đề | Đường găng | Thời gian |
|---|---|---|
| `de1_dat-lich-kham.json` | A → B → D → F | 23 ngày; khởi động 08/09/2026 → xong 08/10/2026 |
| `de2_tmdt-noi-bo.json` | A → B → C → E → F → G | 33 ngày; D dự phòng 3; AOA có 1 công việc giả |
| `de3_hai-bai.json` | 2 bài = đề 1 + đề 2 | dùng **Giải tất cả** |
| `de4_anh-qtdapm.png` | OCR ra 2 câu | Câu 1: 38 ngày (2 đường găng); Câu 2: 26 ngày |

---

## 10. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `running scripts is disabled` | Gõ lệnh có `powershell -ExecutionPolicy Bypass -File …` như trong README |
| `install.ps1` cài Python xong nhưng báo chưa thấy Python | Đóng PowerShell, mở cửa sổ **mới**, chạy lại |
| `pip install` lỗi | Kiểm tra Internet / proxy; mạng công ty thì đặt biến `HTTPS_PROXY` |
| Build lỗi `PermissionError` | App đang mở: đóng app (hoặc `Stop-Process -Name PERT-CPM-Solver`) rồi build lại |
| File .exe nhỏ hơn 60 MB, mở không thấy gì | Thiếu thư viện lúc build: làm lại mục 4 rồi build lại |
| Bộ cài mới không có thay đổi vừa sửa | Quên cờ `-Rebuild` khi chạy `build_installer.ps1` |
| *"Windows protected your PC"* / diệt virus chặn | App chưa ký số: **More info → Run anyway**, hoặc thêm thư mục vào danh sách ngoại lệ |
| Ảnh đọc ra chữ **không dấu** | Cài Tesseract: `winget install UB-Mannheim.TesseractOCR` |
| *"Không tìm thấy bảng"* khi mở ảnh | Cắt ảnh chỉ lấy phần đề, chụp thẳng và rõ hơn; hoặc dùng **Dán văn bản…** |
| Báo *"… không phải là số"* khi Giải | Một ô O / M / P / T cố định đang chứa chữ: sửa ô được chỉ ra trong thông báo |
| Test hỏng sau khi nâng cấp thư viện | Cài lại phiên bản cũ của thư viện vừa nâng (mục 4) |

Thêm lỗi về cài đặt: [INSTALL.md](INSTALL.md). Thêm lỗi về build: [BUILD.md](BUILD.md).

---

## 11. Cấu trúc mã nguồn

```
pertcpm/
  core/    model, problem, pert, cpm, gantt, aon, aoa, solve, explain, export, msproject
           ← tính toán, vẽ biểu đồ/sơ đồ, soạn lời giải, xuất file
  ingest/  parse_docx, parse_text, parse_image, ocr, ocr_layout
           ← các cách nạp đề (Word, văn bản dán, ảnh qua OCR)
  llm/     client         ← cầu nối Claude (Claude Code CLI hoặc API key)
  ui/      main_window, input_panel, problem_list, import_dialog, result_panel,
           gantt_view, paste_dialog, settings_dialog, worker   ← giao diện PySide6
examples/  đề mẫu (.json, ảnh)        tests/  bộ kiểm thử pytest
install.ps1  cài môi trường           build_exe.ps1 / build_installer.ps1  đóng gói
```

App **không** điều khiển Microsoft Project; lịch trình do CPM viết bằng Python tính. Muốn
đối chiếu với Project thật (chỉ để kiểm thử, cần máy có Project):
`python -m pertcpm.core.solve <đề>.json --start-date 2026-09-08 --com`.
