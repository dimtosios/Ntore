"""Offline update. Never mutate the environment or the profile used by older releases."""
import time, re, ctypes, os, sys, shutil, subprocess, tempfile, venv, uuid, sysconfig, fcntl
from pathlib import Path
from runtime import BASE, SPEAKER, CACHE, valid_speaker
HERE=Path(__file__).resolve().parent
RUNTIME=BASE/'runtime'
APP=Path.home()/'Applications'/'Echo Sales.app'
FILES=('inference.py','app.js','engine.js','local.js','pcm.js','index.html','sales.txt','server.py','voices.py','seller.py','runtime.py','launch.sh','repair.py','README.txt','CHECKS.txt')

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
    usable=False
    if RUNTIME.exists():
        try:
            validate(RUNTIME/'bin/python')
            usable=True
        except (OSError,subprocess.CalledProcessError):
            if Path(sys.prefix).resolve()==RUNTIME.resolve():raise
    if not usable:
        print('Ρύθμιση τοπικών βιβλιοθηκών μία φορά, χωρίς λήψη…',flush=True)
        with tempfile.TemporaryDirectory(dir=BASE) as td:
            staged=Path(td)/'runtime'
            build_env(staged)
            backup=BASE/('runtime.broken-'+str(time.time_ns()))
            if RUNTIME.exists():RUNTIME.rename(backup)
            try:
                staged.rename(RUNTIME)
                validate(RUNTIME/'bin/python')
            except BaseException:
                if RUNTIME.exists():RUNTIME.rename(staged)
                if backup.exists():backup.rename(RUNTIME)
                raise
    if not valid_speaker(BASE/SPEAKER):
        choices=[Path(sys.prefix)/SPEAKER, RUNTIME/SPEAKER]
        for folder in ('Downloads',):
            choices.extend((Path.home()/folder).glob('Echo*/.venv/'+SPEAKER))
        for p in choices:
            if valid_speaker(p):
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
        with (BASE/'server.lock').open('a+') as handle:
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit('Το Echo λειτουργεί. Πάτησε «Έξοδος από Echo» και άνοιξε ξανά το Install.command.')
            install_locked()
    print('Το Echo Sales εγκαταστάθηκε στο ~/Applications.',flush=True)
    subprocess.run(['/usr/bin/open','-R',str(APP)])
    subprocess.run(['/usr/bin/open',str(APP)],check=True)

def install_locked():
        migrate()
        release=BASE/('v13-'+uuid.uuid4().hex)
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
        managed=sorted((p for p in BASE.iterdir() if re.fullmatch('v1[23]-[0-9a-f]{32}',p.name)
                        and p.is_dir() and not p.is_symlink() and (p/'server.py').is_file()
                        and (p/'launch.sh').is_file() and p!=release),key=lambda p:p.stat().st_mtime,reverse=True)
        for old in managed[1:]:
            if all(x.is_file() and x.name in FILES for x in old.iterdir()):shutil.rmtree(old)
if __name__=='__main__':install()
