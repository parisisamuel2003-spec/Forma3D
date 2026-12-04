"""Start the packaged local AI lazily; never download models at runtime."""
import atexit, os, socket, subprocess, sys, time, urllib.request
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

def endpoint():
    global _process,_url
    root=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
    executable=root/'ai'/'ollama.exe'
    models=root/'models'
    if not executable.is_file():
        if getattr(sys,'frozen',False): raise RuntimeError('Motor offline ausente. Reinstale o pacote completo.')
        return 'http://127.0.0.1:11434'
    if not models.is_dir(): raise RuntimeError('Modelo offline ausente. Reinstale o pacote completo.')
    if _process is not None and _process.poll() is None: return _url
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    _url=f'http://127.0.0.1:{port}'
    env=os.environ.copy()
    env.update(OLLAMA_HOST=f'127.0.0.1:{port}',OLLAMA_MODELS=str(models),OLLAMA_NO_CLOUD='1',OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_CONTEXT_LENGTH='4096')
    _process=subprocess.Popen([str(executable),'serve'],cwd=str(executable.parent),env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(120):
        if _process.poll() is not None: break
        try:
            with opener.open(_url+'/api/tags',timeout=1): return _url
        except Exception: time.sleep(.5)
    stop()
    raise RuntimeError('Não foi possível iniciar o motor de IA offline.')
