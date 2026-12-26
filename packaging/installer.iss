; Makes Training-Tracker-Setup.exe. Needs /DVersion=x.y.z and the PyInstaller folder in dist.
; It installs for one user only, so it never asks for administrator rights.
[Setup]
AppId={{6B0B4B7E-3C53-4B7C-9E0F-2D1F5C1C7A41}
AppName=Training Tracker
AppVersion={#Version}
AppPublisher=Anshuman-Singh-14
AppPublisherURL=https://github.com/Anshuman-Singh-14/training-tracker
DefaultDirName={localappdata}\Programs\Training Tracker
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
SetupIconFile=..\src\training_tracker\icon.ico
UninstallDisplayIcon={app}\training-tracker.exe
OutputDir=..\dist
OutputBaseFilename=Training-Tracker-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktop; Description: "Put an icon on the desktop"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\training-tracker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Training Tracker"; Filename: "{app}\training-tracker.exe"
Name: "{userdesktop}\Training Tracker"; Filename: "{app}\training-tracker.exe"; Tasks: desktop

[Registry]
; Lets other programs, and Win+R, find the app by its name.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\training-tracker.exe"; ValueType: string; ValueData: "{app}\training-tracker.exe"; Flags: uninsdeletekey

[Run]
Filename: "{app}\training-tracker.exe"; Description: "Open Training Tracker"; Flags: postinstall nowait skipifsilent
