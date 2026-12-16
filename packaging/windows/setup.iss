[Setup]
AppId={{8B628BB7-9E9A-4B8F-AB97-993C65915089}
AppName=ChemPipe
AppVersion=1.0.0
AppPublisher=ChemPipe contributors
AppPublisherURL=https://github.com/abdulrhmanrustom-prog/ChemPipe
DefaultDirName={localappdata}\Programs\ChemPipe
DefaultGroupName=ChemPipe
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os and not arm64
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.22000
SetupArchitecture=x64
DisableDirPage=auto
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
CreateUninstallRegKey=RegisterInSettings
AppMutex=Local\ChemPipe-Desktop-Session
SetupIconFile=ChemPipe.ico
UninstallDisplayIcon={app}\ChemPipe.ico
WizardStyle=modern
DisableWelcomePage=yes
DisableReadyPage=yes
DisableReadyMemo=yes
OutputDir={#Destination}
OutputBaseFilename=ChemPipe_Setup
Compression=lzma2/fast
SolidCompression=yes
VersionInfoVersion=1.0.0.0
VersionInfoDescription=ChemPipe Windows installer
CloseApplications=no
[Tasks]
Name: desktopicon; Description: "Create a ChemPipe desktop shortcut"
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{group}\ChemPipe"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-B ""{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\ChemPipe.ico"
Name: "{group}\Stop ChemPipe"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-B ""{app}\desktop.py"" --stop"; WorkingDir: "{app}"; IconFilename: "{app}\ChemPipe.ico"
Name: "{userdesktop}\ChemPipe"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-B ""{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\ChemPipe.ico"; Tasks: desktopicon
Name: "{group}\Uninstall ChemPipe"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: "-B ""{app}\desktop.py"""; WorkingDir: "{app}"; Description: "Open ChemPipe"; Flags: nowait postinstall skipifsilent

[Code]
function RegisterInSettings: Boolean;
begin
  Result := ExpandConstant('{param:SettingsRegistration|1}') <> '0';
end;
