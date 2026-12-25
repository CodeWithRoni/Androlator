; Inno Setup script. Build the program with PyInstaller first, then:
;   iscc /DVersion=1.0.0 installer\androlator.iss

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6E0C6C0B-5D3E-4B0F-9C57-0A7D2B1F6E31}
AppName=Androlator
AppVersion={#Version}
AppPublisher=CodeWithRoni
AppPublisherURL=https://github.com/CodeWithRoni/Androlator
DefaultDirName={autopf}\Androlator
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17134
OutputDir=..\dist
OutputBaseFilename=Androlator-Setup
SetupIconFile=..\androlator\assets\androlator.ico
UninstallDisplayIcon={app}\Androlator.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: hypervisor; Description: "Turn on Windows Hypervisor Platform. Phones need it. Windows asks for permission, and the computer must restart."
Name: desktopicon; Description: "Create a desktop shortcut"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Androlator\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Androlator"; Filename: "{app}\Androlator.exe"
Name: "{autodesktop}\Androlator"; Filename: "{app}\Androlator.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Androlator.exe"; Description: "Open Androlator"; Flags: nowait postinstall skipifsilent

[Code]
var
  Downloads: TInputOptionWizardPage;
  Terms: TInputOptionWizardPage;
  Link: TNewStaticText;
  RestartNeeded: Boolean;

procedure OpenTerms(Sender: TObject);
var
  Code: Integer;
begin
  ShellExec('open', 'https://developer.android.com/studio/terms', '', '',
    SW_SHOWNORMAL, ewNoWait, Code);
end;

procedure InitializeWizard;
begin
  Downloads := CreateInputOptionPage(wpSelectTasks, 'Choose what to download',
    'Everything is downloaded now, so Androlator works right after the installation.',
    'This needs internet and about 15 GB of free space on the Windows drive.', False, False);
  Downloads.Add('Android 15 (best for most games)');
  Downloads.Add('Android 14 (for apps that need the older version)');
  Downloads.Add('Root tools (Magisk, for rooting phones later)');
  Downloads.Values[0] := True;
  Downloads.Values[2] := True;

  Terms := CreateInputOptionPage(Downloads.ID, 'Android SDK license',
    'The emulator and Android come from Google.',
    'Read Google''s terms, then accept them to download Android.', False, False);
  Terms.Add('I accept the Android SDK license terms');
  Link := TNewStaticText.Create(Terms);
  Link.Parent := Terms.Surface;
  Link.Caption := 'https://developer.android.com/studio/terms';
  Link.Cursor := crHand;
  Link.Font.Color := clHotLight;
  Link.Font.Style := [fsUnderline];
  Link.Top := Terms.CheckListBox.Top + ScaleY(48);
  Terms.CheckListBox.Height := ScaleY(36);
  Link.OnClick := @OpenTerms;
end;

function WantsAndroid: Boolean;
begin
  Result := Downloads.Values[0] or Downloads.Values[1];
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = Terms.ID) and not WantsAndroid;
end;

function NextButtonClick(PageID: Integer): Boolean;
begin
  Result := True;
  if (PageID = Terms.ID) and not Terms.Values[0] and not WizardSilent then
  begin
    MsgBox('Accept the terms to continue, or go back and choose no Android version. ' +
      'You can also download Android later, in Androlator.', mbInformation, MB_OK);
    Result := False;
  end;
end;

procedure DownloadAndroid;
var
  Options: String;
  Code: Integer;
begin
  Options := '--install';
  if Downloads.Values[0] then Options := Options + ' --api 35';
  if Downloads.Values[1] then Options := Options + ' --api 34';
  if Downloads.Values[2] then Options := Options + ' --root-tools';
  WizardForm.StatusLabel.Caption := 'Downloading Android. This can take a while...';
  if not Exec(ExpandConstant('{app}\Androlator.exe'), Options, '', SW_SHOWNORMAL,
    ewWaitUntilTerminated, Code) or (Code <> 0) then
    MsgBox('Android was not fully downloaded. Open Androlator to finish it; ' +
      'the finished parts are kept.', mbInformation, MB_OK);
end;

procedure TurnOnHypervisor;
var
  Code: Integer;
begin
  WizardForm.StatusLabel.Caption := 'Turning on Windows Hypervisor Platform...';
  if ShellExec('runas', ExpandConstant('{sys}\dism.exe'),
    '/online /enable-feature /featurename:HypervisorPlatform /all /norestart', '',
    SW_SHOWMINIMIZED, ewWaitUntilTerminated, Code) then
    RestartNeeded := Code = 3010
  else
    Code := -1;
  if (Code <> 0) and (Code <> 3010) then
    MsgBox('Windows Hypervisor Platform was not turned on. You can do this later in ' +
      'Androlator, under Settings.', mbInformation, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep <> ssPostInstall) or WizardSilent then
    exit;
  if WizardIsTaskSelected('hypervisor') then
    TurnOnHypervisor;
  if WantsAndroid then
    DownloadAndroid;
end;

function NeedRestart: Boolean;
begin
  Result := RestartNeeded;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if (CurUninstallStep = usUninstall) and not UninstallSilent then
    if MsgBox('Also delete all your phones, with their apps and files, and the downloaded ' +
      'Android? This cannot be undone.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      Exec(ExpandConstant('{app}\Androlator.exe'), '--remove-data', '', SW_HIDE,
        ewWaitUntilTerminated, Code);
end;
