; AzharYTD.iss — One-Click Professional Windows Installer
; Packages Azhar YouTube Video Downloader + yt-dlp + FFmpeg + QuickJS (zero prerequisites)

#define MyAppName "Azhar YouTube Video Downloader"
#define MyAppShortName "Azhar YTD"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "Azhar"
#define MyAppExeName "AzharYTD.exe"
#define BuildSource "..\release\AzharYTD-Portable"

[Setup]
AppId={{B4B4C6C8-6F2E-4B2C-9A5E-2C9B7A1DAZHR}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AzharYTD
DefaultGroupName={#MyAppName}
OutputDir=..\release
OutputBaseFilename=AzharYTD-Setup-{#MyAppVersion}
SetupIconFile=..\assets\azhar.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}

; Clean, Flexible Installer: default or custom install path + checked-by-default shortcuts
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=no
WizardStyle=modern
WizardResizable=no

; High compression & clean upgrades
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Shortcuts && Pinning:"
Name: "startmenuicon"; Description: "Add to &Start Menu"; GroupDescription: "Shortcuts && Pinning:"
Name: "taskbarpin"; Description: "Pin to &Taskbar (if supported by Windows)"; GroupDescription: "Shortcuts && Pinning:"

[Files]
Source: "{#BuildSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\assets\azhar.ico"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\assets\azhar.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
procedure TryShellPinVerb(const TargetDir, TargetFile, VerbKeyword: String);
var
  Shell, Folder, FolderItem, Verbs, Verb: Variant;
  I: Integer;
  VerbName: String;
begin
  try
    Shell := CreateOleObject('Shell.Application');
    Folder := Shell.NameSpace(TargetDir);
    if VarIsNull(Folder) or VarIsEmpty(Folder) then Exit;
    FolderItem := Folder.ParseName(TargetFile);
    if VarIsNull(FolderItem) or VarIsEmpty(FolderItem) then Exit;
    Verbs := FolderItem.Verbs;
    for I := 0 to Verbs.Count - 1 do
    begin
      Verb := Verbs.Item(I);
      VerbName := Lowercase(String(Verb.Name));
      StringChangeEx(VerbName, '&', '', True);
      if Pos(Lowercase(VerbKeyword), VerbName) > 0 then
      begin
        Verb.DoIt;
        Exit;
      end;
    end;
  except
    // Windows 10/11 may restrict programmatic pinning; fail silently without interrupting setup
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('taskbarpin') then
      TryShellPinVerb(ExpandConstant('{app}'), '{#MyAppExeName}', 'pin to taskbar');
    if WizardIsTaskSelected('startmenuicon') then
      TryShellPinVerb(ExpandConstant('{app}'), '{#MyAppExeName}', 'pin to start');
  end;
end;
