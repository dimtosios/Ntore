"""One local seller template. Never store audio or individual sample embeddings."""
from pathlib import Path
import tempfile, os, json
import numpy as np

FILE=Path.home()/'Library'/'Application Support'/'EchoSales'/'seller.json'
MODEL='3dspeaker-eres2net-base-16k-v1'

def template(samples,dim):
    x=np.asarray(samples,dtype=np.float64)
    if x.shape!=(3,dim) or not np.isfinite(x).all():
        raise ValueError('invalid')
    if np.max(np.abs(np.linalg.norm(x,axis=1)-1))>.01:
        raise ValueError('invalid')
    similarity=(x @ x.T)[np.triu_indices(3,k=1)]
    if similarity.min()<.23 or similarity.mean()<.34:
        raise ValueError('inconsistent')
    center=x.mean(axis=0)
    # Leave an uncertain band. Enrollment contains no negative examples.
    return dict(model=MODEL,vector=(center/np.linalg.norm(center)).tolist(),
                threshold=float(np.clip(similarity.mean()*.74,.33,.56)))

def save(samples,dim):
    obj=template(samples,dim)
    FILE.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    write(obj)

def write(obj):
    fd,path=tempfile.mkstemp(dir=FILE.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(obj,f,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path,FILE)
    finally:
        Path(path).unlink(missing_ok=True)

def read(dim):
    try:
        if FILE.is_symlink() or FILE.stat().st_size>100000:return None
        obj=json.loads(FILE.read_text())
        v=np.asarray(obj['vector'],dtype=float)
        if (obj['model']==MODEL and v.shape==(dim,) and
            abs(np.linalg.norm(v)-1)<.01 and .30<=obj['threshold']<=.56):
            return v,float(obj['threshold'])
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        pass
    return None

def score(v):
    ref=read(len(v)) if v else None
    if ref is None:return {'role':-1}
    center,limit=ref
    value=float(center@v)
    low=min(.21,limit-.16)
    return dict(score=value,high=limit,low=low,role=1 if value>=limit else 0 if value<low else -1)

def classify(v):return score(v)['role']

def calibrate(vectors,dim):
    ref=read(dim)
    x=np.asarray(vectors,dtype=float)
    if ref is None or x.shape!=(5,dim) or not np.isfinite(x).all():return 'retry'
    if np.max(np.abs(np.linalg.norm(x,axis=1)-1))>.01:return 'retry'
    center,limit=ref
    scores=x@center
    if np.median(scores)<.32 or sum(scores>=.26)<4:return 'retry'
    baseline=json.loads(FILE.read_text()).get('baseline',limit)
    threshold=float(np.clip(np.quantile(scores,.25)-.04,max(.30,baseline-.12),baseline))
    write(dict(model=MODEL,vector=center.tolist(),threshold=threshold,baseline=baseline))
    return 'ok'

def delete():
    FILE.unlink(missing_ok=True)
