"""Portable integration checks. Substitute only Apple commands and model libraries."""
import sys, subprocess, os, zipfile, tempfile, shutil, numpy
from pathlib import Path
with tempfile.TemporaryDirectory(prefix='echo test ') as folder:
    home=Path(folder)
    env=dict(os.environ,HOME=folder,HF_HOME=str(home/'cache'))
    for key in ('HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE','VIRTUAL_ENV'):
        env.pop(key,None)
    app=home/'EchoSetup'
    with zipfile.ZipFile('dist/EchoSetup.zip') as z:z.extractall(home)
    prev=home/'Downloads'/'EchoMac 2'/'.venv'
    subprocess.run([sys.executable,'-m','venv','--without-pip',str(prev)],check=True)
    lib=next((prev/'lib').glob('python*/site-packages'))
    for mod in ('mlx_lm','mlx_whisper','huggingface_hub','sherpa_onnx'):
        (lib/(mod+'.py')).write_text('')
    sys.path.insert(0,str(app))
    sys.dont_write_bytecode=True
    from runtime import SPEAKER
    (prev/SPEAKER).write_bytes(b'simulated')
    for libname in ('numpy','numpy.libs'):
        src=Path(numpy.__file__).parent.parent/libname
        if src.exists():(lib/libname).symlink_to(src)
    fake=home/'bin';fake.mkdir()
    (fake/'uname').write_text('#!/bin/bash\necho arm64\n')
    (fake/'uname').chmod(0o755)
    env['PATH']=str(fake)+':'+env['PATH']
    # Replace osacompile/Finder actions where those tools cannot run.
    inst=app/'install.py'
    fakeCompile=fake/'osacompile'
    fakeCompile.write_text('#!/bin/bash\nmkdir "$2"\n')
    fakeCompile.chmod(0o755)
    inst.write_text(inst.read_text().replace('/usr/bin/osacompile',str(fakeCompile)).replace('/usr/bin/open','/bin/true'))
    inst.write_text(inst.read_text().replace("HERE=Path","valid_speaker=lambda p:p.is_file() and p.read_bytes()==b'simulated'\nHERE=Path"))
    base=home/'Library/Application Support/EchoSales'
    base.mkdir(parents=True)
    profile=base/'seller.json';profile.write_bytes(b'unchanged')
    def upgrade():
        subprocess.run(['bash','Install.command'],cwd=app,env=env,check=True)
    upgrade()
    old=(base/'current').resolve()
    assert (prev/SPEAKER).exists() and (base/SPEAKER).read_bytes()==b'simulated'
    assert profile.read_bytes()==b'unchanged'
    import fcntl
    with (base/'server.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        r=subprocess.run(['bash','Install.command'],cwd=app,env=env,capture_output=True,text=True)
        assert r.returncode and 'Έξοδος' in r.stderr and old==(base/'current').resolve()
    for foldername in ('Echo8','Echo 11','Echo11 (1)'):
        moved=home/'Downloads'/foldername/'.venv'
        moved.parent.mkdir()
        prev.rename(moved)
        prev=moved
        (base/'runtime/bin/python').unlink()
        upgrade()
        assert (base/'runtime/bin/python').exists()
    assert len(list(base.glob('runtime.broken-*')))==3
    assert len(list(base.glob('v13-*')))==2
    assert profile.read_bytes()==b'unchanged'
    print('Lock guard, folder variants, broken runtime recovery and managed version retention OK')
    prev.rename(home/'unavailable')
    py=base/'runtime/bin/python'
    stamp=(base/'runtime/pyvenv.cfg').stat().st_mtime_ns
    upgrade()
    assert old!=(base/'current').resolve()
    assert (base/'runtime/pyvenv.cfg').stat().st_mtime_ns==stamp
    print('Migration from EchoMac 2 without ready8, reinstallation after old environment removed, no runtime rewrite and profile unchanged OK',flush=True)
    code="""
import server,runtime,socket,subprocess,os
from pathlib import Path
def blocked(*a,**kw):raise AssertionError('unexpected network or subprocess')
socket.create_connection=socket.socket.connect=subprocess.run=blocked
assert os.environ['HF_HUB_OFFLINE']=='1'
assert runtime.find_models()=={}
server.initialize(['Whisper','Qwen'])
assert server.STATES['Whisper']==server.STATES['Qwen']=='λείπει'
for key in ('Whisper','Qwen'):
    path=runtime.CACHE/('models--'+runtime.REPOS[key].replace('/','--'))/'snapshots/abc'
    path.mkdir(parents=True)
    for f in ['config.json','tokenizer_config.json']:(path/f).write_text('{"ok":1}')
    header=b'{"w":{"data_offsets":[0,4]}}'
    good=len(header).to_bytes(8,'little')+header+b'data'
    w=path/'model.safetensors'
    w.write_bytes(good[:-1])
    assert not runtime.complete(path,key)
    w.write_bytes(good)
    if key=='Qwen':
        assert not runtime.complete(path,key)
        (path/'tokenizer.json').write_text('{"ok":1}')
        index=path/'model.safetensors.index.json'
        index.write_text('{"weight_map":{"a":"model.safetensors","b":"part.safetensors"}}')
        assert not runtime.complete(path,key)
        (path/'part.safetensors').write_bytes(good)
    assert runtime.complete(path,key)
assert not runtime.valid_speaker(runtime.BASE/runtime.SPEAKER)
server.valid_speaker=lambda p: True
assert set(runtime.find_models())=={'Whisper','Qwen'}
server.setup=lambda:None
server.load_brain=lambda:None
server.voices.setup=lambda:None
server.voices.check=lambda:512
server.initialize(list(server.STATES))
assert set(server.STATES.values())=={'έτοιμο'}
assert Path(server.backend).is_dir() and Path(server.brain_path).is_dir()
lock=runtime.single_instance()
lock.write('31415');lock.flush()
show=[]
runtime.show=show.append
assert runtime.single_instance() is None and show==[31415]
lock.close()
print('Offline missing and cached model branches, local paths and singleton OK')
"""
    subprocess.run([str(py),'-B','-E','-s','-c',code],check=True,cwd=base/'current',env=env)
