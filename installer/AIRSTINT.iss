; Inno Setup 6 script for AIRSTINT.
; Compile with installer\README.md (ISCC.exe). Default input is the release folder made by scripts\build\release.ps1.

#ifndef AppVersion
  #define AppVersion "0.9.1"
#endif
#ifndef ReleaseDir
  #define ReleaseDir "..\.build\release\AIRSTINT-" + AppVersion
#endif

#define AppName "AIRSTINT"
#define AppExe "AIRSTINT.exe"

[Setup]
; Fixed GUID: never change it, or upgrades will install side by side.
AppId={{6E0B3C2A-9F4D-4A7E-B8C1-3D5F2A917E40}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=NMabel
AppPublisherURL=https://github.com/NMabel/AIRSTINT
AppSupportURL=https://github.com/NMabel/AIRSTINT/issues
AppUpdatesURL=https://github.com/NMabel/AIRSTINT/releases
AppComments=A virtual steering wheel for SteamVR racing games
; Per-user install: no admin for the app itself, and data written beside the exe works.
; Only the optional wheel service needs admin (it asks for it on its own).
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\.build\installer
OutputBaseFilename=AIRSTINT-Setup-{#AppVersion}
SetupIconFile=..\assets\branding\airstint\app.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName={#AppName}
VersionInfoCompany=NMabel

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"; GroupDescription: "Shortcuts:"; Flags: unchecked
Name: "wheelservice"; Description: "Install the AIRSTINT Wheel Service (needed for the racing wheel output). Windows asks for permission."; GroupDescription: "Optional components:"; Flags: unchecked

[Files]
; Everything in the release folder: the exe, SteamVR files, docs, licence, wheel-service\ and the wheel installer.
Source: "{#ReleaseDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
; Install-AIRSTINT-Wheel.cmd asks for elevation itself (UAC) and installs wheel-service\ into Program Files.
Filename: "{app}\Install-AIRSTINT-Wheel.cmd"; Description: "Install the AIRSTINT Wheel Service now"; Flags: shellexec postinstall skipifsilent waituntilterminated; Tasks: wheelservice
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
// Removes the wheel service before the app files go. It needs admin, so it runs with the "runas" verb.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStepType);
var
  ResultCode: Integer;
  Script: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    Script := ExpandConstant('{app}\wheel-service\Uninstall-Service.ps1');
    if FileExists(Script) then
    begin
      if not ShellExec('runas', 'powershell.exe',
        '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '"',
        '', SW_SHOW, ewWaitUntilTerminated, ResultCode) then
        MsgBox('The AIRSTINT Wheel Service could not be removed automatically. ' +
          'Run wheel-service\Uninstall-Service.ps1 as administrator.', mbError, MB_OK);
    end;
  end;
end;

; Data (settings, logs) created beside the exe is not deleted: the uninstaller only removes what the installer put there.
