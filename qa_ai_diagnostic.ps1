$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Native-Ok { if ($LASTEXITCODE -ne 0) { throw "Comando falhou: $LASTEXITCODE" } }
python -m pip install -r requirements.txt openskp==1.8.0
Native-Ok
$root = Join-Path $env:RUNNER_TEMP 'forma3d-ai-diagnostic'
New-Item -ItemType Directory -Force $root | Out-Null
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
Write-Host "Ollama release: $($release.tag_name)"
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
  $env:FORMA3D_BUILD_API = 'http://127.0.0.1:11435'
  python -u qa_ai_diagnostic.py
  Native-Ok
} finally {
  if (!$server.HasExited) { Stop-Process -Id $server.Id -Force }
}
