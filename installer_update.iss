[Setup]
AppId=Forma3D.Offline.05.Update
AppName=Forma3D - Atualizacao
AppVersion=0.6.12
DefaultDirName={localappdata}\Programs\Forma3D05
UsePreviousAppDir=no
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Uninstallable=no
CreateUninstallRegKey=no
OutputDir=output
OutputBaseFilename=Forma3D_Atualizacao_0.6.12
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
WizardStyle=modern
[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
[Files]
Source: "dist\Forma3D\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Root: String;
begin
  Root := ExpandConstant('{app}');
  Result := '';
  if not FileExists(Root + '\Forma3D.exe') or
     not FileExists(Root + '\ai\ollama.exe') or
     not DirExists(Root + '\models\blobs') or
     not FileExists(Root + '\tessdata\por.traineddata') or
     not FileExists(Root + '\tessdata\eng.traineddata') or
     not FileExists(Root + '\models\manifests\registry.ollama.ai\library\qwen3.5\9b-q4_K_M') or
     FileExists(Root + '\bootstrap.flag') then
    Result := 'Selecione a pasta da instalacao completa Forma3D 0.5 com Qwen 9B. Esta atualizacao nao instala a IA.';
end;
