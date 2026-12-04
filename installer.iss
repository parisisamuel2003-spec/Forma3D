#if Ver < EncodeVer(6,5,2)
  #error Inno Setup 6.5.2 or newer is required for the single-file installer.
#endif
[Setup]
AppId=Forma3D.Offline.05
AppName=Forma3D
AppVersion=0.5.0
DefaultDirName={localappdata}\Programs\Forma3D05
DefaultGroupName=Forma3D 0.5
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=output
OutputBaseFilename=Forma3D_Offline
Compression=lzma2/fast
SolidCompression=no
#ifdef SpanPayload
DiskSpanning=yes
DiskSliceSize=2100000000
SlicesPerDisk=10
#else
DiskSpanning=no
#endif
WizardStyle=modern
UninstallDisplayIcon={app}\Forma3D.exe
[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
[Files]
Source: "dist\Forma3D\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Forma3D"; Filename: "{app}\Forma3D.exe"
Name: "{autodesktop}\Forma3D 0.5"; Filename: "{app}\Forma3D.exe"
[Run]
Filename: "{app}\Forma3D.exe"; Description: "Abrir Forma3D"; Flags: postinstall nowait skipifsilent
