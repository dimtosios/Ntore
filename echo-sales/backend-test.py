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
    import seller
    seller.FILE=Path(d)/'app data'/'seller.json'
    server.dim=2
    voices.extractor=Extractor()
    pcm=np.ones(32000,dtype=np.float32)
    assert np.allclose(voices.embed(pcm),[.6,.8])
    assert voices.check()==2
    server.transcribe=lambda x:'Δοκιμή'
    server.question=lambda d:'Ποια ώρα σας εξυπηρετεί;'
    srv=server.http.server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
    server.host='127.0.0.1:'+str(srv.server_port)
    t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
    base='http://'+server.host
    def post(path,body):return http.urlopen(http.Request(base+path,body,headers={'Origin':base,'X-Key':server.KEY})).read().decode()
    try:
        assert 'name=voice content="0"' in http.urlopen(base+'/').read().decode()
        try:post('/voice',pcm.tobytes());raise AssertionError()
        except http.HTTPError as ex:assert ex.code==503
        server.voice_ok=True
        page=http.urlopen(base+'/').read().decode()
        assert 'name=voice content="1"' in page and server.KEY in page and 'local.js' in page and '?v=' not in page
        for f in ('local.js','pcm.js','app.js','engine.js'):assert http.urlopen(base+'/'+f).read()
        assert np.allclose(json.loads(post('/voice',pcm.tobytes())),[.6,.8])
        assert post('/speech',pcm.tobytes())=='Δοκιμή'
        assert post('/coach',b'{}')=='Ποια ώρα σας εξυπηρετεί;'
        assert 'name=seller content="0"' in page
        assert post('/mine',pcm.tobytes())=='-1'
        samples=json.dumps([[.6,.8],[.8,.6],[.6,.8]]).encode()
        assert post('/save-seller',samples)=='ok'
        assert seller.FILE.stat().st_mode & 0o777==0o600
        assert set(json.loads(seller.FILE.read_text()))=={'vector','threshold','model'}
        assert 'name=seller content="1"' in http.urlopen(base+'/').read().decode()
        assert post('/mine',pcm.tobytes())=='1'
        old=seller.FILE.read_bytes()
        assert post('/save-seller',b'[[1,0],[0,1],[1,0]]')=='retry'
        assert seller.FILE.read_bytes()==old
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
