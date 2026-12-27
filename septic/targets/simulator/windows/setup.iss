#ifndef Acceptance
  #define ProductId "{{7647A50F-EB7F-49B6-8BFD-A824CA4942B7}"
  #define RegistryId "{7647A50F-EB7F-49B6-8BFD-A824CA4942B7}_is1"
  #define ProductGroup "Sun Chelan Shores Septic Simulator"
  #define DataSubdir "SunChelan\SepticSimulator"
#else
  #define ProductId "{{953E14E3-C021-4810-9916-E946DCFE6494}"
  #define RegistryId "{953E14E3-C021-4810-9916-E946DCFE6494}_is1"
  #define ProductGroup "Sun Chelan Shores Simulator Acceptance"
  #define DataSubdir "SunChelanBuild\SimulatorAcceptance"
#endif
; Per-user evaluation application; no WSL, Python installation, service or PATH change.
[Setup]
AppId={#ProductId}
AppName=Sun Chelan Shores Septic Simulator
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\Sun Chelan Shores Septic Simulator
DefaultGroupName={#ProductGroup}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Output}
OutputBaseFilename={#OutputName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableWelcomePage=no
AppPublisher=Sun Chelan Shores HOA
DisableProgramGroupPage=yes
CloseApplications=no
RestartApplications=no
UninstallDisplayName=Sun Chelan Shores Septic Simulator
[Messages]
WelcomeLabel1=Explore the Sun Chelan Shores Septic System
WelcomeLabel2=This demonstration introduces a proposed monitor for our shared septic system. It could send text messages when it notices trouble or signs of a developing problem.%n%nIt runs on this computer. It does not connect to the real septic system or send actual text messages.%n%nThe first visit explains the proposal, then lets you explore at your own pace. Watch a warning reach a virtual cellphone and try restoring pumping. You can leave the introduction anytime.
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Registry]
Root: HKCU; Subkey: "Software\SunChelan\SimulatorVersions\{#ProductId}_is1"; ValueType: dword; ValueName: "WindowsSimulatorVersion"; ValueData: "{#Version}"; Flags: uninsdeletevalue uninsdeletekeyifempty
[Icons]
Name: "{group}\Read Me First"; Filename: "{app}\Read Me First.txt"
Name: "{group}\Sun Chelan Shores Septic Simulator"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\targets\simulator\windows\launch.py"" --data-dir ""{localappdata}\{#DataSubdir}"""; WorkingDir: "{app}\app"
Name: "{group}\Septic Simulator (full)"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\targets\simulator\windows\launch.py"" --data-dir ""{localappdata}\{#DataSubdir}"" --page simulator"; WorkingDir: "{app}\app"
Name: "{group}\Stop Simulator"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\targets\simulator\windows\launch.py"" --data-dir ""{localappdata}\{#DataSubdir}"" --stop"; WorkingDir: "{app}\app"
Name: "{group}\Guides\HOA System and Operating Manual"; Filename: "{app}\app\docs\guides\hoa-system-operating-manual.pdf"
Name: "{group}\Guides\Monitor User Guide"; Filename: "{app}\app\docs\guides\monitor_guide.pdf"
Name: "{group}\Guides\Monitor Installation and Service Guide"; Filename: "{app}\app\docs\guides\monitor_service_guide.pdf"
Name: "{group}\Uninstall"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{code:DesktopShortcutName}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\targets\simulator\windows\launch.py"" --data-dir ""{localappdata}\{#DataSubdir}"""; WorkingDir: "{app}\app"
[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\targets\simulator\windows\launch.py"" --data-dir ""{localappdata}\{#DataSubdir}"""; Description: "Start exploring the septic system"; Flags: nowait postinstall skipifsilent
[Code]
var
  ExistingUninstaller, ExistingDirectory: String;
  ReplacementDone: Boolean;

// Only the registered copy of this product can be replaced; cancellation changes nothing.
function InitializeSetup(): Boolean;
var Current: Cardinal; Known: Boolean; Prompt: String;
begin
  Result := True;
  if RegQueryStringValue(HKCU64, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#RegistryId}', 'UninstallString', ExistingUninstaller) then begin
    RegQueryStringValue(HKCU64, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#RegistryId}', 'InstallLocation', ExistingDirectory);
    if ExistingDirectory = '' then
      RegQueryStringValue(HKCU64, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#RegistryId}', 'Inno Setup: App Path', ExistingDirectory);
    Current := 0;
    Known := RegQueryDWordValue(HKCU64, 'Software\SunChelan\SimulatorVersions\{#RegistryId}', 'WindowsSimulatorVersion', Current);
    if Known and (Current > StrToInt('{#Version}')) then
      Prompt := Format('Version %d is installed. Version {#Version} is older. Replace the installed version?', [Current])
    else if Known then
      Prompt := Format('Version %d is installed. Replace it with Version {#Version}?', [Current])
    else
      Prompt := 'The simulator is already installed. Replace it with Version {#Version}?';
    Prompt := Prompt + #13#10 + #13#10 + 'Your simulation settings and phone subscriptions will be kept.';
    Log(Prompt);
    if WizardSilent then
      Result := CompareText(ExpandConstant('{param:REPLACE|NO}'), 'YES') = 0
    else
      Result := MsgBox(Prompt, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
  end;
end;

// Retain the existing installation directory without another user decision.
procedure InitializeWizard();
begin
  if ExistingDirectory <> '' then WizardForm.DirEdit.Text := ExistingDirectory;
end;

// Stop only the owned simulation, never a general browser process.
function StopInstalledSimulator(): Boolean;
var Code: Integer;
begin
  Result := True;
  if FileExists(ExpandConstant('{app}\app\targets\simulator\windows\launch.py')) then
    Result := Exec(ExpandConstant('{app}\runtime\pythonw.exe'), '-X utf8 "' + ExpandConstant('{app}\app\targets\simulator\windows\launch.py') + '" --data-dir "' + ExpandConstant('{localappdata}\{#DataSubdir}') + '" --stop', '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

// Invoke the old uninstaller only after setup's final install approval.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code, Attempt: Integer; Filename: String;
begin
  Result := '';
  if not StopInstalledSimulator() then begin
    Result := 'The simulator is still running. Stop it and try setup again.'; Exit;
  end;
  if (ExistingUninstaller <> '') and not ReplacementDone then begin
    Filename := RemoveQuotes(ExistingUninstaller);
    if not FileExists(Filename) then begin
      Result := 'The installed uninstaller could not be found. Your settings have not been removed.'; Exit;
    end;
    if not Exec(Filename, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /PRESERVESTATE=YES', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then begin
      Result := 'The installed copy could not be removed. Your settings are kept. Try again after closing the simulator.'; Exit;
    end;
    for Attempt := 1 to 100 do begin
      if not FileExists(Filename) then Break;
      Sleep(100);
    end;
    if FileExists(Filename) then begin
      Result := 'The previous copy is still closing. Wait, then try setup again. Your settings are kept.'; Exit;
    end;
    ReplacementDone := True;
  end;
end;

// Never replace an unrelated development/user desktop shortcut.
function DesktopShortcutName(Param: String): String;
var Index: Integer; Base: String;
begin
  Base := '{#ProductGroup} (Windows)'; Result := Base; Index := 2;
  while FileExists(ExpandConstant('{autodesktop}\') + Result + '.lnk') do begin
    Result := Base + ' ' + IntToStr(Index); Index := Index + 1;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    if not StopInstalledSimulator() then RaiseException('Stop the simulator before uninstalling. Your settings are kept.');
  if (CurUninstallStep = usPostUninstall) and (CompareText(ExpandConstant('{param:PRESERVESTATE|NO}'), 'YES') <> 0) then
    if DirExists(ExpandConstant('{localappdata}\{#DataSubdir}')) then
      if not DelTree(ExpandConstant('{localappdata}\{#DataSubdir}'), True, True, True) then
        RaiseException('Simulator files were removed, but saved data could not be erased. Close the simulator and try again.');
end;
