[Setup]
AppId=Androlator.Desktop.x64
AppName=Androlator
AppVersion=0.2.0
AppVerName=Androlator 0.2.0 Preview
DefaultDirName={localappdata}\Programs\Androlator
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
DisableProgramGroupPage=yes
OutputDir=..\..\installer
OutputBaseFilename=Androlator-Setup-x64
UninstallDisplayIcon={app}\Androlator.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
InfoBeforeFile=preview.txt

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\..\dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Androlator"; Filename: "{app}\Androlator.exe"
Name: "{userdesktop}\Androlator"; Filename: "{app}\Androlator.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Androlator.exe"; Description: "Open Androlator"; Flags: nowait postinstall skipifsilent
