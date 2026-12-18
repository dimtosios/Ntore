/*
 * Independent end-to-end control-flow checks for the packaged Mac client.
 * Usage: node regression.cjs path/to/Echo9.zip
 * Requires Node 18+ and unzip. No network, microphone or model downloads.
 * Calls actual script event handlers with deterministic PCM and scripted API
 * responses. Results cover JS state transitions, not acoustic model accuracy.
 */
'use strict'
const {execFileSync}=require('node:child_process')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const zip=process.argv[2]
if(!zip) throw Error('Usage: node regression.cjs /path/to/Echo9.zip')
const unzip=(...args)=>execFileSync('unzip',args,{encoding:'utf8'})
const dir=unzip('-Z1',zip).split('\n').find(f=>/(^|\/)local\.js$/.test(f)).slice(0,-8)
const scripts=['engine','app','local'].map(s=>unzip('-p',zip,dir+s+'.js'))
const ask='Μπορώ να τα δοκιμάσω πρώτα;'
const price='Πόσο κοστίζουν τα ακουστικά;'
const seller='Τι θα θέλατε να λύσουμε;'
const settle=()=>new Promise(resolve=>setImmediate(resolve))
function deferred(){let release;const promise=new Promise(r=>release=r);return {promise,release}}
async function setup({speech=()=>ask,voice=()=>'[1,0]',coach=()=>'',auto=false,rate=48000,started=true}={}){
 let time=20000,port,id=0
 const events={},timers=new Map(),els={},calls=[]
 function element(){return {textContent:'',value:'',classList:{toggle(){},add(){},remove(){}},style:{},dataset:{},add(){},blur(){},matches(){return false},addEventListener(k,f){this['on'+k]=f},focus(){},replaceChildren(){},append(){},getContext(){return {clearRect(){},fillRect(){}}},close(){this.open=false},showModal(){this.open=true}}}
 const el=k=>els[k]??=element()
 const box=vm.createContext({
  console,performance:{now:()=>time},document:{getElementById:el,createElement:element,querySelector:element,addEventListener(){}},
  setTimeout:(f,ms=0)=>{timers.set(++id,{f,at:time+ms});return id},clearTimeout:i=>timers.delete(i),setInterval(){},clearInterval(){},
  navigator:{mediaDevices:{enumerateDevices:async()=>[]}},Option:class{},AbortController,TextDecoder,
  addEventListener:(k,f)=>(events[k]??=[]).push(f),
  AudioWorkletNode:class{constructor(){port=this.port={postMessage(){}}}connect(){}disconnect(){}},
  fetch:async(path,{body})=>{
   const name=path.replace(/^\//,'').split('?')[0],n=calls.filter(x=>x.name===name).length
   calls.push({name,body})
   const result=await ({speech,voice,coach})[name](n,body)
   return {ok:result!==false,text:async()=>result}
  },
  audio:{sampleRate:rate,audioWorklet:{addModule(){}},createMediaStreamSource(){return {connect(){}}},close(){}}
 })
 box.window=box
 const run=expression=>vm.runInContext(expression,box)
 scripts.forEach(run)
 if(auto)run("picker.value='-1';refs=[[1,0],[0,1]];profiles=[[1],[1]]")
 if(started){
  await run('active=true;ctx=audio;localStart(epoch)')
  run('begin(epoch)')
 }
 async function wait(ms=0){
  await settle()
  const until=time+ms
  for(let i=0;i<1000;i++){
   const next=[...timers].sort((a,b)=>a[1].at-b[1].at)[0]
   if(!next||next[1].at>until)break
   timers.delete(next[0]);time=Math.max(time,next[1].at);next[1].f()
   await settle()
  }
  time=until
 }
 async function pcm(ms,level=.03){
  const n=Math.round(ms*rate/2048000)
  for(let i=0;i<n;i++){
   await wait(2048000/rate)
   const block=new Float32Array(2048)
   for(let j=0;j<block.length;j++)block[j]=level*Math.sin(2*Math.PI*180*(i*2048+j)/rate)
   port.onmessage({data:block})
  }
  await settle()
 }
 function key(down){for(const f of events[down?'keydown':'keyup']??[])f({code:'Space',target:el('mic'),preventDefault(){}})}
 return {el,key,run,wait,pcm,calls,blur:()=>events.blur.forEach(f=>f()),rows:()=>JSON.parse(run('JSON.stringify(rows)')),roles:()=>run('rows.map(r=>r.s).join()')}
}
const checks=[]
const test=(name,f)=>checks.push([name,f])
for(const rate of [44100,48000])test(rate+' Hz first frame, key transitions and role order',async()=>{
 const b=await setup({rate,speech:i=>[seller,ask,seller][i]})
 b.key(true); await b.pcm(460); b.key(false); await b.pcm(630); b.key(true); await b.pcm(410); b.key(false)
 await b.pcm(850,0)
 assert.equal(b.roles(),'1,0,1')
 const first=b.calls.find(c=>c.name==='speech').body
 assert.ok(first.some(x=>Math.abs(x)>.01))
})
test('Stop immediately after a short customer utterance retains its words',async()=>{
 const b=await setup();await b.pcm(620); b.el('mic').onclick(); await b.wait(1500)
 assert.equal(b.rows()[0]?.t,ask)
})
test('Stop while final request in flight retains its result',async()=>{
 const reply=deferred(),b=await setup({speech:()=>reply.promise})
 await b.pcm(500);await b.pcm(850,0)
 assert.ok(b.calls.some(c=>c.name==='speech'))
 b.el('mic').onclick();reply.release(price);await b.wait(1200)
 assert.equal(b.rows()[0]?.t,price)
})
test('New conversation must ignore late prior results',async()=>{
 const reply=deferred(),b=await setup({speech:()=>reply.promise})
 await b.pcm(600);await b.pcm(850,0);b.el('reset').onclick();reply.release(ask);await b.wait(2000)
 assert.equal(b.rows().length,0)
})
for(const response of ['',false])test('Delayed successful preview survives '+(response===false?'failed':'empty')+' final',async()=>{
 const reply=deferred(),b=await setup({speech:i=>i?response:reply.promise})
 await b.pcm(3100); assert.ok(b.calls.some(c=>c.name==='speech'))
 await b.pcm(850,0);reply.release(ask);await b.wait(1500)
 assert.equal(b.rows()[0]?.t,ask)
 assert.match(b.el('stage').textContent,/Δοκιμή/)
})
test('Visible preview survives network error on final',async()=>{
 const b=await setup({speech:i=>i?false:ask})
 await b.pcm(3100);assert.match(b.el('heard').textContent,/δοκιμάσω/)
 await b.pcm(850,0);await b.wait(1200)
 assert.equal(b.rows()[0]?.t,ask)
})
test('Automatic speaker ID pending does not block words or conditional advice',async()=>{
 const delay=deferred(),b=await setup({auto:true,voice:()=>delay.promise})
 await b.pcm(3100);await b.wait(200)
 const heard=b.el('heard').textContent;await b.pcm(850,0);const stage=b.el('stage').textContent
 delay.release('[1,0]');await b.pcm(800,0)
 assert.ok(heard.includes('δοκιμάσω')&&stage.includes('Δοκιμή'),JSON.stringify({heard,stage}))
 assert.equal(b.roles(),'0')
})
test('Cancel training leaves original Space assignment intact',async()=>{
 const b=await setup({started:false})
 b.el('train').onclick();b.el('cancel').onclick()
 assert.equal(+b.el('speaker').value,-2)
})
test('Skip training restores two-person Space controls',async()=>{
 const b=await setup({auto:true});b.run('calibrate(1)');b.el('skip').onclick()
 b.key(true);await b.pcm(600);b.key(false);await b.pcm(850,0)
 assert.equal(b.roles(),'1')
})
test('Space release closes seller before customer even with slow first final',async()=>{
 const slow=deferred(),b=await setup({speech:i=>i?price:slow.promise})
 b.key(true);await b.pcm(620);b.key(false);await b.pcm(500);await b.pcm(850,0)
 slow.release(seller);await b.wait(1200)
 assert.equal(b.roles(),'1,0');assert.match(b.el('stage').textContent,/Κόστος/)
})
test('Manual correction on a failed provisional utterance cannot reassign next speaker',async()=>{
 const b=await setup({speech:i=>[ask,false,price][i]??price});await b.pcm(1500)
 b.el('sellerFix').onclick();await b.pcm(850,0);await b.pcm(500);await b.pcm(850,0);await b.wait(1200)
 assert.equal(b.rows().at(-1)?.s,0)
})
test('A long calibration sample stays in its own role until a pause',async()=>{
 const b=await setup({auto:true,started:false,voice:i=>i?'[1,0]':'[0,1]'})
 await b.run('active=true;ctx=audio;localStart(epoch)');b.run('calibrate(1)')
 await b.wait(1500);await b.pcm(4800)
 assert.equal(b.run('cal'),1)
 await b.pcm(1050,0);assert.equal(b.run('cal'),0)
 await b.wait(1500);await b.pcm(5000);await b.pcm(1200,0)
 assert.equal(b.run('cal'),-1);assert.equal(b.calls.filter(x=>x.name==='speech').length,0)
})
test('Late AI response from an earlier turn cannot overwrite current price card',async()=>{
 const slow=deferred(),b=await setup({speech:i=>i?price:ask,coach:i=>i?'':slow.promise})
 await b.pcm(630);await b.pcm(1550,0)
 await b.pcm(600);await b.pcm(1500,0)
 slow.release('Πότε θέλετε να δοκιμάσετε τα ακουστικά;');await b.wait(900)
 assert.match(b.el('stage').textContent,/Κόστος/)
 assert.doesNotMatch(b.el('q').textContent,/δοκιμάσετε/)
})
test('Active speaker mode changes create a boundary and retain prior words',async()=>{
 const b=await setup({speech:i=>i?seller:price})
 await b.pcm(470);b.el('speaker').value='1';b.el('speaker').onchange()
 await b.pcm(470);await b.pcm(800,0);assert.equal(b.roles(),'0,1')
})
test('Blur releases seller key before any customer speech',async()=>{
 const b=await setup({speech:i=>i?price:seller})
 b.key(true);await b.pcm(550);b.blur()
 await b.pcm(500);await b.pcm(850,0);assert.equal(b.roles(),'1,0')
})
test('An ambiguous voice shows provisional customer advice without inventing a role',async()=>{
 const b=await setup({auto:true,voice:()=>'[0.7,0.7]'})
 await b.pcm(1110);await b.pcm(900,0);await b.wait(400)
 assert.equal(b.roles(),'-1');assert.match(b.el('stage').textContent,/Δοκιμή/)
})
test('A silent ASR result does not fabricate a new turn',async()=>{
 const b=await setup({speech:i=>i?'':ask})
 await b.pcm(600);await b.pcm(900,0);await b.pcm(600);await b.pcm(900,0)
 assert.equal(b.rows().length,1);assert.equal(b.rows()[0].t,ask)
})
test('First customer card remains readable when seller speaks',async()=>{
 const b=await setup({speech:i=>i?seller:price})
 await b.pcm(530);await b.pcm(850,0);assert.match(b.el('stage').textContent,/Κόστος/)
 b.key(true);await b.pcm(630);b.key(false);await b.pcm(850,0)
 assert.equal(b.roles(),'0,1');assert.match(b.el('stage').textContent,/Κόστος/)
})
test('Late automatic speaker result respects explicit user correction',async()=>{
 const delay=deferred(),b=await setup({auto:true,voice:()=>delay.promise})
 await b.pcm(980);await b.pcm(850,0);await b.wait(150)
 b.el('sellerFix').onclick();delay.release('[1,0]');await b.wait(900)
 assert.equal(b.roles(),'1')
})
test('Two fast turns can be read before the first speaker identification finishes',async()=>{
 const delay=deferred(),b=await setup({auto:true,voice:()=>delay.promise,speech:i=>i?price:ask})
 await b.pcm(640);await b.pcm(850,0);await b.pcm(620);await b.pcm(850,0)
 const visible=b.rows().map(r=>r.t)
 delay.release('[1,0]');await b.wait(900)
 assert.deepEqual(visible,[ask,price])
})
test('Brief phrase survives quiet unvoiced onset in the PCM buffer',async()=>{
 const b=await setup()
 await b.pcm(800,0);await b.pcm(300,.001);await b.pcm(400);await b.pcm(850,0)
 const final=b.calls.filter(c=>c.name==='speech').at(-1)?.body
 assert.ok(final)
 const start=final.findIndex(x=>Math.abs(x)>.0005),strong=final.findIndex(x=>Math.abs(x)>.005)
 assert.ok(start>=0&&strong-start>16000*.24,'missing lead-in')
})
;(async()=>{
 let failed=0
 for(const [name,fn] of checks){
  try{await fn();console.log('PASS',name)}
  catch(e){failed++;console.log('FAIL',name,'\n ',e.message)}
 }
 console.log(checks.length-failed,'passed,',failed,'failed')
 process.exitCode=failed?1:0
})()
