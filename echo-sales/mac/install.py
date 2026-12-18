"""Offline update. Never mutate the environment or the profile used by older releases."""
import ctypes, os, sys, shutil, subprocess, tempfile, venv, uuid, sysconfig, fcntl
from pathlib import Path
from runtime import BASE, SPEAKER, CACHE
HERE=Path(__file__).resolve().parent
RUNTIME=BASE/'runtime'
APP=Path.home()/'Applications'/'Echo Sales.app'
FILES=('app.js','engine.js','local.js','pcm.js','index.html','sales.txt','server.py','voices.py','seller.py','runtime.py','launch.sh','repair.py','README.txt','CHECKS.txt')

clone=getattr(ctypes.CDLL(None),'clonefile',None)
def copy_local(src,dst):
    # Prefer filesystem clones. A regular local copy works on other filesystems.
    if clone is not None and clone(os.fsencode(src),os.fsencode(dst),0)==0:return dst
    return shutil.copy2(src,dst)

def validate(py):
    subprocess.run([str(py),'-B','-E','-s','-c','import numpy, mlx_whisper, mlx_lm, sherpa_onnx, huggingface_hub'],check=True)

def build_env(stage):
    venv.EnvBuilder(with_pip=False,symlinks=True).create(stage)
    source=Path(sysconfig.get_path('purelib')).resolve()
    dest=stage/source.relative_to(Path(sys.prefix).resolve())
    shutil.copytree(source,dest,dirs_exist_ok=True,symlinks=True,copy_function=copy_local,
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    validate(stage/'bin/python')

def migrate():
    if RUNTIME.exists():
        validate(RUNTIME/'bin/python')
    else:
        print('Ρύθμιση τοπικών βιβλιοθηκών μία φορά, χωρίς λήψη…',flush=True)
        with tempfile.TemporaryDirectory(dir=BASE) as td:
            staged=Path(td)/'runtime'
            build_env(staged)
            staged.rename(RUNTIME)
        validate(RUNTIME/'bin/python')
    if not (BASE/SPEAKER).is_file():
        choices=[Path(sys.prefix)/SPEAKER, RUNTIME/SPEAKER]
        for folder in ('Downloads',):
            choices.extend((Path.home()/folder).glob('Echo*/.venv/'+SPEAKER))
        for p in choices:
            if p.is_file() and p.stat().st_size>0:
                with tempfile.TemporaryDirectory(dir=BASE) as td:
                    dest=Path(td)/SPEAKER
                    copy_local(p,dest)
                    dest.replace(BASE/SPEAKER)
                break
    if not (BASE/'hub-location').exists() and CACHE.is_dir():
        (BASE/'hub-location').write_text(str(CACHE.resolve()))

def install():
    BASE.mkdir(parents=True,mode=0o700,exist_ok=True)
    with (BASE/'install.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        migrate()
        release=BASE/('v12-'+uuid.uuid4().hex)
        release.mkdir(mode=0o700)
        for f in FILES:shutil.copyfile(HERE/f,release/f)
        subprocess.run([str(RUNTIME/'bin/python'),'-B','-E','-s','-c','import server; print("Echo Sales · OK")'],cwd=release,check=True)
        APP.parent.mkdir(parents=True,exist_ok=True)
        if not APP.exists():
            with tempfile.TemporaryDirectory(dir=APP.parent) as tmp:
                out=Path(tmp)/'Echo Sales.app'
                subprocess.run(['/usr/bin/osacompile','-o',str(out),str(HERE/'launcher.applescript')],check=True)
                out.rename(APP)
            (BASE/'installed-launcher').write_text(str(APP))
        elif not (BASE/'installed-launcher').exists():
            raise SystemExit('Υπάρχει άλλη εφαρμογή Echo Sales.app στο ~/Applications. Δεν αντικαταστάθηκε.')
        tmp=BASE/('next-'+uuid.uuid4().hex)
        tmp.symlink_to(release)
        tmp.replace(BASE/'current')
    print('Εγκαταστάθηκε το Echo Sales στο ~/Applications. Τα παλιά αρχεία παρέμειναν στη θέση τους.',flush=True)
    subprocess.run(['/usr/bin/open','-R',str(APP)])
    subprocess.run(['/usr/bin/open',str(APP)],check=True)
if __name__=='__main__':install()
