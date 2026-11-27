# Cai moi truong chay PERT-CPM Solver TU MA NGUON tren mot may Windows moi.
#
#   powershell -ExecutionPolicy Bypass -File .\install.ps1            # cai Python (neu thieu) + thu vien
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Run       # cai xong mo app luon
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Build     # cai xong build dist\PERT-CPM-Solver.exe
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Installer # cai xong build ca bo cai Setup.exe
#
# Lam gi:
#   1. Tim Python 3.10+; chua co thi cai Python 3.12 cho rieng user nay (winget, hoac
#      tai bo cai tu python.org neu may khong co winget). Khong can quyen Admin.
#   2. Tao moi truong ao .venv trong thu muc du an (khong dung toi Python he thong).
#   3. Cai thu vien trong requirements.txt (+ pytest) roi chay kiem thu.
#   4. Cai Tesseract (winget) de OCR doc duoc dau tieng Viet; du lieu vie/eng co san
#      trong pertcpm\models\tessdata.
#   5. Tao file "Chay PERT-CPM Solver.cmd" de mo app bang cach bam dup.
#
# NGUOI DUNG CUOI KHONG CAN SCRIPT NAY: chi can file Setup.exe (hoac PERT-CPM-Solver.exe).
# Xem INSTALL.md.

param(
    [switch]$Run,
    [switch]$Build,
    [switch]$Installer,
    [switch]$NoTests,
    [switch]$NoTesseract     # khong tu cai Tesseract (OCR se khong co dau tieng Viet)
)

$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$PyVersion = "3.12"
$PyFallbackUrl = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"

function Step($msg) { Write-Host ""; Write-Host "== $msg ==" -ForegroundColor Cyan }
function Fail($msg) { Write-Host ""; Write-Host "LOI: $msg" -ForegroundColor Red; exit 1 }

function Refresh-Path {
    $m = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $u = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$m;$u"
}

# Tra ve lenh goi Python 3.10+ dung duoc (mang: exe + tham so), hoac $null.
# Bo qua "python.exe" gia cua Microsoft Store (WindowsApps) - no chi mo Store.
function Find-Python {
    $tries = @(@("py", "-$PyVersion"), @("py", "-3"), @("python"), @("python3"))
    foreach ($t in $tries) {
        $exe = $t[0]
        $cmd = Get-Command $exe -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        if ($cmd.Source -like "*\WindowsApps\*") { continue }
        $args_ = @()
        if ($t.Count -gt 1) { $args_ = $t[1..($t.Count - 1)] }
        $out = & $exe @args_ -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            $parts = "$out".Trim().Split(".")
            if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10) {
                return ,(@($exe) + $args_)
            }
        }
    }
    return $null
}

