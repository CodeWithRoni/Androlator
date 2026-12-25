[Setup]
AppId=Androlator.Desktop.x64
AppName=Androlator
AppVersion=0.3.0
AppVerName=Androlator 0.3.0 Draft
DefaultDirName={localappdata}\Programs\Androlator
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
DisableProgramGroupPage=yes
OutputDir=..\..\installer
#ifdef Offline
OutputBaseFilename=Androlator-Offline-x64
InfoBeforeFile=offline.txt
#else
OutputBaseFilename=Androlator-Setup-x64
InfoBeforeFile=preview.txt
#endif
UninstallDisplayIcon={app}\Androlator.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\..\dist\*"; Excludes: "\runtime\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef Offline
Source: "{#RuntimeRoot}\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{userprograms}\Androlator"; Filename: "{app}\Androlator.exe"
Name: "{userdesktop}\Androlator"; Filename: "{app}\Androlator.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Androlator.exe"; Description: "Open Androlator"; Flags: nowait postinstall skipifsilent
