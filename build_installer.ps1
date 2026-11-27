# Tao bo cai dat PERT-CPM-Solver-Setup-<phien ban>.exe (Inno Setup 6).
#
# Chay:   powershell -ExecutionPolicy Bypass -File .\build_installer.ps1
#         powershell -ExecutionPolicy Bypass -File .\build_installer.ps1 -Rebuild   # build lai .exe truoc
#
# Ket qua: dist\PERT-CPM-Solver-Setup-<phien ban>.exe
# Nguoi dung chi can bam dup file Setup do: khong can Python, khong can quyen Admin.
#
# Chi MAY BUILD can Inno Setup. Chua co thi script thu cai bang winget (Windows 10/11).

param(
    [switch]$Rebuild,        # build lai dist\PERT-CPM-Solver.exe truoc khi dong goi
    [switch]$NoInstallInno   # khong tu cai Inno Setup neu thieu
)

$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

# 1) File .exe cua app
$exe = Join-Path $PSScriptRoot "dist\PERT-CPM-Solver.exe"
if ($Rebuild -or -not (Test-Path $exe)) {
    Write-Host "== Build dist\PERT-CPM-Solver.exe =="
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_exe.ps1")
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $exe)) { Write-Host "Build .exe that bai."; exit 1 }
} else {
    Write-Host "Dung file da co: $exe  (them -Rebuild de build lai)"
}

# 2) Phien ban lay tu pertcpm\__init__.py
$init = Get-Content (Join-Path $PSScriptRoot "pertcpm\__init__.py") -Raw
if ($init -match '__version__\s*=\s*"([^"]+)"') { $ver = $Matches[1] } else { $ver = "0.0.0" }
Write-Host "Phien ban: $ver"

# 3) Tim trinh bien dich Inno Setup (ISCC.exe)
function Find-Iscc {
    $cands = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    foreach ($c in $cands) { if ($c -and (Test-Path $c)) { return $c } }
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$iscc = Find-Iscc
if (-not $iscc -and -not $NoInstallInno) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Chua co Inno Setup - dang cai bang winget..."
        winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements
        $iscc = Find-Iscc
    }
}
if (-not $iscc) {
    Write-Host ""
    Write-Host "Khong tim thay Inno Setup 6 (ISCC.exe)."
    Write-Host "Cai tu https://jrsoftware.org/isdl.php  (hoac: winget install JRSoftware.InnoSetup)"
    Write-Host "roi chay lai script nay."
    exit 1
}
Write-Host "Inno Setup: $iscc"

# 4) Tesseract (de dong goi kem bo cai -> may dich doc anh CO DAU, khong can cai gi them)
$tessDir = $null
foreach ($c in @((Join-Path $env:ProgramFiles "Tesseract-OCR"),
                 (Join-Path ${env:ProgramFiles(x86)} "Tesseract-OCR"),
                 (Join-Path $env:LOCALAPPDATA "Programs\Tesseract-OCR"))) {
    if ($c -and (Test-Path (Join-Path $c "tesseract.exe"))) { $tessDir = $c; break }
}
$isccArgs = @("/DAppVersion=$ver")
if ($tessDir) {
    Write-Host "Dong goi kem Tesseract: $tessDir"
    $isccArgs += "/DTessDir=$tessDir"
} else {
    Write-Host "Canh bao: may build chua co Tesseract -> bo cai KHONG kem OCR co dau tieng Viet."
    Write-Host "          Cai: winget install UB-Mannheim.TesseractOCR  roi build lai."
}

# 5) Bien dich bo cai
$iss = Join-Path $PSScriptRoot "installer\PERT-CPM-Solver.iss"
& $iscc @isccArgs $iss
if ($LASTEXITCODE -ne 0) { Write-Host "Inno Setup bao loi."; exit 1 }

$setup = Join-Path $PSScriptRoot ("dist\PERT-CPM-Solver-Setup-{0}.exe" -f $ver)
if (Test-Path $setup) {
    $mb = [math]::Round((Get-Item $setup).Length / 1MB, 1)
    Write-Host ""
    Write-Host "Xong. Bo cai: $setup  ($mb MB)"
    Write-Host "Gui file nay sang may khac -> bam dup -> Next -> Install. Khong can cai Python."
} else {
    Write-Host "Khong thay file Setup o $setup - xem log cua Inno Setup phia tren."
    exit 1
}
