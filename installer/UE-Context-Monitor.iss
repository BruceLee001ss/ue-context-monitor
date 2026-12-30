; UE 续航 Windows installer (Inno Setup 6).
; Build with: python build_installer.py
#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric "0.0.0.0"
#endif

#define AppName "UE 续航"
#define AppExe "dist\UE-Context-Monitor\UE-Context-Monitor.exe"
#define AppPublisher "UE Context Monitor"
#define AppURL "https://github.com/BruceLee001ss/ue-context-monitor"

[Setup]
AppId={{EAE93CD9-CEB2-487C-98F5-C30B4F8E8687}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
DefaultDirName={localappdata}\Programs\UE-Context-Monitor
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} {#AppVersion}
SetupIconFile=..\assets\icon.ico
OutputDir=..\dist\installer
OutputBaseFilename=UE-Context-Monitor-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern dynamic
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
SetupLogging=yes
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} 安装程序
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
VersionInfoVersion={#AppVersionNumeric}

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："
Name: "codexplugins"; Description: "安装 Codex 插件（需要 Python 3.11+ 与 Codex Desktop/CLI）"; GroupDescription: "Codex 集成："

[Files]
Source: "..\dist\UE-Context-Monitor\*"; DestDir: "{app}\dist\UE-Context-Monitor"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\plugins\ue-context-monitor\*"; DestDir: "{app}\plugins\ue-context-monitor"; Excludes: "__pycache__,*.pyc,*.pyo"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\plugins\image-compressor\*"; DestDir: "{app}\plugins\image-compressor"; Excludes: "__pycache__,*.pyc,*.pyo"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\.agents\plugins\marketplace.json"; DestDir: "{app}\.agents\plugins"; Flags: ignoreversion
Source: "..\install.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\install.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\uninstall.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\uninstall.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\installer\codex_state.py"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "..\assets\icon.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}\dist\UE-Context-Monitor"; IconFilename: "{app}\{#AppExe}"
Name: "{group}\安装或修复 Codex 插件"; Filename: "{app}\install.cmd"; Parameters: "-NoShortcut"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExe}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}\dist\UE-Context-Monitor"; IconFilename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "启动 {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
procedure RunCodexIntegration();
var
  ResultCode: Integer;
  Started: Boolean;
  ShowMode: Integer;
begin
  if not WizardIsTaskSelected('codexplugins') then
    Exit;
  if not FileExists(ExpandConstant('{app}\install.ps1')) then
  begin
    Log('Codex integration skipped: install.ps1 not found');
    if not WizardSilent then
      MsgBox('安装包中缺少 install.ps1，无法安装 Codex 插件。', mbError, MB_OK);
    Exit;
  end;

  if WizardSilent then ShowMode := SW_HIDE else ShowMode := SW_SHOWNORMAL;
  Started := Exec(
    ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\install.ps1') + '" -NoShortcut',
    ExpandConstant('{app}'),
    ShowMode,
    ewWaitUntilTerminated,
    ResultCode
  );
  if (not Started) or (ResultCode <> 0) then
  begin
    Log('Codex integration setup failed: started=' + IntToStr(Ord(Started)) + ' exit=' + IntToStr(ResultCode));
    if not WizardSilent then
      MsgBox('原生 App 已安装，但 Codex 插件没有安装成功。请查看上一步的 PowerShell 输出；配置好 Python 与 Codex 后，可从开始菜单运行“安装或修复 Codex 插件”。', mbError, MB_OK);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RunCodexIntegration();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
  Started: Boolean;
begin
  if CurUninstallStep = usUninstall then
  begin
    if not FileExists(ExpandConstant('{app}\uninstall.ps1')) then
      Exit;
    Started := Exec(
      ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\uninstall.ps1') + '" -FromSetup -Quiet',
      ExpandConstant('{app}'),
      SW_HIDE,
      ewWaitUntilTerminated,
      ResultCode
    );
    if (not Started) or (ResultCode <> 0) then
    begin
      Log('Codex integration cleanup failed: started=' + IntToStr(Ord(Started)) + ' exit=' + IntToStr(ResultCode));
      if not UninstallSilent then
        MsgBox('应用已卸载，但 Codex 插件或本地 marketplace 没有完全清理。请完全退出 Codex 后重新运行卸载器，或在 Codex 中手动移除 local-tools 插件。', mbError, MB_OK);
    end;
  end;
end;
