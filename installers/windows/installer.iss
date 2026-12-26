; Установщик для Windows. Собирает его build.py: он передаёт сюда Name, AppId и Version
; из config.py и готовую папку с программой. Своих вопросов установщик не задаёт:
; одна кнопка «Установить», значки в «Пуске» и на рабочем столе.
;
; Настройки человека лежат в %APPDATA%, здесь о них нет ни строчки: обновление
; и удаление их не трогают.

[Setup]
; по этому номеру Windows узнаёт программу при обновлении, менять его нельзя
AppId={{64AB5838-51C5-45D6-BAF0-D3B3F7D839B6}
AppName={#Name}
AppVersion={#Version}
AppPublisher=Antoni
UninstallDisplayName={#Name}
UninstallDisplayIcon={app}\{#Name}.exe
; без прав администратора: программа ляжет в папку самого человека
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#Name}
DisableDirPage=yes
DisableProgramGroupPage=yes
; эту метку создаёт открытая программа (system.py): установщик попросит её закрыть
AppMutex={#AppId}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile=..\..\web\common\icon.ico
OutputDir=..\..\dist
OutputBaseFilename={#Name}-Setup
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[InstallDelete]
; файлы прошлой версии, которых в новой может уже не быть
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licenses"

[Files]
Source: "..\..\dist\{#Name}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Name}.exe"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Name}.exe"

[Run]
Filename: "{app}\{#Name}.exe"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent
