#ifndef Version
  #error Supply /DVersion from pyproject.toml
#endif
[Setup]
AppId={{CD1D13F0-516B-4AB4-B9DB-EF0B94FF0464}
AppName=Scubadive
AppVersion={#Version}
AppPublisher=Forkbeard Labs
AppPublisherURL=https://github.com/forkbeard-labs/Scubadive
AppSupportURL=https://github.com/forkbeard-labs/Scubadive/issues
DefaultDirName={localappdata}\Programs\Scubadive
DefaultGroupName=Scubadive
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045
WizardStyle=modern
SetupIconFile=Scubadive.ico
UninstallDisplayIcon={app}\Scubadive.exe
OutputDir=..\..\dist
OutputBaseFilename=Scubadive-Setup-x64
Compression=lzma2/normal
SolidCompression=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\..\dist\Scubadive\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Scubadive"; Filename: "{app}\Scubadive.exe"
Name: "{group}\Scubadive with Ollama"; Filename: "{app}\Scubadive.exe"; Parameters: "--ollama"
Name: "{userdesktop}\Scubadive"; Filename: "{app}\Scubadive.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Scubadive.exe"; Description: "Launch Scubadive"; Flags: nowait postinstall skipifsilent
