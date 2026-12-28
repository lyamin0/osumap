#ifndef BinaryDir
  #define BinaryDir "dist"
#endif

[Setup]
AppId=lyamin0.osumap
AppName=osumap
AppVersion=1.0.6
AppPublisher=lyamin0
AppPublisherURL=https://github.com/lyamin0/osumap
AppSupportURL=https://github.com/lyamin0/osumap/issues
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\osumap
DisableDirPage=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
WizardStyle=modern dynamic
SetupIconFile=assets\osumap.ico
UninstallDisplayIcon={app}\osumap.exe
OutputDir=release
OutputBaseFilename=osumap-Setup
Compression=lzma2/fast
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#BinaryDir}\osumap.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}\licenses"
Source: "assets\fonts\*-OFL.txt"; DestDir: "{app}\licenses"

[Icons]
Name: "{userprograms}\osumap"; Filename: "{app}\osumap.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\osumap"; Filename: "{app}\osumap.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\osumap.exe"; Description: "{cm:LaunchProgram,osumap}"; Flags: nowait postinstall skipifsilent
