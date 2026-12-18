"""Contract checks use synthetic input, a strict Sherpa double and a loopback server."""
import sys,tempfile,zipfile,threading,urllib.request as http, json, numpy as np
from pathlib import Path
class Stream:
    def accept_waveform(self,sample_rate,waveform):
        assert sample_rate==16000 and waveform.dtype==np.float32 and len(waveform)>=12800
        self.buf=waveform
    def input_finished(self):self.finished=True
class Extractor:
    def create_stream(self):return Stream()
    def is_ready(self,s):return s.finished and len(s.buf)>0
    def compute(self,s):return [3.,4.]
with tempfile.TemporaryDirectory() as d:
    name=sys.argv[1]
    z=zipfile.ZipFile('dist/'+name+'.zip')
    assert not z.testzip()
    z.extractall(d)
    sys.path.insert(0,d+'/'+name)
    import server,voices
    import seller,runtime,hashlib,http.client as client
    from unittest.mock import patch
    runtime.BASE=server.BASE=Path(d)/'app data'
    runtime.BASE.mkdir()
    with patch.object(runtime.sys,'platform','linux'),patch.object(runtime.webbrowser,'open') as op:
        runtime.show(47821)
        link=op.call_args.args[0]
    assert runtime.redeem(link.split('=')[-1],47821)
    assert not runtime.redeem(link.split('=')[-1],47821)
    seller.FILE=Path(d)/'app data'/'seller.json'
    server.dim=2
    voices.extractor=Extractor()
    pcm=np.ones(32000,dtype=np.float32)
    assert np.allclose(voices.embed(pcm),[.6,.8])
    assert voices.check()==2
    server.transcribe=lambda x:'Δοκιμή'
    server.question=lambda d,*args:'Ποια ώρα σας εξυπηρετεί;'
    srv=server.bind_local()
    alt=server.bind_local(srv.server_port)
    assert alt.server_port>srv.server_port
    alt.server_close()
    server.host='127.0.0.1:'+str(srv.server_port)
    t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
    base='http://'+server.host
    def request(method,path,headers={}):
        conn=client.HTTPConnection(server.host,timeout=4)
        conn.request(method,path,headers=headers)
        res=conn.getresponse();res.read();conn.close()
        return res
    assert request('GET','/').status==403
    assert request('GET','/?t=wrong').status==403
    with patch.object(runtime.sys,'platform','linux'),patch.object(runtime.webbrowser,'open') as op:
        runtime.show(srv.server_port)
        path=op.call_args.args[0][len(base):]
    res=request('GET',path)
    assert res.status==303 and request('GET',path).status==403
    cookie=res.getheader('Set-Cookie')
    assert 'HttpOnly' in cookie and 'SameSite=Strict' in cookie
    headers={'Origin':base,'Cookie':cookie.split(';')[0]}
    assert request('POST','/exit',{'Origin':base}).status==403
    assert request('POST','/exit',{**headers,'Origin':'null'}).status==403
    assert request('POST','/exit',{**headers,'Content-Length':'bad'}).status==400
    def get(path):return http.urlopen(http.Request(base+path,headers=headers)).read()
    def post(path,body,extra={}):return http.urlopen(http.Request(base+path,body,headers={**headers,**extra}),timeout=4).read().decode()
    try:
        assert 'name=voice content="0"' in get('/').decode()
        try:post('/voice',pcm.tobytes());raise AssertionError()
        except http.HTTPError as ex:assert ex.code==503
        server.voice_ok=True
        page=get('/').decode()
        assert 'name=voice content="1"' in page and server.KEY not in page and 'local.js' in page and '?v=' not in page
        for f in ('local.js','pcm.js','app.js','engine.js'):assert get('/'+f)
        assert np.allclose(json.loads(post('/voice',pcm.tobytes())),[.6,.8])
        assert post('/speech',pcm.tobytes())=='Δοκιμή'
        assert post('/coach',b'{}')=='Ποια ώρα σας εξυπηρετεί;'
        assert 'name=seller content="0"' in page
        assert post('/mine',pcm.tobytes())=='-1'
        samples=json.dumps([[.6,.8],[.8,.6],[.6,.8]]).encode()
        assert post('/save-seller',samples)=='ok'
        assert seller.FILE.stat().st_mode & 0o777==0o600
        assert set(json.loads(seller.FILE.read_text()))=={'vector','threshold','model'}
        assert 'name=seller content="1"' in get('/').decode()
        assert post('/mine',pcm.tobytes())=='1'
        old=seller.FILE.read_bytes()
        assert post('/save-seller',b'[[1,0],[0,1],[1,0]]')=='retry'
        assert seller.FILE.read_bytes()==old
        assert json.loads(post('/mine',pcm.tobytes(),{'X-Score':'1'}))['role']==1
        assert post('/calibrate',json.dumps([[-.8,.6]]*5).encode())=='retry'
        assert seller.FILE.read_bytes()==old
        assert post('/calibrate',json.dumps([[.6,.8]]*5).encode())=='ok'
        with patch.object(server.subprocess,'run') as run,patch.object(server,'initialize') as init:
            for state in ('λείπει','σφάλμα φόρτωσης'):
                server.STATES['Qwen']=state
                assert post('/complete',b'Qwen')=='ok'
                assert server.busy.acquire(timeout=3)
                server.busy.release()
                args=run.call_args.args[0]
                assert args[0]==sys.executable and args[-1]=='Qwen' and args[-2].endswith('repair.py')
                assert run.call_args.kwargs['env']['HF_HUB_OFFLINE']=='0'
                init.assert_called_with(['Qwen'])
            assert run.call_count==2
        print('One-use access, cookie, origin, length, port fallback, calibration and repair invocation OK')
        import subprocess
        code="import seller;from pathlib import Path;seller.FILE=Path("+repr(str(seller.FILE))+");assert seller.classify([.6,.8])==1;assert seller.classify([-.8,.6])==0"
        subprocess.run([sys.executable,'-c',code],cwd=d+'/'+name,check=True)
        assert post('/forget-seller',b'delete')=='ok'
        assert not seller.FILE.exists()
        assert post('/mine',pcm.tobytes())=='-1'
        print('Profile validation, restricted file mode, process restart, classification and deletion OK')
        print('Packaged native adapter contract, startup flag, local HTTP routes OK')
    finally:
        srv.shutdown();srv.server_close();t.join()
