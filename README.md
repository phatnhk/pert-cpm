# PERT-CPM Solver

Công cụ desktop giải bài **PERT + CPM/Gantt**: nạp đề → xem **các bước giải chi
tiết + đáp án** cho từng phần (ước lượng PERT, bảng ES/EF/LS/LF, thời gian dự
phòng, đường găng, biểu đồ Gantt, sơ đồ mạng AON / AOA, ngày hoàn thành dự án).

Gộp logic của bộ skill Claude Code (`pert-estimate`, `msproject-cpm`,
`bai-tap-cpm-pert`) thành một app chạy độc lập, không cần mở Claude Code.

## Cài đặt & chạy

> **Cài lên máy khác (không có Python):** dùng bộ cài `PERT-CPM-Solver-Setup-<phiên bản>.exe`,
> bấm đúp là xong — xem **[INSTALL.md](INSTALL.md)**. Chạy từ mã nguồn trên máy mới:
> `powershell -ExecutionPolicy Bypass -File .\install.ps1` (một lệnh cài hết).

Chạy từ mã nguồn trong **môi trường ảo `.venv`**, để không đụng tới Python hệ thống. Kích hoạt `.venv` **trước** khi cài thư viện hay chạy app.

**PowerShell**

```powershell
cd D:\CongViec\Github\pert-cpm-solver
python -m venv .venv                                          # chỉ lần đầu (chưa có .venv)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass    # cho phép chạy Activate.ps1
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

**Command Prompt (cmd)**

```bat
cd /d D:\CongViec\Github\pert-cpm-solver
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python run.py
```

- Kích hoạt đúng thì đầu dòng lệnh hiện `(.venv)`. Lần sau chỉ cần `cd` vào thư mục, kích
  hoạt `.venv` rồi chạy `python run.py`. Thoát môi trường ảo: `deactivate`.
- Dùng **Python 3.12** để tạo `.venv`: OCR offline (RapidOCR) chưa hỗ trợ 3.13 trở lên.
  Kiểm tra bằng `python --version`. Máy có nhiều bản Python thì tạo bằng
  `py -3.12 -m venv .venv`. Với Python 3.13+, app vẫn chạy và dùng Windows OCR thay thế.
- Kiểm tra OCR: `python -m pertcpm.ingest.ocr --status`. Kết quả đúng phải có dòng *Đọc được dấu
  tiếng Việt*. Nếu báo thiếu Tesseract: `winget install UB-Mannheim.TesseractOCR`.
- `build_exe.ps1` tự dùng Python trong `.venv` nếu có, nên cài đủ thư viện vào `.venv` trước
  khi build.
- Cách gọn nhất: `powershell -ExecutionPolicy Bypass -File .\install.ps1 -Run` làm tất cả các
  bước trên (tạo `.venv`, cài thư viện, chạy test) rồi mở app.

## Nạp đề — 5 cách

| Cách | Ghi chú |
|---|---|
| **Nhập tay** | Gõ thẳng vào lưới: Mã · Mô tả · Trước · O · M · P · (hoặc *T cố định*). |
| **Dán văn bản** | Dán bảng copy từ Word/PDF/Excel; tự tách rồi cho xem trước. |
| **Mở .docx** | Đọc **mọi bài** trong file Word đề (Câu 1, Câu 2, …) — xem *Đề nhiều bài*. |
| **Mở ảnh** | Ảnh chụp đề (một hay nhiều bài) → **OCR offline, miễn phí** (RapidOCR / Windows OCR), không cần key. Kết quả luôn hiện ra để soát. Tùy chọn: đọc bằng Claude (Cài đặt). |
| **Mở .json** | Một bài (mảng công việc) hoặc nhiều bài (`{"problems": [...]}`) — xem `examples/`. |

Bảng nhập luôn hiện ra để soát/sửa trước khi bấm **Giải** (Ctrl+Enter).

## Đề nhiều bài

Nạp một file .docx / ảnh / .json có từ 2 bài trở lên thì:

1. **Hộp thoại xem trước** liệt kê các bài tìm được — mỗi bài có lời đề, các ý
   a) b) c), bảng công việc và cảnh báo (nếu có). Bỏ chọn bài không muốn giải; với
   .docx có thể **đổi bảng công việc gắn cho từng bài** nếu app gắn nhầm.
2. Panel trái hiện **danh sách bài** (○ chưa giải · ✔ đã giải · ✖ lỗi). Chọn bài
   nào thì lưới, tùy chọn và kết quả chuyển sang bài đó; mỗi bài giữ tùy chọn riêng.
3. **▶▶ Giải tất cả** (Ctrl+Shift+Enter) giải lần lượt từng bài, báo tiến độ ở thanh
   trạng thái; bài lỗi không chặn các bài sau. **▶ Giải** vẫn chỉ giải bài đang chọn.
   Sửa lưới của một bài sau khi giải thì kết quả cũ của bài đó bị xóa (○).
4. **Xuất .md** khi đề có nhiều bài: một file gộp mọi bài đã giải (mục lục, lời đề,
   lời giải từng bài) + thư mục `<tên>_hinh/` chứa ảnh Gantt / AON / AOA của từng bài.

Tab *Lời giải chi tiết* của mỗi bài mở đầu bằng **Đề bài**: lời đề, các ý yêu cầu
và với mỗi ý là chỉ dẫn *→ Trả lời: mục …* (PERT, CPM, dự phòng & đường găng,
Gantt, AOA, kết luận).

**Cách app đọc file .docx:**

- Duyệt đúng thứ tự văn bản, gồm cả chữ trong **text box** (đề hay đặt lời Câu 2 trong
  text box cạnh bảng).
- Tách bài theo dòng mở đầu `Câu n` / `Bài n` / `Bài tập n` / `Question n`; không có
  thì mỗi bảng công việc là một bài.
- Nhận cột theo **tiêu đề** (kể cả tiêu đề gộp 2 dòng, tiếng Việt lẫn tiếng Anh):
  Mã · Trước · O · M · P · Thời gian · Mô tả. Cột để trống (vd *Expected time*) bị bỏ qua.
  Bảng không phải bảng công việc (vd tiêu đề trường) bị loại.
- Mỗi câu nhận một bảng; bảng nằm trước lời đề của câu kế ("bảng bên") vẫn gắn đúng.
- Đọc từ lời đề: *làm tròn đến N chữ số thập phân*, ngày khởi động (vd *bắt đầu ngày
  08/09/2026*), *làm cả tuần* / *nghỉ thứ 7*.
- File không có bảng dạng chữ nhưng có ảnh (đề chụp dán vào Word) → app đề nghị gửi
  các ảnh cho Claude đọc.

Định dạng JSON nhiều bài (xem `examples/de3_hai-bai.json`):

```json
{"problems": [
  {"title": "Câu 1", "statement": "…", "requirements": ["a) …", "b) …"],
   "options": {"decimals": 0, "start_date": "2026-09-08", "calendar": "5day"},
   "activities": [{"code": "A", "preds": [], "o": 4, "m": 8, "p": 12}]}
]}
```

### Hai khuôn đề

- **Có PERT**: mỗi công việc có đủ O (lạc quan) / M (khả dĩ nhất) / P (bi quan).
  App tính `TE = (O + 4·M + P) / 6` rồi dùng TE làm thời gian cho CPM.
- **Không PERT**: chỉ điền cột *T cố định*. App bỏ qua bước PERT.

## Kết quả

7 tab: **Đề đã nhận** · **PERT** (TE/Var/σ) · **CPM** (ES/EF/LS/LF/dự phòng/găng
+ ngày lịch) · **Gantt** · **Sơ đồ AON** · **Sơ đồ AOA** · **Lời giải chi tiết**
(Markdown, từng bước thế số).

### Sơ đồ mạng AON / AOA

Mở nhanh từ thanh công cụ: **Sơ đồ AON** (Ctrl+1) và **Sơ đồ AOA** (Ctrl+2) —
chuyển sang tab tương ứng và bật cửa sổ riêng để xem to.

- **AON** (công việc trên nút): mỗi hộp ghi `ES · T · EF` (trên), mã công việc
  (giữa), `LS · Dự phòng · LF` (dưới); có thêm nút *Bắt đầu* / *Kết thúc*.
- **AOA** (công việc trên mũi tên): mỗi vòng tròn là một sự kiện ghi số thứ tự,
  thời điểm sớm nhất E (dưới trái) và muộn nhất L (dưới phải). App **tự thêm
  công việc giả** (nét đứt, thời gian 0) khi cần giữ đúng quan hệ trước–sau hoặc
  tách hai công việc trùng nút đầu & nút cuối, rồi bỏ những việc giả thừa.
  Lời giải chi tiết có thêm mục *Sơ đồ mạng AOA*: bảng cung (i → j) và bảng
  thời điểm E / L / dự trữ của từng sự kiện.

Cả hai sơ đồ dùng quy ước màu như Gantt: đỏ = găng, xanh = thường.

Tab **Gantt**, **Sơ đồ AON**, **Sơ đồ AOA** có thanh công cụ riêng: **Vừa cửa sổ** (mặc định — ảnh tự co cho
khít khung), **−／100%／+** để thu phóng, **Ctrl + lăn chuột**, và **Mở cửa sổ
riêng** (hoặc nháy đúp lên ảnh) để xem trong một cửa sổ tách rời, phóng to được.

- **Xuất .md** — lưu toàn bộ lời giải.
- **Lưu Gantt .png** — lưu ảnh biểu đồ (luôn ở độ nét gốc, không phụ thuộc mức zoom).
- **Lưu sơ đồ ▾** — lưu ảnh sơ đồ AON hoặc AOA (.png).
- **Giải thích sâu hơn (Claude)** — thêm phần diễn giải văn xuôi.
  Số liệu luôn do script tính; mô hình chỉ trình bày lại.

## Tùy chọn

- **Làm tròn TE**: 0–3 chữ số thập phân (mặc định 0). Số .5 luôn làm tròn **lên**
  như cách chấm bài (4,5 → 5), không làm tròn về số chẵn như `round()` của Python.
- **Đường găng có nhánh** được liệt kê đủ, vd *A → C → E → G ; A → C → E → H*.
- **Ngày khởi động** + **Lịch** (nghỉ T7/CN hoặc làm cả tuần) → quy ra ngày hoàn thành.

> App **không** điều khiển Microsoft Project. Toàn bộ lịch trình do CPM thuần
> Python tính. (Muốn đối chiếu với Project thật thì dùng CLI: `python -m
> pertcpm.core.solve <đề>.json --start-date … --com` — chỉ dành cho kiểm thử,
> nó sẽ khởi động một tiến trình Project ẩn rồi tự tắt.)

## Đọc đề từ ảnh (OCR offline, có dấu tiếng Việt)

**Mở ảnh** (hoặc **Đề mẫu → `de4_anh-qtdapm.png`**) đọc đề bằng OCR chạy ngay trên máy: miễn
phí, không cần Internet hay API key, đọc được **dấu tiếng Việt**.

Hai tầng xử lý:

1. **Engine cơ sở** tìm vị trí chữ và đọc **số / mã công việc**: RapidOCR (nếu cài), nếu
   không thì Tesseract `eng`, cuối cùng là Windows OCR. Ô số bị đọc nhầm thành chữ (vd `4` →
   `a`) được cắt riêng và đọc lại chỉ với chữ số.
2. **Tesseract + dữ liệu `vie`** đọc lại ảnh để lấy **chữ có dấu** cho lời đề, tiêu đề cột,
   mô tả. Chữ chỉ được thay khi bỏ dấu đi vẫn khớp với engine cơ sở, nên số liệu không bị
   đụng tới.

Sau đó app dựng lại bảng (nhận cột theo tiêu đề), tách các *Câu n*, kể cả bố cục **"bảng
bên"** (lời đề một bên, bảng một bên), giống khi đọc .docx. Kết quả **luôn** hiện trong
hộp thoại xem trước để soát lại.

| Thành phần | Có sẵn ở đâu |
|---|---|
| Dữ liệu `vie` + `eng` (`*.traineddata`) | `pertcpm/models/tessdata/` — đóng gói sẵn trong .exe và bộ cài |
| `tesseract.exe` | Bộ cài Setup mang theo, nếu máy build đã có Tesseract. Chạy từ mã nguồn: `install.ps1` tự cài, hoặc `winget install UB-Mannheim.TesseractOCR` |
| RapidOCR (tùy chọn, đọc bảng chắc hơn) | `requirements.txt` (Python ≤ 3.12) |

Kiểm tra: `python -m pertcpm.ingest.ocr --status`. Thử một ảnh:
`python -m pertcpm.ingest.ocr --image examples/de4_anh-qtdapm.png`.

Ảnh viết tay / mờ / chụp nghiêng: vào **Cài đặt → Đọc đề từ ảnh bằng → Claude**.

## Cấu hình Claude (tùy chọn)

Chỉ cần Claude cho *giải thích sâu hơn* và khi chọn *đọc ảnh bằng Claude*.
Mọi tính toán PERT / CPM / Gantt, đọc .docx và OCR ảnh đều chạy offline.

Có **hai đường gọi**, chọn trong **Cài đặt…** (lưu ở `config.local.json`, khoá `backend`):

| Backend | Cần gì | Tính tiền |
|---|---|---|
| **Claude Code CLI** | Máy đã cài **Claude Code** và đã đăng nhập (`claude` có trên PATH) | Dùng **gói thuê bao Claude Code** — **không trừ credit API** |
| **Anthropic API key** | `ANTHROPIC_API_KEY` (biến môi trường) hoặc key nhập trong Cài đặt | Trả theo lượng dùng — phải nạp credit ở console.anthropic.com |
| **Tự động** *(mặc định)* | — | Có CLI thì dùng CLI, không thì mới dùng API key |

> Khi gọi Claude Code CLI, app bỏ biến `ANTHROPIC_API_KEY` khỏi môi trường để CLI dùng
> phiên đăng nhập claude.ai thay vì key. Nếu CLI báo lỗi về `~\.claude\settings.json`,
> sửa quy tắc quyền bị báo trong file đó.
>
> Gói Claude Code và credit Console API là **hai thứ tính tiền riêng biệt**. Nếu
> gặp lỗi *"Your credit balance is too low"*, chuyển backend sang **Claude Code CLI**
> là hết — hoặc nạp credit ở Console.

Đường CLI chậm hơn API (~8s cho đọc ảnh, ~30–60s cho giải thích sâu) vì phải khởi
động tiến trình `claude` mỗi lần. Model dùng: `claude-sonnet-5`.

## Đóng gói .exe

Đóng app trước khi build, rồi chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1         # -> dist/PERT-CPM-Solver.exe
powershell -ExecutionPolicy Bypass -File .\build_installer.ps1   # -> dist/PERT-CPM-Solver-Setup-<phiên bản>.exe
```

