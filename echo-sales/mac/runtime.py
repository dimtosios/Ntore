import os,sys,subprocess,fcntl,json,webbrowser
from pathlib import Path
HF_HUB_CACHE=os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE") or (Path(os.environ.get("HF_HOME") or (Path(os.environ.get("XDG_CACHE_HOME") or Path.home()/".cache")/"huggingface"))/"hub")
BASE=Path.home()/'Library'/'Application Support'/'EchoSales'
CACHE=Path(HF_HUB_CACHE)
SPEAKER='3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx'
REPOS={'Whisper':'mlx-community/whisper-large-v3-turbo','Small':'mlx-community/whisper-small-mlx','Qwen':'mlx-community/Qwen3-1.7B-4bit'}

def find_models():
    roots=[CACHE,Path.home()/'.cache/huggingface/hub']
    if (BASE/'hub-location').is_file():roots.insert(0,Path((BASE/'hub-location').read_text().strip()))
    found={}
    for name,repo in REPOS.items():
        for root in dict.fromkeys(roots):
            folder=root/('models--'+repo.replace('/','--'))/'snapshots'
            if not folder.is_dir():continue
            for p in sorted(folder.iterdir(),key=lambda x:x.stat().st_mtime,reverse=True):
                if not (p/'config.json').is_file():continue
                if name=='Qwen' and not (p/'tokenizer_config.json').is_file():continue
                if not any(w.is_file() and w.stat().st_size for pattern in ('*.safetensors','*.npz') for w in p.glob(pattern)):continue
                if any(w.is_symlink() and not w.exists() for w in p.iterdir()):continue
                found[name]=str(p);break
            if name in found:break
    return found

def show(port):
    url='http://127.0.0.1:'+str(int(port))
    if sys.platform=='darwin':
        if subprocess.run(['/usr/bin/open','-a','Google Chrome',url],stderr=subprocess.DEVNULL).returncode:
            subprocess.run(['/usr/bin/open',url])
    else:webbrowser.open(url)

def single_instance():
    BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
    handle=(BASE/'server.lock').open('a+')
    try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        handle.seek(0)
        port=handle.read().strip()
        if port.isdecimal():show(int(port))
        return None
    handle.seek(0);handle.truncate()
    return handle
