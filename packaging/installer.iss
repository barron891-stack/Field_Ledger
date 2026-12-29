#define AppName "Field Ledger"
#define AppVersion "1.0.11"
#define AppExe "FieldLedger.exe"

[Setup]
AppId={{8F3C2A71-6B14-4E9A-9C2D-71A4B8E0F215}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=BarronDevWorks
AppPublisherURL=https://github.com/barron891-stack/Field_Ledger
VersionInfoCompany=BarronDevWorks
VersionInfoCopyright=Copyright (c) 2026 BarronDevWorks
VersionInfoDescription=Field Ledger Setup
VersionInfoProductName=Field Ledger
VersionInfoVersion=1.0.11
VersionInfoProductVersion=1.0.11
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UsePreviousAppDir=no
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=FieldLedgerSetup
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

[InstallDelete]
Type: files; Name: "{autodesktop}\PokeForce Wiki Grabber.lnk"
Type: files; Name: "{userprograms}\PokeForce Wiki Grabber\PokeForce Wiki Grabber.lnk"
Type: files; Name: "{userprograms}\PokeForce Wiki Grabber\Uninstall PokeForce Wiki Grabber.lnk"
Type: filesandordirs; Name: "{userprograms}\PokeForce Wiki Grabber"
Type: filesandordirs; Name: "{localappdata}\Programs\PokeForce Wiki Grabber"

[Files]
Source: "..\dist\FieldLedger\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent
