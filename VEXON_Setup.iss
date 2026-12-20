#define MyAppName "VEXON"
#define MyAppVersion "1.0.1"
#define MyAppExeName "VEXON.exe"

[Setup]
AppId={{B7E3A291-5C42-4D81-9F26-8A6B2E71C430}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\VEXON
DefaultGroupName=VEXON
OutputDir=installer
OutputBaseFilename=VEXON-Setup
SetupIconFile=vexon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
CloseApplications=yes
UninstallDisplayIcon={app}\VEXON.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "dist\VEXON\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "OllamaSetup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "install_model.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "vexon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\VEXON"; Filename: "{app}\VEXON.exe"
Name: "{autodesktop}\VEXON"; Filename: "{app}\VEXON.exe"; Tasks: desktopicon
; Lets users download or add an AI model later (VEXON points them here)
Name: "{autoprograms}\VEXON Model Setup"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install_model.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\vexon.ico"; Comment: "Download or add an AI model for VEXON"

[Run]
; Install Ollama for the REAL user (not the elevated admin account)
Filename: "{tmp}\OllamaSetup.exe"; Parameters: "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES"; StatusMsg: "Installing Ollama..."; Flags: waituntilterminated runasoriginaluser; Check: not IsOllamaInstalled

Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install_model.ps1"""; StatusMsg: "Configuring Ollama and downloading the VEXON AI model..."; Flags: waituntilterminated runasoriginaluser

; Start VEXON as the normal user, not elevated
Filename: "{app}\VEXON.exe"; Description: "Launch VEXON"; Flags: postinstall nowait skipifsilent runasoriginaluser

[Code]
function IsOllamaInstalled: Boolean;
begin
  Result :=
    FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe')) or
    FileExists(ExpandConstant('{autopf}\Ollama\ollama.exe'));
end;

{ VEXON's window needs the Microsoft Edge WebView2 Runtime. }
function IsWebView2Installed: Boolean;
var
  WebViewVersion: String;
begin
  Result :=
    (RegQueryStringValue(HKLM32,
       'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
       'pv', WebViewVersion) or
     RegQueryStringValue(HKCU,
       'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
       'pv', WebViewVersion))
    and (WebViewVersion <> '') and (WebViewVersion <> '0.0.0.0');
end;

function InitializeSetup: Boolean;
begin
  Result := True;
  if not IsWebView2Installed then
    MsgBox('VEXON needs the Microsoft Edge WebView2 Runtime to show its window. ' +
           'It comes with Windows 11 and up-to-date Windows 10. If VEXON does not ' +
           'open after setup, install it from:' + #13#10 +
           'https://developer.microsoft.com/microsoft-edge/webview2/',
           mbInformation, MB_OK);
end;