Hướng dẫn đầy đủ (chuẩn bị thư viện, bộ cài, kiểm tra, lỗi thường gặp): xem [BUILD.md](BUILD.md).
Hướng dẫn cài cho người dùng: [INSTALL.md](INSTALL.md).

Máy chạy `.exe` không cần Python. Nhưng đọc ảnh / giải thích sâu vẫn cần
internet + một trong hai backend Claude (CLI đã đăng nhập, hoặc API key).

## Kiểm thử nhanh (không cần GUI)

```powershell
python -m pertcpm.core.solve examples/de1_dat-lich-kham.json --start-date 2026-09-08
python -m pertcpm.core.solve examples/de2_tmdt-noi-bo.json --aon-out aon.png --aoa-out aoa.png
python -m pytest            # trong .venv; chưa có pytest thì: python -m pip install pytest
```

Đề 1 → đường găng **A→B→D→F**, 23 ngày làm việc.
Đề 2 → đường găng **A→B→C→E→F→G**, 33 ngày, công việc D dự phòng 3;
sơ đồ AOA có 8 sự kiện và 1 công việc giả.
Đề 3 (`de3_hai-bai.json`) → 2 bài (đề 1 + đề 2); trong app dùng **Giải tất cả**,
dòng lệnh thì giải lần lượt từng bài.
Đề 4 (`de4_anh-qtdapm.png`, ảnh chụp đề) → OCR ra 2 câu: Câu 1 38 ngày (2 đường găng),
Câu 2 26 ngày (`tests/test_ocr_real.py`, chỉ chạy khi máy có Tesseract).

## Cấu trúc mã

```
pertcpm/
  core/    model, problem, pert, cpm, gantt, aon, aoa, msproject, solve, explain, export
                                                                ← tính toán + vẽ + xuất
  ingest/  parse_docx, parse_text, parse_image, ocr, ocr_layout  ← các đường nạp đề (+ OCR offline)
  llm/     client                                               ← cầu nối Claude (CLI hoặc API)
  ui/      main_window, input_panel, problem_list, import_dialog, result_panel, gantt_view,
           paste_dialog, settings_dialog, worker
```

Lõi tính toán port từ `~/.claude/skills/{pert-estimate,msproject-cpm}/scripts/`
— các script skill gốc **không bị sửa**.
