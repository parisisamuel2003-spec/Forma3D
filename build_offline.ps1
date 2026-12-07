$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Native-Ok { if ($LASTEXITCODE -ne 0) { throw "Comando falhou: $LASTEXITCODE" } }
$iscc = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe'
if (!(Test-Path $iscc)) { throw 'Instale Inno Setup 6.5.2 ou superior no computador de compilacao.' }
# Probe the compiler itself; Windows file metadata can incorrectly report 0.0.0.0.
$probe = Join-Path $env:TEMP 'forma3d-inno-probe.iss'
@'
#if Ver < EncodeVer(6,5,2)
  #error Inno Setup 6.5.2 or newer required.
#endif
[Setup]
AppName=Forma3D Probe
AppVersion=1.0
DefaultDirName={tmp}\Forma3DProbe
Uninstallable=no
Output=no
'@ | Set-Content -Path $probe -Encoding ASCII
Write-Host 'Validando compilador Inno Setup antes dos downloads.'
& $iscc $probe
Native-Ok
Remove-Item $probe -ErrorAction SilentlyContinue

python -m pip install -r requirements.txt openskp==1.8.0 pyinstaller
Native-Ok
python -m unittest -v test_engine
Native-Ok
python -c "from engine import Spec,build,skp; s=Spec(); skp(s,build(s),'smoke.skp')"
Native-Ok
python -m PyInstaller --noconfirm --clean --onedir --windowed --name Forma3D --collect-all openskp --collect-all ezdxf --collect-all pymupdf app.py
Native-Ok
$root = (Resolve-Path dist\Forma3D).Path
$ai = Join-Path $root 'ai'
$tess = Join-Path $root 'tessdata'
New-Item -ItemType Directory -Force $tess | Out-Null
foreach ($name in @('eng.traineddata','por.traineddata','LICENSE')) {
  & curl.exe --fail --location --retry 3 --connect-timeout 30 --max-time 180 --output (Join-Path $tess $name) "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/$name"
  Native-Ok
}
$env:FORMA3D_TESSDATA = $tess
python -c "from PIL import Image,ImageDraw,ImageFont; from vision import offline_ocr; im=Image.new('RGB',(1000,400),'white'); ImageDraw.Draw(im).text((100,100),'1200 mm',font=ImageFont.truetype('arial.ttf',64),fill='black'); assert '1200' in offline_ocr(im), 'OCR smoke failed'"
Native-Ok
$env:OLLAMA_MODELS = Join-Path $root 'models'
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_CONTEXT_LENGTH = '8192'
New-Item -ItemType Directory -Force $ai, $env:OLLAMA_MODELS | Out-Null
$release = Invoke-RestMethod 'https://api.github.com/repos/ollama/ollama/releases/latest'
$asset = $release.assets | Where-Object { $_.name -eq 'ollama-windows-amd64.zip' } | Select-Object -First 1
if (!$asset) { throw 'Distribuição portátil do Ollama não encontrada' }
$zip = Join-Path $env:TEMP 'forma3d-ollama.zip'
Write-Host "Baixando motor portátil: $($asset.name) - $($asset.size) bytes"
# Retry transient failures; resume partial downloads instead of starting from zero.
$downloaded = $false
for ($attempt=1; $attempt -le 4; $attempt++) {
  Write-Host "Tentativa $attempt de 4"
  & curl.exe --fail --location --connect-timeout 30 --max-time 1500 --speed-limit 10240 --speed-time 120 --continue-at - --output $zip $asset.browser_download_url
  $rc = $LASTEXITCODE
  if ((Test-Path $zip) -and (Get-Item $zip).Length -eq $asset.size) { $downloaded=$true; break }
  if ($rc -eq 33 -or $rc -eq 36) { Remove-Item $zip -ErrorAction SilentlyContinue }
  if ($attempt -lt 4) { Start-Sleep -Seconds 10 }
}
if (!$downloaded) { throw 'Download do motor incompleto após quatro tentativas.' }
Write-Host 'Download do motor concluído.'
if ($asset.digest -and $asset.digest.StartsWith('sha256:')) {
  if ((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne $asset.digest.Substring(7).ToLower()) { throw 'Checksum do motor inválido' }
}
Write-Host 'Extraindo motor portátil.'
Expand-Archive $zip -DestinationPath $ai -Force
Remove-Item $zip
# CPU-only build: omit optional GPU backend directories, retain all root CPU libraries.
$lib = Join-Path $ai 'lib\ollama'
if (Test-Path $lib) {
  Get-ChildItem -LiteralPath $lib -Directory | Where-Object { $_.Name -match '^(cuda_v\d|rocm_v\d|vulkan|mlx_cuda)' } | ForEach-Object {
    Write-Host "Removendo backend GPU opcional: $($_.Name)"
    Remove-Item -LiteralPath $_.FullName -Recurse -Force
  }
}
$exe = Join-Path $ai 'ollama.exe'
if (!(Test-Path $exe)) { throw 'Motor portátil ausente no pacote' }
$server = Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden -PassThru
try {
  $ready = $false
  for ($i=0;$i -lt 60;$i++) {
    try { Invoke-RestMethod 'http://127.0.0.1:11435/api/tags' -TimeoutSec 2 | Out-Null; $ready=$true; break } catch { Start-Sleep 2 }
  }
  if (!$ready) { throw 'Motor local não iniciou' }
  Write-Host 'Baixando modelo Qwen3.5 9B.'
  & $exe pull qwen3.5:9b-q4_K_M
  Native-Ok
  $tags = Invoke-RestMethod 'http://127.0.0.1:11435/api/tags'
  if (!($tags.models | Where-Object { $_.name -ieq 'qwen3.5:9b-q4_K_M' })) { throw 'Modelo ausente' }
  $tags | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $root 'modelo.json')
  $env:FORMA3D_BUILD_API = 'http://127.0.0.1:11435'
  python -c "import os, vision; from PIL import Image,ImageDraw,ImageFont; from engine import parse_geometry,skp,dxf; vision.endpoint=lambda:os.environ['FORMA3D_BUILD_API']; im=Image.new('RGB',(1000,700),'white'); d=ImageDraw.Draw(im); font=ImageFont.truetype('arial.ttf',32); d.rectangle((200,120,800,420),outline='black',width=3); d.text((330,65),'1200 mm',font=font,fill='black'); d.text((35,250),'600 mm',font=font,fill='black'); d.rectangle((200,510,800,519),outline='black',width=2); d.text((350,530),'18 mm',font=font,fill='black'); d.text((200,5),'PAINEL - uma chapa retangular',font=font,fill='black'); d.text((200,430),'VISTA SUPERIOR',font=font,fill='black'); d.text((200,590),'VISTA FRONTAL',font=font,fill='black'); data=vision.analyze(im,'',''); s,p,q,w=parse_geometry(data); assert s is not None and len(p)==1 and all(abs(a-b)<0.5 for a,b in zip(p[0].size,(1200,600,18))); skp(s,p,'ai_smoke.skp'); dxf(s,p,'ai_smoke.dxf',faces=True)"
  if ($LASTEXITCODE -ne 0 -and $env:FORMA3D_CLEAN_QA -eq '1') {
    Write-Warning 'A inferência 9B não passou neste executor. Continuando a verificação isolada do instalador e OCR; não é aprovação do modo IA.'
    'failed' | Set-Content clean_qa_ai.txt -Encoding ASCII
  } else {
    Native-Ok
    if ($env:FORMA3D_CLEAN_QA -eq '1') { 'passed' | Set-Content clean_qa_ai.txt -Encoding ASCII }
  }
} finally {
  if (!$server.HasExited) { Stop-Process -Id $server.Id -Force }
}
if (Test-Path (Join-Path $root 'bootstrap.flag')) { throw 'Pacote offline nao pode conter bootstrap.flag' }
Copy-Item README.md (Join-Path $root 'LEIA-ME.txt')
$payloadBytes = (Get-ChildItem -LiteralPath $root -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Host "Tamanho do pacote antes da compressao: $payloadBytes bytes"
# Full offline release: publish only after installation verification.
Write-Host 'Compactando instalador offline em volumes locais.'
# Keep the executable small; all BIN slices are supplied alongside it.
# Never reuse stale installer files from an earlier build.
Remove-Item output\Forma3D_Offline* -Force -ErrorAction SilentlyContinue
& $iscc /DSpanPayload=1 installer.iss
Native-Ok
$installer = Get-Item output\Forma3D_Offline.exe
$volumes = @(Get-ChildItem output\Forma3D_Offline*.bin -File | Sort-Object Name)
if ($volumes.Count -eq 0) { throw 'Instalador em volumes sem arquivos BIN' }
$packageFiles = @($installer) + $volumes
foreach ($file in $packageFiles) {
  if ($file.Length -le 0 -or $file.Length -gt 2100000000) { throw "Tamanho invalido: $($file.Name) ($($file.Length) bytes)" }
  Write-Host "Pacote: $($file.Name) ($($file.Length) bytes)"
}
$hashes = foreach ($file in $packageFiles) {
  $hash = Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256
  "$($hash.Hash.ToLowerInvariant())  $($file.Name)"
}
$hashes | Set-Content output\Forma3D_Offline_SHA256.txt -Encoding ASCII
$hashes | ForEach-Object { Write-Host $_ }
$installed = Join-Path $env:TEMP ('Forma3D-Offline-Verify-' + [guid]::NewGuid().ToString('N'))
$installLog = Join-Path $env:TEMP ('Forma3D-Install-' + [guid]::NewGuid().ToString('N') + '.log')
$installArgs = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /DIR="{0}" /LOG="{1}"' -f $installed,$installLog
try {
  $install = Start-Process -FilePath $installer.FullName -WorkingDirectory $installer.DirectoryName -ArgumentList $installArgs -Wait -PassThru
  if ($install.ExitCode -ne 0) { throw "Instalacao de teste falhou: $($install.ExitCode)" }
} finally {
  if (Test-Path -LiteralPath $installLog) {
    Write-Host '--- Log do instalador (ultimas 200 linhas) ---'
    Get-Content -LiteralPath $installLog -Tail 200 | ForEach-Object { Write-Host $_ }
  } else {
    Write-Warning 'Inno Setup nao criou log; a falha pode ter ocorrido antes da inicializacao do instalador.'
  }
}
foreach ($required in @('Forma3D.exe','ai\ollama.exe','models\manifests','models\blobs','tessdata\eng.traineddata','tessdata\por.traineddata')) {
  if (!(Test-Path (Join-Path $installed $required))) { throw "Componente ausente apos instalar: $required" }
}
if (Test-Path (Join-Path $installed 'bootstrap.flag')) { throw 'Instalacao nao e offline' }
# Verify installed model blobs and manifests match the payload that passed inference.
foreach ($file in (Get-ChildItem (Join-Path $root 'models') -Recurse -File)) {
  $relative = $file.FullName.Substring($root.Length + 1)
  $target = Join-Path $installed $relative
  if (!(Test-Path -LiteralPath $target -PathType Leaf)) { throw "Arquivo do modelo ausente: $relative" }
  if ((Get-Item -LiteralPath $target).Length -ne $file.Length) { throw "Tamanho do modelo divergente: $relative" }
  if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash) { throw "Checksum do modelo divergente: $relative" }
}
if ((Get-FileHash -LiteralPath (Join-Path $installed 'Forma3D.exe')).Hash -ne (Get-FileHash -LiteralPath (Join-Path $root 'Forma3D.exe')).Hash) { throw 'EXE instalado não corresponde ao build.' }
if ($env:FORMA3D_CLEAN_QA -eq '1') {
  python qa_first_use.py $installed (Join-Path $PSScriptRoot 'clean_qa_flow.json')
  Native-Ok
}
$program = Start-Process -FilePath (Join-Path $installed 'Forma3D.exe') -WorkingDirectory $installed -PassThru
Start-Sleep -Seconds 8
if ($program.HasExited) { throw "Aplicativo instalado encerrou inesperadamente: $($program.ExitCode)" }
Stop-Process -Id $program.Id -Force
@'
Forma3D - instalador completo offline para Windows x64
Extraia TODO o ZIP do GitHub para uma unica pasta.
Mantenha Forma3D_Offline.exe e TODOS os arquivos .bin juntos.
Execute Forma3D_Offline.exe; nao execute ou extraia os .bin separadamente.
O motor e o modelo de IA ja estao incluidos; a instalacao nao exige internet.
O arquivo SHA256.txt da distribuicao permite conferir a integridade do EXE e dos volumes.
'@ | Set-Content output\Forma3D_Offline_LEIA-ME.txt -Encoding UTF8
Write-Host 'Instalacao, integridade do modelo e abertura do aplicativo verificadas.'
