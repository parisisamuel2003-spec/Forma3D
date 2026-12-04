"""Start the local AI on loopback; portable edition prepares it once with consent."""
import atexit, os, socket, subprocess, sys, time, urllib.request, json, hashlib, shutil, tempfile, zipfile
from pathlib import Path
_process=None
_url=None
def stop():
    global _process
    if _process is not None and _process.poll() is None:
        _process.terminate()
        try: _process.wait(timeout=5)
        except subprocess.TimeoutExpired: _process.kill()
atexit.register(stop)

MODEL='qwen3.5:9b-q4_K_M'
def app_root():
    return Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
def portable():
    return (app_root()/'bootstrap.flag').is_file()
def paths():
    root=app_root()
    if portable():
        root=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'Forma3D'/'local-ai-05'
    return root/'ai'/'ollama.exe',root/'models'
def needs_setup():
    if not portable(): return False
    exe,models=paths()
    return not exe.is_file() or not (models/'forma3d-model-9b-ready').is_file()
def prepare_runtime(executable):
    if executable.is_file(): return
    executable.parent.parent.mkdir(parents=True,exist_ok=True)
    headers={'User-Agent':'Forma3D-local-setup'}
    with urllib.request.urlopen(urllib.request.Request('https://api.github.com/repos/ollama/ollama/releases/latest',headers=headers),timeout=60) as response:
        release=json.load(response)
    asset=next((x for x in release['assets'] if x['name']=='ollama-windows-amd64.zip'),None)
    if asset is None: raise RuntimeError('Distribuição Windows do Ollama não encontrada.')
    with tempfile.TemporaryDirectory(dir=executable.parent.parent) as tmp:
        archive=Path(tmp)/'ollama.zip'; digest=hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(asset['browser_download_url'],headers=headers),timeout=120) as response, archive.open('wb') as out:
            while True:
                chunk=response.read(1024*1024)
                if not chunk: break
                out.write(chunk); digest.update(chunk)
        if archive.stat().st_size!=asset['size']: raise RuntimeError('Download do motor incompleto.')
        if (asset.get('digest') or '') and asset['digest'].startswith('sha256:') and digest.hexdigest()!=asset['digest'][7:]: raise RuntimeError('Checksum do motor inválido.')
        target=Path(tmp)/'extract'; target.mkdir()
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                if not (target/item.filename).resolve().is_relative_to(target.resolve()): raise RuntimeError('Arquivo ZIP inválido.')
            z.extractall(target)
        if not (target/'ollama.exe').is_file(): raise RuntimeError('Motor portátil ausente.')
        if executable.parent.exists(): shutil.rmtree(executable.parent)
        shutil.move(str(target),str(executable.parent))

def endpoint():
    global _process,_url
    executable,models=paths()
    if portable():
        prepare_runtime(executable)
        models.mkdir(parents=True,exist_ok=True)
    elif not executable.is_file():
        if getattr(sys,'frozen',False): raise RuntimeError('Motor offline ausente. Reinstale o pacote completo.')
        return 'http://127.0.0.1:11434'
    if not models.is_dir(): raise RuntimeError('Modelo offline ausente. Reinstale o pacote completo.')
    if _process is not None and _process.poll() is None: return _url
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    _url=f'http://127.0.0.1:{port}'
    env=os.environ.copy()
    env.update(OLLAMA_HOST=f'127.0.0.1:{port}',OLLAMA_MODELS=str(models),OLLAMA_NO_CLOUD='1',OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_CONTEXT_LENGTH='8192')
    _process=subprocess.Popen([str(executable),'serve'],cwd=str(executable.parent),env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ready=False
    for _ in range(120):
        if _process.poll() is not None: break
        try:
            with opener.open(_url+'/api/tags',timeout=1) as res: tags=json.load(res)
            ready=True; break
        except Exception: time.sleep(.5)
    if not ready: stop(); raise RuntimeError('Não foi possível iniciar o motor de IA offline.')
    if not any(str(x.get('name','')).casefold()==MODEL.casefold() for x in tags.get('models',[])):
        if not portable(): stop(); raise RuntimeError('Modelo local não encontrado no pacote offline.')
        try:
            subprocess.run([str(executable),'pull',MODEL],env=env,cwd=str(executable.parent),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=7200,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except Exception:
            stop(); raise RuntimeError('Falha no download inicial do modelo local. Confira internet e espaço livre e tente novamente.')
    if portable(): (models/'forma3d-model-9b-ready').touch()
    return _url
