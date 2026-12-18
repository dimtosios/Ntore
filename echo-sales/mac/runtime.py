import os,sys,subprocess,fcntl,json,webbrowser
from pathlib import Path
HF_HUB_CACHE=os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE") or (Path(os.environ.get("HF_HOME") or (Path(os.environ.get("XDG_CACHE_HOME") or Path.home()/".cache")/"huggingface"))/"hub")
BASE=Path.home()/'Library'/'Application Support'/'EchoSales'
CACHE=Path(HF_HUB_CACHE)
SPEAKER='3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx'
REPOS={'Whisper':'mlx-community/whisper-large-v3-turbo','Small':'mlx-community/whisper-small-mlx','Qwen':'mlx-community/Qwen3-1.7B-4bit'}

import secrets,hashlib,time
SPEAKER_SHA='f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498'
def valid_speaker(path):
    if not path.is_file() or path.stat().st_size!=39593762:return False
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()==SPEAKER_SHA

def json_object(path):
    with path.open() as f:
        obj=json.load(f)
    if not obj or not isinstance(obj,dict):raise ValueError('invalid JSON')
    return obj

def weight_ok(path):
    # A complete safetensors payload ends at the final tensor's data offset.
    size=path.stat().st_size
    with path.open('rb') as f:
        n=int.from_bytes(f.read(8),'little')
        if not 2<n<=min(size-8,32000000):return False
        header=json.loads(f.read(n))
    ends=[v['data_offsets'][1] for k,v in header.items() if k!='__metadata__']
    return bool(ends) and max(ends)>0 and 8+n+max(ends)==size

def complete(p,name):
    try:
        json_object(p/'config.json')
        if name=='Qwen':
            json_object(p/'tokenizer_config.json')
            json_object(p/'tokenizer.json')
        indices=list(p.glob('*.safetensors.index.json'))
        if indices:
            parts={v for index in indices for v in json_object(index)['weight_map'].values()}
            return bool(parts) and all(Path(f).name==f and f.endswith('.safetensors') and weight_ok(p/f) for f in parts)
        if name=='Qwen':return weight_ok(p/'model.safetensors')
        return any(weight_ok(p/f) for f in ['weights.safetensors','model.safetensors'] if (p/f).exists())
    except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError,OverflowError):return False

def roots():
    paths=[CACHE,Path.home()/'.cache/huggingface/hub']
    try:paths.insert(0,Path((BASE/'hub-location').read_text().strip()))
    except OSError:pass
    return list(dict.fromkeys(paths))

def find_models():
    found={}
    for name,repo in REPOS.items():
        for root in roots():
            folder=root/('models--'+repo.replace('/','--'))/'snapshots'
            if not folder.is_dir():continue
            for p in sorted(folder.iterdir(),key=lambda x:x.stat().st_mtime,reverse=True):
                if complete(p,name):
                    found[name]=str(p);break
            if name in found:break
    return found

def show(port):
    # Send a fresh launch nonce only to the browser. The process consumes its hash once.
    token=secrets.token_urlsafe(32)
    proof=BASE/('launch-'+hashlib.sha256(token.encode()).hexdigest())
    with proof.open('x') as f:f.write(str(int(port)))
    url='http://127.0.0.1:'+str(int(port))+'/?t='+token
    if sys.platform=='darwin':
        if subprocess.run(['/usr/bin/open','-a','Google Chrome',url],stderr=subprocess.DEVNULL).returncode:
            subprocess.run(['/usr/bin/open',url])
    else:webbrowser.open(url)

def redeem(token,port):
    path=BASE/('launch-'+hashlib.sha256(token.encode()).hexdigest())
    try:
        if path.is_symlink() or time.time()-path.stat().st_mtime>60 or path.read_text()!=str(port):return False
        path.unlink()
        return True
    except OSError:return False

def single_instance():
    BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
    handle=(BASE/'server.lock').open('a+')
    try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        handle.seek(0)
        port=handle.read().strip()
        if port.isdecimal():show(int(port))
        return None
    for p in BASE.glob('launch-*'):
        if len(p.name)==71 and p.is_file():p.unlink(missing_ok=True)
    handle.seek(0);handle.truncate()
    return handle
