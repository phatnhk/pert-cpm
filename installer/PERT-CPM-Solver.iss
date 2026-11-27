; Bo cai dat PERT-CPM Solver (Inno Setup 6) — tạo PERT-CPM-Solver-Setup-<phiên bản>.exe
; Không biên dịch tay: chạy  powershell -ExecutionPolicy Bypass -File .\build_installer.ps1
; (script đó tự truyền /DAppVersion lấy từ pertcpm/__init__.py).
;
; Người dùng cuối chỉ cần bấm đúp file Setup: không cần quyền Administrator, không cần
; Python — file .exe của app đã gói sẵn Python + mọi thư viện.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "PERT-CPM Solver"
#define AppExe "PERT-CPM-Solver.exe"

[Setup]
; GUID cố định — ĐỪNG đổi, để bản mới cài đè/gỡ đúng bản cũ.
AppId={{8F3C2A51-6B7D-4E2A-9C1F-3D5E7A9B1C24}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
; Cài theo từng người dùng (%LOCALAPPDATA%\Programs) → không hỏi quyền Admin, và
; config.local.json ghi được ngay cạnh file .exe. Ai muốn cài cho mọi người dùng thì
; chọn ở hộp thoại đầu tiên (PrivilegesRequiredOverridesAllowed=dialog).
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=PERT-CPM-Solver-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
; Đang mở app khi cài bản mới → tự đề nghị đóng app
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng ngoài Desktop"; GroupDescription: "Biểu tượng:"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\examples\*.json"; DestDir: "{app}\examples"; Flags: ignoreversion
Source: "..\INSTALL.md"; DestDir: "{app}"; DestName: "HUONG-DAN-CAI-DAT.md"; Flags: ignoreversion
Source: "..\examples\*.png"; DestDir: "{app}\examples"; Flags: ignoreversion skipifsourcedoesntexist
; Dữ liệu OCR tiếng Việt + tiếng Anh (app tìm ở {app}\tessdata)
Source: "..\pertcpm\models\tessdata\*.traineddata"; DestDir: "{app}\tessdata"; Flags: ignoreversion skipifsourcedoesntexist
#ifdef TessDir
; Tesseract OCR (Apache 2.0) lấy từ máy build — app tìm ở {app}\tesseract\tesseract.exe
Source: "{#TessDir}\*"; DestDir: "{app}\tesseract"; Excludes: "tessdata\*,unins*,*.html,doc\*"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Mở {#AppName} ngay"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Xóa cấu hình (có thể chứa API key) khi gỡ cài đặt
Type: files; Name: "{app}\config.local.json"
Type: files; Name: "{app}\.pertcpm_write_test"
