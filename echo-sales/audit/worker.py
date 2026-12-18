"""Contract checks with no downloads or model imports. Run after package.py."""
from pathlib import Path
import tempfile,sys,threading,socket,json,zipfile,types
from unittest.mock import patch

def queue_test():
    q=server.Scheduler()
    entered=threading.Event()
    release=threading.Event()
    def block(stop):
        entered.set()
        assert release.wait(3)
        return 'stale'
    active=q.submit('coach',block,'A',1)
    assert entered.wait(3)
    seen=[]
    def visit(name):
        def work(stop):
            seen.append((name,threading.get_ident()))
            return name
        return work
    dropped=q.submit('preview',visit('preview'),'A',3)
    valid=q.submit('preview',visit('other preview'),'B',2)
    old=q.submit('final',visit('cancelled session'),'C',1)
    q.cancel('C',True)
    conn,peer=socket.socketpair()
    abandoned=q.submit('final',visit('abandoned'),'D',1,conn)
    peer.close()
    final=q.submit('final',visit('final'),'A',3)
    outdated=q.submit('coach',visit('old revision'),'A',4)
    latest=q.submit('coach',visit('current revision'),'A',5)
    release.set()
    assert [f.result(4) for f in (active,dropped,old,abandoned,outdated)]==['']*5
    assert latest.result(4)=='current revision'
    assert [name for name,_ in seen]==['final','other preview','current revision']
    assert len(set(i for _,i in seen))==1
    conn.close()
    print('Single worker, priority, cancellation, disconnect, stale preview and revision OK')

def model_test():
    class FakeWhisper:
        def transcribe(self,x,**kw):
            assert kw['language']=='el' and 'βαρηκοΐας' in kw['initial_prompt']
            return dict(segments=[dict(text='Υπότιτλοι AUTHORWAVE'),dict(text='Θόρυβος',no_speech_prob=.92),dict(text='Θέλω δοκιμή')])
    server.whisper=FakeWhisper()
    server.backend='stub'
    assert server.transcribe(None)=='Θέλω δοκιμή'
    class Tokenizer:
        def apply_chat_template(self,items,**kw):
            turns=json.loads(items[-1]['content'])['διάλογος']
            assert len(turns)==6 and turns[0][0]=='3' and len(turns[-1][1])==160
            return [1,2,3,4]
    class Layer:
        offset=2
        def trim(self,n):
            self.offset-=n
            return n
    server.tokenizer=Tokenizer()
    server.model=None
    server.cache=[Layer()]
    server.prefix=[1,2]
    stopped=False
    def stream(*args,**kw):
        assert kw['prompt']==[3,4]
        kw['prompt_cache'][0].offset+=3
        yield types.SimpleNamespace(text='Πού')
        if stopped:raise AssertionError('ignored cancellation')
        yield types.SimpleNamespace(text=' θέλετε να τα δοκιμάσετε;')
        raise AssertionError('ignored end of question')
    server.generate=stream
    data={'διάλογος':[(i,'α'*400) for i in range(9)]}
    assert server.question(data)=='Πού θέλετε να τα δοκιμάσετε;'
    stopped=True
    assert server.question(data,lambda:server.cache[0].offset>2)==''
    assert server.cache[0].offset==2
    print('Greek ASR prompt and filtering, Qwen context, cache trimming and early stop OK')

def repair_test(tmp):
    folder=tmp/'snapshots'/'abc'
    folder.mkdir(parents=True)
    (folder/'config.json').write_text('{"ok":1}')
    (folder/'tokenizer_config.json').write_text('{"ok":1}')
    h=b'{"w":{"data_offsets":[0,4]}}'
    blob=len(h).to_bytes(8,'little')+h+b'data'
    (folder/'model.safetensors').write_bytes(blob[:-1])
    ops=[]
    def download(**kw):
        assert not kw['force_download']
        ops.append('snapshot')
        (folder/'tokenizer.json').write_text('{"ok":1}')
        return str(folder)
    def single(**kw):
        assert kw['force_download']
        ops.append(kw['filename'])
        (folder/kw['filename']).write_bytes(blob)
    hf=types.SimpleNamespace(snapshot_download=download,hf_hub_download=single)
    with patch.dict(sys.modules,{'huggingface_hub':hf}),patch.object(repair,'roots',lambda:[tmp]):
        repair.repair('Qwen')
        repair.repair('Qwen')
        assert ops==['snapshot','model.safetensors','snapshot']
    print('Explicit model repair fills missing files and selectively retries truncated weights OK')

with tempfile.TemporaryDirectory() as d:
    with zipfile.ZipFile('dist/EchoSetup.zip') as archive:archive.extractall(d)
    sys.path.insert(0,d+'/EchoSetup')
    import server,repair
    queue_test()
    model_test()
    repair_test(Path(d))