# ---------------------------------------------------------------------------
Step "1/4  Python"
$py = Find-Python
if (-not $py) {
    Write-Host "Chua co Python 3.10+ -> cai Python $PyVersion cho user hien tai..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id "Python.Python.$PyVersion" -e --scope user `
            --accept-source-agreements --accept-package-agreements
    } else {
        $tmp = Join-Path $env:TEMP "python-$PyVersion-setup.exe"
        Write-Host "Khong co winget -> tai $PyFallbackUrl"
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri $PyFallbackUrl -OutFile $tmp -UseBasicParsing
        } catch { Fail "Khong tai duoc bo cai Python: $_" }
        $p = Start-Process -FilePath $tmp -Wait -PassThru -ArgumentList `
            "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_launcher=1", "Include_test=0"
        if ($p.ExitCode -ne 0) { Fail "Bo cai Python tra ve ma loi $($p.ExitCode)." }
    }
    Refresh-Path
    $py = Find-Python
    if (-not $py) {
        Fail ("Da cai Python nhung PowerShell nay chua thay. Dong cua so, mo PowerShell MOI " +
              "roi chay lai install.ps1.")
    }
}
$pyExe = $py[0]
$pyArgs = @()
if ($py.Count -gt 1) { $pyArgs = $py[1..($py.Count - 1)] }
$ver = & $pyExe @pyArgs -c "import sys; print(sys.version.split()[0])"
Write-Host "Python $ver  ($($py -join ' '))"

# ---------------------------------------------------------------------------
Step "2/4  Moi truong ao .venv"
$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    & $pyExe @pyArgs -m venv .venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) { Fail "Khong tao duoc .venv." }
    Write-Host "Da tao .venv"
} else {
    Write-Host "Da co .venv - dung lai"
}

# ---------------------------------------------------------------------------
Step "3/4  Thu vien"
& $venvPy -m pip install --upgrade --disable-pip-version-check pip
& $venvPy -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "pip install -r requirements.txt that bai (kiem tra Internet / proxy)." }
& $venvPy -c "import PySide6, matplotlib, docx, lxml; print('Thu vien: OK')"
if ($LASTEXITCODE -ne 0) { Fail "Cai xong nhung van khong import duoc thu vien." }
& $venvPy -c "from pertcpm.ingest import ocr; ok, why = ocr.available(); print(why)"

if (-not $NoTests) {
    & $venvPy -m pip install --quiet --disable-pip-version-check pytest
    & $venvPy -m pytest -q tests
    if ($LASTEXITCODE -ne 0) { Write-Host "Canh bao: co kiem thu that bai (xem tren)." -ForegroundColor Yellow }
}

# ---------------------------------------------------------------------------
Step "OCR tieng Viet (Tesseract)"
$tessExe = $null
foreach ($c in @((Join-Path $env:ProgramFiles "Tesseract-OCR\tesseract.exe"),
                 (Join-Path ${env:ProgramFiles(x86)} "Tesseract-OCR\tesseract.exe"),
                 (Join-Path $env:LOCALAPPDATA "Programs\Tesseract-OCR\tesseract.exe"))) {
    if ($c -and (Test-Path $c)) { $tessExe = $c; break }
}
if (-not $tessExe) { $cmd = Get-Command tesseract -ErrorAction SilentlyContinue; if ($cmd) { $tessExe = $cmd.Source } }
if (-not $tessExe -and -not $NoTesseract) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Chua co Tesseract -> cai bang winget (Windows co the hoi quyen Admin)..."
        winget install --id UB-Mannheim.TesseractOCR -e --accept-source-agreements --accept-package-agreements
        $c = Join-Path $env:ProgramFiles "Tesseract-OCR\tesseract.exe"
        if (Test-Path $c) { $tessExe = $c }
    } else {
        Write-Host "Khong co winget: tai Tesseract tai https://github.com/UB-Mannheim/tesseract/wiki"
    }
}
if ($tessExe) { Write-Host "Tesseract: $tessExe" } else { Write-Host "Chua co Tesseract -> OCR van chay nhung chu KHONG co dau." -ForegroundColor Yellow }
& $venvPy -m pertcpm.ingest.ocr --status

# ---------------------------------------------------------------------------
Step "4/4  Loi tat chay app"
$launcher = Join-Path $PSScriptRoot "Chay PERT-CPM Solver.cmd"
@"
@echo off
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" run.py
"@ | Set-Content -Path $launcher -Encoding ASCII
Write-Host "Bam dup '$([IO.Path]::GetFileName($launcher))' de mo app."

if (Get-Command claude -ErrorAction SilentlyContinue) {
    Write-Host "Thay Claude Code CLI -> doc de tu anh / giai thich sau hon dung duoc (khong ton credit API)."
} else {
    Write-Host "Chua co Claude Code CLI: chi 'giai thich sau hon' can CLI hoac API key (xem INSTALL.md)."
    Write-Host "Doc de tu anh (OCR) va moi tinh toan PERT/CPM/Gantt/AON/AOA van chay offline."
}

if ($Build -or $Installer) {
    Step "Build"
    if ($Installer) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_installer.ps1") -Rebuild
    } else {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_exe.ps1")
    }
    if ($LASTEXITCODE -ne 0) { Fail "Build that bai." }
}

Write-Host ""
Write-Host "XONG." -ForegroundColor Green
if ($Run) { Start-Process -FilePath (Join-Path $PSScriptRoot ".venv\Scripts\pythonw.exe") -ArgumentList "run.py" -WorkingDirectory $PSScriptRoot }
