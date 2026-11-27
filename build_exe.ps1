# Dong goi PERT-CPM Solver thanh mot file .exe (Windows).
# Chay:     powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
# Ket qua:  dist\PERT-CPM-Solver.exe  (da gom san Python + moi thu vien, may dich KHONG can cai gi)
# Muon tao bo cai Setup.exe: chay tiep .\build_installer.ps1

# "Continue" (khong phai "Stop"): Windows PowerShell 5.1 coi stderr cua lenh ngoai
# (pip, python) la loi va dung script. Moi buoc tu kiem tra $LASTEXITCODE.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

# Uu tien Python trong .venv (do install.ps1 tao); khong co thi dung python tren PATH.
$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPy) { $py = $venvPy } else { $py = "python" }
Write-Host "Dung Python: $py"

# Kiem tra du thu vien TRUOC khi build. Thieu PySide6 thi PyInstaller van build
# "thanh cong" nhung ra file ~44 MB va khong mo duoc giao dien.
& $py -c "import PySide6, matplotlib, docx, lxml" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "THIEU THU VIEN. Chay truoc:  powershell -ExecutionPolicy Bypass -File .\install.ps1"
    Write-Host "(hoac: $py -m pip install -r requirements.txt)"
    exit 1
}
& $py -c "import anthropic" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Canh bao: chua cai 'anthropic' -> backend 'Anthropic API key' se khong dung duoc trong .exe."
}

# OCR offline cho "Mo anh": gom model cua RapidOCR (config.yaml + *.onnx) va winrt.
$ocrArgs = @()
& $py -c "import rapidocr_onnxruntime" 2>$null
if ($LASTEXITCODE -eq 0) { $ocrArgs += @("--collect-all", "rapidocr_onnxruntime") }
& $py -c "import winocr" 2>$null
if ($LASTEXITCODE -eq 0) { $ocrArgs += @("--collect-submodules", "winrt", "--hidden-import", "winocr") }
# Du lieu Tesseract (vie + eng) cho OCR co dau tieng Viet
if (Test-Path (Join-Path $PSScriptRoot "pertcpm\models\tessdata\vie.traineddata")) {
    $ocrArgs += @("--add-data", "pertcpm\models\tessdata;pertcpm\models\tessdata")
} else {
    Write-Host "Canh bao: thieu pertcpm\models\tessdata\vie.traineddata -> OCR se khong co dau tieng Viet."
}
if ($ocrArgs.Count -eq 0) {
    Write-Host "Canh bao: chua cai thu vien OCR -> 'Mo anh' trong .exe chi doc duoc bang Claude."
    Write-Host "          Cai: $py -m pip install -r requirements.txt"
}

& $py -m pip install --quiet --disable-pip-version-check pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Host "Khong cai duoc pyinstaller."; exit 1 }

# --collect-all matplotlib : gom mpl-data (font, style) - thieu la khong ve duoc.
# --collect-all anthropic  : SDK duoc import LAZY trong ham nen PyInstaller de bo sot;
#                            gom vao de backend "API key" cung dung duoc trong .exe.
# --exclude-module ...     : cat bot thu vien GUI khac khong dung toi.
& $py -m PyInstaller --noconfirm --clean --windowed --onefile `
    --name "PERT-CPM-Solver" `
    --collect-all matplotlib `
    --collect-all anthropic `
    --add-data "examples;examples" `
    --exclude-module tkinter `
    --exclude-module PyQt5 `
    --exclude-module PyQt6 `
    --exclude-module pytest `
    @ocrArgs `
    run.py
if ($LASTEXITCODE -ne 0) { Write-Host "PyInstaller that bai. (App dang mo? Dong app roi build lai.)"; exit 1 }

$exe = Join-Path $PSScriptRoot "dist\PERT-CPM-Solver.exe"
$mb = [math]::Round((Get-Item $exe).Length / 1MB, 1)

Write-Host ""
Write-Host "Xong. File: $exe  ($mb MB)"
if ($mb -lt 60) {
    Write-Host "CANH BAO: file nho bat thuong (ban dung ~85-100 MB) - co the thieu PySide6."
}
Write-Host ""
Write-Host "GHI CHU:"
Write-Host " - File .exe nay da gom san Python + thu vien: chep sang may khac la chay duoc."
Write-Host " - Muon co bo cai (Setup.exe, tao shortcut, go cai dat): .\build_installer.ps1"
Write-Host " - 'Mo anh' doc de bang OCR offline (mien phi). Chi 'giai thich sau hon'"
Write-Host "   (va doc anh bang Claude neu chon trong Cai dat) moi can Claude:"
Write-Host "     - Backend 'Claude Code CLI': may dich phai co Claude Code da dang nhap."
Write-Host "     - Hoac backend 'Anthropic API key': can ANTHROPIC_API_KEY + credit."
Write-Host " - config.local.json duoc luu CANH file .exe (neu ghi duoc), khong thi"
Write-Host "   lui ve %APPDATA%\PERT-CPM-Solver\. KHONG dong goi key vao .exe."
