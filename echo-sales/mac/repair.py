"""Only the explicitly selected component may access the network."""
from pathlib import Path
import sys,tempfile,urllib.request
from runtime import BASE,REPOS,SPEAKER,valid_speaker,roots,complete,weight_ok,json_object
def repair(key):
    if key=='3D-Speaker':
        target=BASE/SPEAKER
        if not valid_speaker(target):
            with tempfile.TemporaryDirectory(dir=BASE) as td:
                p=Path(td)/SPEAKER
                urllib.request.urlretrieve('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/'+SPEAKER,p)
                if not valid_speaker(p):raise ValueError('speaker checksum')
                p.replace(target)
    elif key in ('Whisper','Qwen'):
        from huggingface_hub import snapshot_download
        locations=roots()
        dest=next((x for x in locations if (x/('models--'+REPOS[key].replace('/','--'))).is_dir()),locations[0])
        p=snapshot_download(repo_id=REPOS[key],cache_dir=str(dest),force_download=False)
        folder=Path(p)
        if complete(folder,key):return
        # The Hub may reuse a cached file even if its payload was truncated.
        # Only retry demonstrably invalid files from this exact snapshot.
        from huggingface_hub import hf_hub_download
        def ensure(filename,check):
            if Path(filename).name!=filename:raise ValueError('invalid filename')
            try:
                if check(folder/filename):return
            except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):pass
            hf_hub_download(repo_id=REPOS[key],revision=folder.name,filename=filename,
                            cache_dir=str(dest),force_download=True)
        ensure('config.json',json_object)
        if key=='Qwen':
            ensure('tokenizer.json',json_object)
            ensure('tokenizer_config.json',json_object)
        indices=list(folder.glob('*.safetensors.index.json'))
        if indices:
            for index in indices:
                ensure(index.name,lambda p:json_object(p).get('weight_map'))
                for f in set(json_object(index)['weight_map'].values()):
                    if not f.endswith('.safetensors'):raise ValueError('invalid shard')
                    ensure(f,weight_ok)
        else:
            filename='weights.safetensors' if key=='Whisper' and (folder/'weights.safetensors').exists() else 'model.safetensors'
            ensure(filename,weight_ok)
        if not complete(folder,key):raise ValueError('invalid snapshot')
    else:raise ValueError('unknown component')
if __name__=='__main__':repair(sys.argv[1])
