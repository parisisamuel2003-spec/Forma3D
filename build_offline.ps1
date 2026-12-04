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
$env:OLLAMA_MODELS = Join-Path $root 'models'
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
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
$exe = Join-Path $ai 'ollama.exe'
if (!(Test-Path $exe)) { throw 'Motor portátil ausente no pacote' }
$server = Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden -PassThru
try {
  $ready = $false
  for ($i=0;$i -lt 60;$i++) {
    try { Invoke-RestMethod 'http://127.0.0.1:11435/api/tags' -TimeoutSec 2 | Out-Null; $ready=$true; break } catch { Start-Sleep 2 }
  }
  if (!$ready) { throw 'Motor local não iniciou' }
  Write-Host 'Baixando modelo Qwen3.5 4B.'
  & $exe pull qwen3.5:4b-q4_K_M
  Native-Ok
  $tags = Invoke-RestMethod 'http://127.0.0.1:11435/api/tags'
  if (!($tags.models | Where-Object { $_.name -eq 'qwen3.5:4b-q4_K_M' })) { throw 'Modelo ausente' }
  $tags | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $root 'modelo.json')
  $env:FORMA3D_BUILD_API = 'http://127.0.0.1:11435'
  python -c "import os, vision; from PIL import Image,ImageDraw; from engine import parse_geometry,skp,dxf; vision.endpoint=lambda:os.environ['FORMA3D_BUILD_API']; im=Image.new('RGB',(1000,700),'white'); d=ImageDraw.Draw(im); d.rectangle((200,220,800,240),outline='black',width=3); d.text((220,180),'PAINEL 1200 x 600 x 18 mm - unica peca retangular',fill='black'); data=vision.analyze(im,'',''); s,p,q,w=parse_geometry(data); assert s is not None and len(p)==1 and all(abs(a-b)<0.5 for a,b in zip(p[0].size,(1200,600,18))); skp(s,p,'ai_smoke.skp'); dxf(s,p,'ai_smoke.dxf',faces=True)"
  Native-Ok
} finally {
  if (!$server.HasExited) { Stop-Process -Id $server.Id -Force }
}
Copy-Item README.md (Join-Path $root 'LEIA-ME.txt')
$payloadBytes = (Get-ChildItem -LiteralPath $root -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Host "Tamanho do pacote antes da compressao: $payloadBytes bytes"
Write-Host 'Compactando instalador offline.'
& $iscc installer.iss
Native-Ok
$installer = Get-Item output\Forma3D_Offline.exe
Write-Host "Instalador: $($installer.FullName) ($($installer.Length) bytes)"
Get-FileHash $installer.FullName -Algorithm SHA256 | Format-List
