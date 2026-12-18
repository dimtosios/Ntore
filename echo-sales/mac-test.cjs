const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict')
let elements={},clock=20000,asr,closed=0
function element(){
 return {add(){},blur(){},textContent:'',value:'',classList:{toggle(){}},style:{},replaceChildren(){},append(){},getContext(){return {clearRect(){},fillRect(){}}},close(){},showModal(){}}
}
const getElementById=id=>elements[id]??=element()
class ASR{start(){asr=this}abort(){closed++}}
let box=vm.createContext({document:{getElementById,createElement:element},window:{SpeechRecognition:ASR},performance:{now:()=>clock},setInterval(){},clearInterval(){},setTimeout:(f,ms)=>{if(ms!==300)f()},console})
const run=s=>vm.runInContext(s,box)
const asset=name=>require('child_process').execFileSync('unzip',['-p','dist/EchoSetup.zip','EchoSetup/'+name+'.js'],{encoding:'utf8'})
for(let f of ['engine','app'])run(asset(f))
box.window=box;box.addEventListener=()=>{};box.Option=class{}
box.document.querySelector=element
let voice='[1,0]',port,spoken='Υπάρχει δοκιμαστική περίοδος ή απλά δίνουμε τα χρήματα για τον πατέρα μου με θόρυβο',calls=[]
box.AudioWorkletNode=class{constructor(){port=this.port={}}connect(){}}
box.fetch=async route=>{calls.push(route);return {ok:true,text:async()=>route==='/voice'?voice:route==='/speech'?spoken:'invalid'}}
run(asset('local'))
assert.equal(run('matchVoice([.7,.7],[[1,0],[0,1]])'),-1)
assert.equal(run('matchVoice([0,1],[[1,0],[0,1]])'),1)
assert.equal(run('convert(Array(24).fill(new Float32Array(2048)),48000).length'),16384)
async function test(){
 await run('active=true;refs=[[1,0],[0,1]];ctx=mockCtx={sampleRate:48000,audioWorklet:{addModule(){}},createMediaStreamSource(){return {connect(){}}},close(){}};localStart(epoch)')
 run('begin(epoch)')
 const tick=()=>new Promise(setImmediate)
 function audio(n,l=.025){for(let i=0;i<n;i++){clock+=43;port.onmessage({data:new Float32Array(2048).fill(l)})}}
 audio(72);await tick()
 assert.ok(run('interim'));assert.equal(elements.stage.textContent,'Έναρξη');audio(20,0);await tick();assert.equal(elements.stage.textContent,'Δοκιμή');assert.match(elements.q.textContent,/πατέρας/)
 audio(20,0);await tick()
 assert.equal(run('rows.length'),1);assert.equal(run('rows[0].s'),0)
 assert.equal(calls.filter(x=>x==='/speech').length,2)
 run('hold(true)');audio(14);run('hold(false)');audio(16);audio(20,0);await tick()
 assert.equal(run('rows.map(r=>r.s).join()'),'0,1,0')
 assert.equal(calls.includes('/voice'),false)
 console.log('No pitch, preview, automatic pause and Space OK')
 elements.speaker.value='-1';elements.speaker.onchange()
 run('ctx=mockCtx;active=true;calibrate(1)')
 await run('localStart(epoch)')
 clock+=700;voice='[0,1]';audio(61);audio(16,0);await tick()
 assert.equal(run('cal'),0)
 clock+=700;voice='[1,0]';audio(61);audio(16,0);await tick()
 assert.equal(run('cal'),-1)
 audio(39);await tick();assert.equal(run('roleGuess'),0)
 voice='[0,1]';audio(12);await tick();audio(13);await tick();audio(12);await tick()
 assert.ok(run("events.some(x=>x.includes('speaker-cut'))"))
 audio(20,0);await tick()
 assert.equal(run('rows.at(-1).s'),1)
 run('mode(false)');assert.equal(run('refs[0]'),null);assert.equal(elements.speaker.value,-2)
 console.log('Calibration, rolling speaker cut and reset OK')
 let mine='1',stopped=0
 box.AudioContext=class {constructor(){Object.assign(this,box.mockCtx)}resume(){}}
 box.navigator={mediaDevices:{enumerateDevices:async()=>[],getUserMedia:async()=>({getTracks:()=>[{stop(){stopped++}}]})}}
 const old=box.fetch
 box.confirm=()=>true
 box.fetch=async (route,arg)=>{
  if(route==='/mine')return {ok:true,text:async()=>mine}
  if(['/forget-seller','/save-seller','/calibrate'].includes(route)){
   if(route==='/calibrate')assert.equal(JSON.parse(arg.body).length,5)
   if(route==='/save-seller')assert.equal(JSON.parse(arg.body).length,3)
   calls.push(route);return {ok:true,text:async()=>'ok'}
  }
  return old(route,arg)
 }
 elements.personal.onclick();await elements.sampleStart.onclick()
 audio(64);audio(17,0);await tick();elements.sampleCancel.onclick()
 assert.equal(run('records.length'),0);assert.equal(stopped,1)
 elements.personal.onclick();await elements.sampleStart.onclick()
 for(let j=0;j<3;j++){audio(64);audio(17,0);await tick()}
 assert.equal(run('records.length'),3);assert.equal(stopped,2)
 assert.equal(calls.includes('/save-seller'),false)
 await elements.sampleSave.onclick()
 assert.equal(elements.speaker.value,-3)
 elements.room.onclick();await elements.sampleStart.onclick()
 audio(470);await tick()
 assert.equal(run('records.length'),5);assert.equal(stopped,3)
 assert.equal(calls.includes('/calibrate'),false)
 await elements.sampleSave.onclick()
 assert.equal(calls.includes('/calibrate'),true)
 console.log('20 second room check with explicit calibration save OK')
 run('mode(false)');assert.equal(elements.speaker.value,-3)
 await run('active=true;ctx=mockCtx;localStart(epoch)')
 run('begin(epoch)')
 for(const r of ['1','0','-1']){mine=r;audio(23);audio(20,0);await tick()}
 assert.equal(run('rows.map(r=>r.s).join()'),'1,0,-1')
 run('stop()');await elements.forgetMe.onclick()
 assert.equal(elements.speaker.value,-2);assert.equal(run('personalEnabled'),false)
 console.log('Cancelled enrollment, three samples, explicit save, microphone release, chat reset, automatic seller/customer/unknown and delete OK')
}
test().catch(e=>{console.error(e);process.exitCode=1})
