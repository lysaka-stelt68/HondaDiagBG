; Inno Setup скрипт за HondaDiag BG
; Компилира се с:  ISCC.exe installer\HondaDiagBG.iss   (или чрез build.py)

#define MyAppName "HondaDiag BG"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "HondaDiag BG (open source, GPL-3.0)"
#define MyAppExeName "HondaDiagBG.exe"

[Setup]
AppId={{8B1C3B0E-2E0B-4D4B-9A87-6C5A1D8C0B11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=Диагностика на Honda през ELM327: OBD-II, живи данни, грешки, Honda модули (UDS)
DefaultDirName={autopf}\HondaDiag BG
DefaultGroupName=HondaDiag BG
DisableProgramGroupPage=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=HondaDiagBG-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoProductName={#MyAppName}
VersionInfoDescription=Инсталатор на {#MyAppName} {#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
MinVersion=10.0
DisableWelcomePage=no
LicenseFile=..\LICENSE.txt

[Languages]
Name: "bulgarian"; MessagesFile: "compiler:Languages\Bulgarian.isl"

[Tasks]
Name: "desktopicon"; Description: "Създай пряк път на работния плот"; GroupDescription: "Допълнителни икони:"; Flags: unchecked

[Files]
Source: "..\dist\HondaDiagBG\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; DestName: "README.md"; Flags: ignoreversion isreadme
Source: "..\docs\OPEN_SOURCE.md"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{group}\HondaDiag BG"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Ръководство (README)"; Filename: "{app}\README.md"
Name: "{group}\Деинсталирай HondaDiag BG"; Filename: "{uninstallexe}"
Name: "{autodesktop}\HondaDiag BG"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Стартирай HondaDiag BG"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
