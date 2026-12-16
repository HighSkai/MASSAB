; MASSAB's installer, built by installer\build.ps1 with Inno Setup 6.
;
; It installs for the current user only, so it never asks for admin rights:
;   %LOCALAPPDATA%\Programs\MASSAB   the program and its own Python, replaced by each update
;   %LOCALAPPDATA%\MASSAB            settings and the AI, which MASSAB writes; updates leave them alone
;
; MASSAB's updater runs this quietly with /RELAUNCH=1 (open MASSAB again after)
; or /RELAUNCH=0 (installing as MASSAB closes).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef StageDir
  #define StageDir "..\build\stage"
#endif
#define Launcher "{app}\runtime\pythonw.exe"
; Inno wants the quotes around the script's path doubled inside its own quotes.
#define LaunchArgs '"""{app}\app\gui.py"""'

[Setup]
AppId={{8C1B6F3E-6F2B-4E1C-9A53-6A0B9C1F2D47}
AppName=MASSAB
AppVersion={#AppVersion}
AppVerName=MASSAB {#AppVersion}
AppPublisher=HighSkai
AppPublisherURL=https://github.com/HighSkai/MASSAB
AppSupportURL=https://github.com/HighSkai/MASSAB/issues
AppUpdatesURL=https://github.com/HighSkai/MASSAB/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\MASSAB
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=MASSAB-Setup-{#AppVersion}
SetupIconFile=..\app\massab.ico
UninstallDisplayIcon={app}\app\massab.ico
UninstallDisplayName=MASSAB
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Put a MASSAB shortcut on the desktop"; Flags: unchecked

[InstallDelete]
; An update replaces the program outright, so nothing an older version had lingers.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"

[Files]
Source: "{#StageDir}\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; The same AppUserModelID the window uses, so the pinned shortcut and the window share one taskbar button.
Name: "{userprograms}\MASSAB"; Filename: "{#Launcher}"; Parameters: {#LaunchArgs}; WorkingDir: "{app}"; IconFilename: "{app}\app\massab.ico"; AppUserModelID: "MASSAB.App"; Comment: "Reads Roblox stream codes and riddles"
Name: "{userdesktop}\MASSAB"; Filename: "{#Launcher}"; Parameters: {#LaunchArgs}; WorkingDir: "{app}"; IconFilename: "{app}\app\massab.ico"; AppUserModelID: "MASSAB.App"; Tasks: desktopicon

[Run]
Filename: "{#Launcher}"; Parameters: {#LaunchArgs}; WorkingDir: "{app}"; Description: "Open MASSAB"; Flags: nowait postinstall skipifsilent
Filename: "{#Launcher}"; Parameters: {#LaunchArgs}; WorkingDir: "{app}"; Flags: nowait; Check: Relaunch

[UninstallDelete]
; Python writes __pycache__ folders as MASSAB runs; they go too.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"

[Code]
const
  InstanceMutex = 'MASSAB.App.Running';

function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;

function InitializeSetup: Boolean;
var
  Waited: Integer;
begin
  { Started by MASSAB's updater: MASSAB is closing, so give it a moment to finish. }
  if ExpandConstant('{param:relaunch|none}') <> 'none' then
  begin
    Waited := 0;
    while CheckForMutexes(InstanceMutex) and (Waited < 20000) do
    begin
      Sleep(250);
      Waited := Waited + 250;
    end;
  end;
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Data := ExpandConstant('{localappdata}\MASSAB');
    if DirExists(Data) and not UninstallSilent then
      if MsgBox('Also delete your MASSAB settings and the downloaded AI (about 3 GB)?' + #13#10 + #13#10 +
                'Keep them if you will install MASSAB again.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;
