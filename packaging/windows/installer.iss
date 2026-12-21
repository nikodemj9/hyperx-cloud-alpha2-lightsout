; Inno Setup script for the Windows installer (per-user, no admin rights needed).
; Build on Windows after PyInstaller has produced dist\hyperx-alpha2-lightsout.exe:
;   ISCC.exe /DAppVersion=0.2.0 packaging\windows\installer.iss
; Output: dist\hyperx-alpha2-lightsout-<version>-setup.exe

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#define AppName "HyperX Alpha 2 LightsOut"
#define AppExe "hyperx-alpha2-lightsout.exe"

[Setup]
; Keep this GUID: it identifies the app for upgrades and uninstall.
AppId={{6C3B1E9A-2F4D-4B8E-9A7C-5D1E0F2B8A34}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=nikodemj9
AppPublisherURL=https://github.com/nikodemj9/hyperx-cloud-alpha2-lightsout
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=hyperx-alpha2-lightsout-{#AppVersion}-setup
SetupIconFile=..\..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
; Close a running tray before replacing or removing the exe.
CloseApplications=yes
CloseApplicationsFilter=*.exe

[Tasks]
Name: "autostart"; Description: "Start the tray icon when I sign in to Windows"; GroupDescription: "Startup:"; Flags: checkedonce
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{#AppName} color settings"; Filename: "{app}\{#AppExe}"; Parameters: "--window"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Same value name and command as `hyperx-alpha2 autostart enable` (hyperx_alpha2/autostart.py).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HyperX Alpha 2 LightsOut"; ValueData: """{app}\{#AppExe}"" --tray"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "--tray"; Description: "Start the tray icon now"; Flags: nowait postinstall skipifsilent
