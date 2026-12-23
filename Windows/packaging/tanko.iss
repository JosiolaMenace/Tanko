; Tankō's installer (Inno Setup 6), from the dist\Tanko folder built by PyInstaller. build.ps1 runs it.
; Installs for the current user only, without administrator rights. Uninstalling keeps the reading progress (%APPDATA%\Tanko).

#ifndef AppVersion
  #define AppVersion "2.2.0"
#endif

[Setup]
AppId={{B7A0E1D4-52C9-4B0F-9A63-1E8D7C4F2A95}
AppName=Tankō
AppVersion={#AppVersion}
AppVerName=Tankō {#AppVersion}
AppPublisher=JosiolaMenace
AppPublisherURL=https://github.com/JosiolaMenace/Tanko
AppSupportURL=https://github.com/JosiolaMenace/Tanko/issues
AppUpdatesURL=https://github.com/JosiolaMenace/Tanko/releases
AppCopyright=Copyright (C) 2026 JosiolaMenace, GPL-3.0-or-later
DefaultDirName={autopf}\Tanko
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=Tanko-{#AppVersion}-windows-setup
SetupIconFile=tanko.ico
UninstallDisplayIcon={app}\Tanko.exe
UninstallDisplayName=Tankō
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; an update never leaves libraries of the previous version behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Tanko\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Tankō"; Filename: "{app}\Tanko.exe"; WorkingDir: "{app}"; AppUserModelID: "JosiolaMenace.Tanko"
Name: "{autodesktop}\Tankō"; Filename: "{app}\Tanko.exe"; WorkingDir: "{app}"; AppUserModelID: "JosiolaMenace.Tanko"; Tasks: desktopicon

[Registry]
; offered in "Open with" for the files it reads, without taking over any of them
Root: HKA; Subkey: "Software\Classes\Applications\Tanko.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Tankō"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\Tanko.exe\shell\open\command"; ValueType: string; ValueData: """{app}\Tanko.exe"" ""%1"""
#define Kind(str e) "Root: HKA; Subkey: ""Software\Classes\Applications\Tanko.exe\SupportedTypes""; ValueType: string; ValueName: ""." + e + """; ValueData: """""
#emit Kind("cbz")
#emit Kind("cbr")
#emit Kind("cb7")
#emit Kind("cbt")
#emit Kind("zip")
#emit Kind("rar")
#emit Kind("7z")
#emit Kind("pdf")
#emit Kind("epub")

[Run]
Filename: "{app}\Tanko.exe"; Description: "{cm:LaunchProgram,Tankō}"; Flags: nowait postinstall skipifsilent
