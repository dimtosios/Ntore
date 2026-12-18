"""One explicitly selected missing model per run. Never invoked on startup."""
from pathlib import Path
import sys,tempfile,urllib.request
from runtime import BASE, REPOS, SPEAKER, find_models, CACHE

def repair(key):
    if key=='3D-Speaker':
        target=BASE/SPEAKER
        if not target.is_file():
            with tempfile.TemporaryDirectory(dir=BASE) as td:
                p=Path(td)/SPEAKER
                urllib.request.urlretrieve('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/'+SPEAKER,p)
                if p.stat().st_size<1000000:raise ValueError('incomplete')
                p.replace(target)
    elif key in ('Whisper','Qwen') and key not in find_models():
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id=REPOS[key],cache_dir=str(CACHE))
if __name__=='__main__':repair(sys.argv[1])
