#define AppName "SSH Manager"
#define AppVersion "1.0.2"
#define AppExeName "SSH Manager.exe"

[Setup]
AppId={{A2B4C6D8-E0F1-4234-9567-89ABCDEF0123}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Nirav Sutariya
DefaultDirName={localappdata}\Programs\SSH Manager
DefaultGroupName={#AppName}
OutputDir=..\dist\releases
OutputBaseFilename=SSH-Manager-Setup-{#AppVersion}
SetupIconFile=..\assets\icons\app.ico
UninstallDisplayIcon={app}\{#AppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\SSH Manager\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SSH Manager"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\SSH Manager"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch SSH Manager"; Flags: nowait postinstall skipifsilent
