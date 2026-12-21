#define AppName "PokeForce Wiki Grabber"
#define AppVersion "1.0.4"
#define AppExe "PokeForceGrabber.exe"

[Setup]
AppId={{8F3C2A71-6B14-4E9A-9C2D-71A4B8E0F215}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=BarronDevWorks
AppPublisherURL=https://github.com/barron891-stack/PokeForce_Grabber
VersionInfoCompany=BarronDevWorks
VersionInfoCopyright=Copyright (c) 2026 BarronDevWorks
VersionInfoDescription=PokeForce Wiki Grabber Setup
VersionInfoProductName=PokeForce Wiki Grabber
VersionInfoVersion=1.0.4
VersionInfoProductVersion=1.0.4
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=PokeForceWikiGrabberSetup
SetupIconFile=grabber.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: checkedonce

[Files]
Source: "..\dist\PokeForceGrabber\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent
