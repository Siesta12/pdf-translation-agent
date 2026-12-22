; Inno Setup 6 安装程序脚本（在 Windows 上编译）
#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif

#define MyAppName "论文双语翻译"
#define MyAppExeName "PDFTranslator.exe"

[Setup]
AppId={{2D7F5B6D-6F2E-4B3A-9C1F-0E9F9A2C4D31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=PDFTranslationAgent
DefaultDirName={code:GetDefaultDir}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=PDFTranslator-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=..\backend\app\ui\assets\app_icon.ico
LicenseFile=..\LICENSE
SetupLogging=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: unchecked

[Files]
Source: "..\dist\PDFTranslator\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "运行 {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
function GetDriveType(lpRootPathName: String): UINT;
  external 'GetDriveTypeW@kernel32.dll stdcall';

function GetDefaultDir(Param: String): String;
var
  I: Integer;
  Root: String;
begin
  for I := Ord('D') to Ord('Z') do
  begin
    Root := Chr(I) + ':\';
    if GetDriveType(Root) = 3 then
    begin
      Result := Root + 'PDFTranslator';
      Exit;
    end;
  end;
  Result := ExpandConstant('{sd}\PDFTranslator');
end;
