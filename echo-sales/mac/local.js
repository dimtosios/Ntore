$('download').hidden=true
$('privacy').textContent='Τοπικό Whisper και Qwen στο Mac. Χρησιμοποιήστε δοκιμαστικά δεδομένα.'
$('live').textContent='Μικρόφωνο · Mac'
$('hint').textContent='Τοπική λειτουργία · Whisper + Qwen'
document.querySelector('footer p:last-child').textContent='Τοπική μεταγραφή με Whisper και πρόταση με Qwen. Οι κανόνες δίνουν άμεση εφεδρική πρόταση. Το ύψος φωνής, οι παύσεις και η ταχύτητα αποτελούν εκτιμήσεις. Η ανάλυση δεν αναγνωρίζει συναισθήματα. Κανένα αρχείο ήχου δεν εγγράφεται στον δίσκο από την εφαρμογή.'
const tabId=window.crypto?.randomUUID?.()||String(Math.random())
let lastSpoken=-1e6
async function api(path,body,serial=0,phase=''){
 const session=tabId+'-'+epoch
 const r=await fetch('/'+path,{method:'POST',signal:window.AbortSignal?.timeout?.(path==='voice'?4000:path==='speech'?26000:20000),
  headers:{'X-Session':session,'X-Serial':String(serial),'X-Phase':phase,'X-Score':'1'},body})
 if(!r.ok)throw Error()
 return (await r.text()).trim()
}
function cancelWork(action){api('cancel',action).catch(()=>{})}
function noiseGate(rate){
 const history=[],size=Math.ceil(rate*4/2048)
 return rms=>{
  history.push(rms)
  if(history.length>size)history.shift()
  const sorted=history.slice().sort((a,b)=>a-b)
  const q=sorted[Math.floor(sorted.length*.1)]
  // A steady fan may start after a long silence. Do not wait four seconds
  // for the quiet frames to expire before treating it as background.
  const recent=history.slice(-Math.ceil(rate*.1/2048))
  const low=Math.min(...recent)
  const steady=low<=.008 && Math.max(...recent)<low*1.22 ? low : 0
  const floor=Math.min(.006,Math.max(.0006,q,steady))
  return {voiced:rms>Math.max(.0016,floor*2.35),floor}
 }
}
const components=JSON.parse(document.querySelector('meta[name=components]')?.content||'{}')
const panel=$('macLink')
panel.textContent='Echo Sales 13 · Τοπική λειτουργία'
function component(name,state){

 const tag=document.createElement('span')
 tag.textContent=name+' · '+state
 tag.style.cssText='font-size:13px;font-weight:600;color:'+(state==='έτοιμο'?'#075950':'#903425')
 panel.append(tag)
 if(['λείπει','αποτυχία λήψης','σφάλμα φόρτωσης'].includes(state)){
  const install=document.createElement('button')
  install.textContent=(state==='σφάλμα φόρτωσης'?'Επισκευή ':'Λήψη ')+name
  install.onclick=async()=>{
   if(active||dialog.open||rows.length&&!practice){alert('Κλείσε το μικρόφωνο και ξεκίνησε νέα συζήτηση πριν τη λήψη.');return}
   if(!confirm('Να γίνει λήψη μόνο του '+name+' από '+(name==='3D-Speaker'?'GitHub':'Hugging Face')+'; Το μέγεθος ενδέχεται να ξεπεράσει το 1 GB.'))return
   install.disabled=true
   try{await api('complete',name);location.reload()}
   catch{install.disabled=false;$('err').textContent='Δεν ξεκίνησε η λήψη. Έλεγξε αν υπάρχει άλλη σε εξέλιξη.'}
  }
  panel.append(install)
 }
 if(state==='φόρτωση…'||state==='αναμονή'){
  const poll=async()=>{
   try{
    const r=await fetch('/status')
    if(!r.ok)return
    const next=(await r.json())[name]
    if(next!==state){
     components[name]=next;tag.remove();component(name,next)
     if(name==='Qwen'&&next==='έτοιμο'&&active)window.refine?.()
     return
    }
   }catch{}
   setTimeout(poll,1200)
  }
  setTimeout(poll,1000)
 }
}
for(const [name,state] of Object.entries(components))component(name,state)
const quitButton=document.createElement('button')
quitButton.textContent='Έξοδος από Echo'
quitButton.style.marginLeft='auto'
quitButton.onclick=async()=>{
 if(!confirm('Να κλείσει η τοπική εφαρμογή και να διαγραφεί ο διάλογος από τη σελίδα;'))return
 mode(false)
 try{await api('exit','quit');document.body.textContent='Το Echo έκλεισε. Μπορείς να κλείσεις την καρτέλα.'}
 catch{$('err').textContent='Δεν επιβεβαιώθηκε το κλείσιμο του Echo.'}
}
panel.style.cssText='display:flex;flex-wrap:wrap;align-items:center;gap:12px;padding:12px 16px;background:#e2f5ef;border-radius:14px;margin-bottom:12px'
panel.append(quitButton)
const device=$('device')
device.hidden=false
async function devices(){
 const old=device.value
 try{
 const inputs=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='audioinput'&&d.deviceId)
 device.replaceChildren(new Option('Προεπιλεγμένο μικρόφωνο',''),...inputs.map((d,i)=>new Option(d.label||'Μικρόφωνο '+(i+1),d.deviceId)))
 device.value=old
 }catch{}
}
devices()
device.onchange=()=>{profiles=[[],[]];resetVoices()}
let refs=[null,null],gen=0
window.resetVoices=()=>{refs=[null,null];gen++;retainedRow=retainedAdvice=null}
function matchVoice(v,refs){
 if(!v.length||refs.some(x=>x?.length!==v.length))return -1
 const scores=refs.map(x=>v.reduce((sum,n,i)=>sum+n*x[i],0))
 if(Math.max(...scores)<.27||Math.abs(scores[0]-scores[1])<.09)return -1
 return +(scores[1]>scores[0])
}
function convert(blocks,rate){
 const stride=rate/16000
 let out=new Float32Array(Math.floor(blocks.length*2048/stride))
 for(let i=0;i<out.length;i++){
  const from=Math.floor(i*stride),to=Math.max(from+1,Math.floor((i+1)*stride))
  for(let j=from;j<to;j++)out[i]+=blocks[j>>11][j%2048]/(to-from)
 }
 return out
}
const picker=$('speaker'),badge=$('signal')
picker.add(new Option('Χειροκίνητα · Space','-2'),0)
let holding=false
const channel=()=>+picker.value===-2?Number(holding):+picker.value
function updateSignal(){
 if(components.Whisper&&components.Whisper!=='έτοιμο'){
  $('mic').disabled=true;$('train').disabled=true;$('mic').textContent='Whisper εκτός λειτουργίας'
 }
 refreshPersonal()
 badge.hidden=practice
 const label=window.finishing?'Μικρόφωνο κλειστό · Ολοκλήρωση μεταγραφής…':!active?(+picker.value===-2?'Μικρόφωνο κλειστό · Space για χειροκίνητη εναλλαγή ή Ρύθμιση φωνών για αυτόματη.':'Μικρόφωνο κλειστό'):cal>=0?'Ρύθμιση · Τα δείγματα δεν μεταγράφονται':!window.listening?'Ανοίγει το μικρόφωνο…':('● Ακρόαση · '+(channel()<0?roles[roleGuess]||'Αυτόματη εκτίμηση':roles[channel()])+(+picker.value===-2?(holding?' · Άφησε το Space όταν τελειώσεις':' · Κράτα Space όταν μιλάς εσύ'):'')+(engineBusy?' · Μεταγραφή σε εξέλιξη':''))
 if(badge.textContent!==label)badge.textContent=label
}
function hold(on){
 if(!active||!window.listening||+picker.value!==-2||holding===on)return
 window.flushAudio?.()
 holding=on;roleGuess=channel();updateSignal()
}
window.addEventListener('keydown',e=>{
 if(e.code!=='Space'||!active||!window.listening||+picker.value!==-2||e.target.matches('input,textarea,select,[contenteditable=true]'))return
 e.preventDefault();if(!e.repeat)hold(true)
})
window.addEventListener('keyup',e=>{if(e.code==='Space'&&holding){e.preventDefault();hold(false)}})
window.addEventListener('blur',()=>hold(false))
let retainedRow=null,retainedAdvice=null
window.recentAdvice=()=>{
 const r=rows.findLast(x=>x.s!==1)
 if(!r)return null
 if(retainedRow!==r||retainedAdvice?.text!==r.t||retainedAdvice?.role!==r.s){
  const list=rows.slice(0,rows.indexOf(r)+1)
  retainedRow=r
  retainedAdvice={text:r.t,role:r.s,value:coach([...list.slice(0,-1),{...r,s:0}])}
 }
 return retainedAdvice.value
}
const voiceOK=document.querySelector('meta[name=voice]')?.content!=='0'
if(!voiceOK){
 $('train').title='Το μοντέλο δεν πέρασε τον έλεγχο εκκίνησης'
 $('err').textContent='Ο έλεγχος του μοντέλου φωνών απέτυχε. Το Space λειτουργεί.'
}
window.personalEnabled=voiceOK&&document.querySelector('meta[name=seller]')?.content==='1'
let hasFile=window.personalEnabled||document.querySelector('meta[name=stored]')?.content==='1'
const personalOption=new Option('Η φωνή μου · Αυτόματα','-3')
picker.add(personalOption,0)
const phrases=[
 'Καλημέρα σας. Θα ήθελα να μου πείτε τι σας έφερε σήμερα εδώ.',
 'Σε ποιο περιβάλλον δυσκολεύεστε περισσότερο να παρακολουθήσετε μια συζήτηση;',
 'Αν θέλετε, μπορούμε να συγκρίνουμε τις επιλογές και να δούμε τι ταιριάζει στην καθημερινότητά σας.'
]
const dialog=$('sellerDialog')
const instructions=$('directions').textContent
let sampleSession=0,records=[],inputStream,inputContext,writing=false
function refreshPersonal(){
 $('sellerPanel').hidden=practice
 $('personal').disabled=active||writing||!voiceOK
 $('room').hidden=!window.personalEnabled;$('room').disabled=active||writing
 $('forgetMe').hidden=!hasFile
 $('forgetMe').disabled=active||writing
 personalOption.disabled=!window.personalEnabled
 $('personal').textContent=hasFile?'Νέα δείγματα':'Δημιουργία προφίλ'
 const text=!voiceOK?'Το μοντέλο φωνής δεν είναι διαθέσιμο.':window.personalEnabled?
 (+picker.value===-3?'Ενεργό · Εσύ είσαι ο πωλητής. Δεν χρειάζεται δείγμα πελάτη.':'Αποθηκευμένο · Επίλεξε «Η φωνή μου» για αυτόματη χρήση.'):
 hasFile?'Μη συμβατό προφίλ. Χρειάζονται νέα δείγματα.':'Τρία δείγματα μία φορά. Το προφίλ μένει στο Mac σου.'
 if($('sellerState').textContent!==text)$('sellerState').textContent=text
 if(!practice&&window.personalEnabled){
  const help=+picker.value===-3?'Μιλήστε φυσικά, ένας κάθε φορά. Διόρθωσε τυχόν λάθος ρόλο με ένα πάτημα.':+picker.value===-2?'Κράτα Space όταν μιλάς εσύ.':'Έλεγξε τον ρόλο κάθε φράσης.'
  if($('help').textContent!==help)$('help').textContent=help
 }
}
let roomMode=false
$('room').onclick=()=>{
 if(!window.personalEnabled||active||writing)return
 roomMode=true;records=[]
 $('sampleStart').hidden=false;$('sampleSave').hidden=true
 $('sellerTitle').textContent='Έλεγχος στον χώρο · 20″'
 $('directions').textContent='Μίλησε μόνο εσύ για 20 δευτερόλεπτα από τη θέση σου, με τον συνηθισμένο θόρυβο του χώρου. Θα προσαρμοστεί μόνο το όριο αναγνώρισης, μετά την επιβεβαίωσή σου.'
 stepInfo('Πάτησε Έναρξη δειγμάτων.')
 dialog.showModal()
}
function disconnectSamples(){
 inputStream?.getTracks().forEach(t=>t.stop())
 inputContext?.close();inputStream=inputContext=null
}
function cancelSamples(){
 if(writing)return
 sampleSession++;disconnectSamples();records=[]
 dialog.close()
}
function stepInfo(message){
 const n=records.length
 if(roomMode){
  $('sampleStep').textContent=n===5?'Έτοιμο για προσαρμογή':'Διάβασε φυσικά'
  $('sampleLine').textContent=n===5?'Το μικρόφωνο έκλεισε.':phrases.join(' ')+' Πείτε μου τι άλλο θα θέλατε να γνωρίζετε. Μπορούμε να ελέγξουμε μαζί ποιες επιλογές σας εξυπηρετούν και τι σας δυσκολεύει στην καθημερινότητά σας.'
  $('sampleMeter').value=n*20;$('sampleInfo').textContent=message;return
 }
 $('sampleStep').textContent=n<3?'Δείγμα '+(n+1)+' από 3':'Ολοκλήρωση δειγμάτων'
 $('sampleLine').textContent=n<3?phrases[n]:'Το μικρόφωνο έκλεισε.'
 $('sampleMeter').value=n<3?0:100
 $('sampleInfo').textContent=message
}
function failedSample(message){
 sampleSession++;disconnectSamples();records=[]
 $('sampleSave').hidden=true;$('sampleStart').hidden=false
 stepInfo(message)
}
$('personal').onclick=()=>{
 if(active||writing||!voiceOK)return
 roomMode=false;$('sellerTitle').textContent='Η φωνή μου';$('directions').textContent=instructions
 records=[];stepInfo('Πάτησε Έναρξη δειγμάτων και περίμενε την ένδειξη «Μίλησε τώρα».')
 $('sampleStart').hidden=false;$('sampleSave').hidden=true
 dialog.showModal()
}
$('sampleCancel').onclick=cancelSamples
dialog.oncancel=e=>{e.preventDefault();cancelSamples()}
window.addEventListener('pagehide',()=>{sampleSession++;disconnectSamples();records=[]})
$('sampleStart').onclick=async()=>{
 if(active||writing||inputContext)return
 const token=++sampleSession
 $('sampleStart').hidden=true
 stepInfo('Άνοιγμα μικροφώνου…')
 try{
  const c=inputContext=new AudioContext()
  await c.resume()
  if(token!==sampleSession)return
  const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,autoGainControl:false,noiseSuppression:true,...(device.value?{deviceId:{exact:device.value}}:{})}})
  if(token!==sampleSession){stream.getTracks().forEach(t=>t.stop());return}
  inputStream=stream
  await c.audioWorklet.addModule('pcm.js')
  if(token!==sampleSession)return
  const node=new AudioWorkletNode(c,'capture'),rate=c.sampleRate
  let chunk=[],duration=0,quiet=0,busy=false
  const sampleGate=noiseGate(rate)
  c.createMediaStreamSource(stream).connect(node);node.connect(c.destination)
  stepInfo('Μίλησε τώρα.')
  node.port.onmessage=async e=>{
   if(token!==sampleSession||busy)return
   const frame=e.data,seconds=frame.length/rate
   let energy=0
   for(const x of frame)energy+=x*x
   const {voiced}=sampleGate(Math.sqrt(energy/frame.length))
   if(roomMode){
    chunk.push(frame);if(voiced)duration+=seconds
    const elapsed=chunk.length*seconds
    $('sampleMeter').value=Math.min(100,elapsed*5)
    $('sampleInfo').textContent='Μίλησε τώρα · Απομένουν '+Math.max(0,Math.ceil(20-elapsed))+'″'
    if(elapsed<20)return
    busy=true;disconnectSamples()
    if(duration<8){failedSample('Δεν ακούστηκε αρκετή ομιλία. Δοκίμασε ξανά.');return}
    $('sampleInfo').textContent='Έλεγχος φωνής…'
    try{
     for(let i=0;i<5;i++){
      const piece=chunk.slice(Math.floor(i*chunk.length/5),Math.floor((i+1)*chunk.length/5))
      const v=JSON.parse(await api('voice',convert(piece,rate)))
      if(token!==sampleSession)return
      if(!v.length)throw Error()
      records.push(v)
     }
     chunk=[];stepInfo('Αποθήκευσε την προσαρμογή για αυτόν τον χώρο.');$('sampleSave').hidden=false
    }catch{if(token===sampleSession)failedSample('Ο έλεγχος δεν ολοκληρώθηκε. Το προφίλ δεν άλλαξε.')}
    return
   }
   if(voiced){duration+=seconds;quiet=0}else quiet+=seconds
   if(!duration)return
   chunk.push(frame)
   $('sampleMeter').value=Math.min(100,duration*100/2.5)
   if(duration>=2.5)$('sampleInfo').textContent='Τελείωσε τη φράση και κάνε μια παύση.'
   if(quiet<.65&&chunk.length*seconds<12)return
   if(duration<2.5){
    chunk=[];duration=quiet=0;stepInfo('Χρειάζεται μεγαλύτερο δείγμα. Διάβασε ξανά τη φράση λίγο πιο αργά.');return
   }
   busy=true;$('sampleInfo').textContent='Έλεγχος δείγματος…'
   try{
    const pcm=convert(chunk.slice(0,Math.max(1,chunk.length-Math.floor(quiet/seconds))),rate)
    chunk=[]
    const v=JSON.parse(await api('voice',pcm))
    if(token!==sampleSession)return
    if(!Array.isArray(v)||!v.length)throw Error()
    const dot=x=>x.reduce((s,n,i)=>s+n*v[i],0)
    if(records.some(x=>dot(x)<.23)){
     stepInfo('Το δείγμα διαφέρει πολύ. Μίλησε μόνο εσύ και επανάλαβε την ίδια φράση.')
    }else{
     records.push(v)
     if(records.length===3){
      disconnectSamples();stepInfo('Πάτησε Αποθήκευση για χρήση και στις επόμενες συζητήσεις.')
      $('sampleSave').hidden=false;return
     }
     stepInfo('Μίλησε τώρα.')
    }
    duration=quiet=0;busy=false
   }catch{if(token===sampleSession)failedSample('Δεν έγινε η ανάλυση του δείγματος. Δοκίμασε ξανά σε ήσυχο χώρο.')}
  }
 }catch{if(token===sampleSession)failedSample('Δεν άνοιξε το μικρόφωνο. Έλεγξε τη συσκευή και την άδεια στον browser.')}
}
$('sampleSave').onclick=async()=>{
 if(writing||records.length!==(roomMode?5:3)||active)return
 writing=true;$('sampleSave').disabled=$('sampleCancel').disabled=true
 try{
  if(await api(roomMode?'calibrate':'save-seller',JSON.stringify(records))!=='ok'){
   failedSample('Τα δείγματα δεν συμφωνούν. Δοκίμασε ξανά. Το προηγούμενο προφίλ δεν άλλαξε.');return
  }
  window.personalEnabled=hasFile=true;personalOption.disabled=false
  picker.value=-3;picker.onchange()
  records=[];sampleSession++;dialog.close()
 }catch{$('sampleInfo').textContent='Δεν επιβεβαιώθηκε η αποθήκευση. Δοκίμασε ξανά.'}
 finally{writing=false;$('sampleSave').disabled=$('sampleCancel').disabled=false;refreshPersonal()}
}
$('forgetMe').onclick=async()=>{
 if(active||writing||!window.confirm('Να διαγραφεί το αποθηκευμένο προφίλ φωνής από το Mac;'))return
 writing=true;refreshPersonal()
 try{
  if(await api('forget-seller','delete')!=='ok')throw Error()
  window.personalEnabled=hasFile=false
  if(+picker.value===-3){picker.value=-2;picker.onchange()}
  $('help').textContent='Το προφίλ διαγράφηκε. Κράτα Space όταν μιλάς εσύ.'
 }catch{$('err').textContent='Δεν επιβεβαιώθηκε η διαγραφή.'}
 finally{writing=false;refreshPersonal()}
}

let beforeTraining=null
$('train').onclick=()=>{
 if(!voiceOK){$('err').textContent='Το μοντέλο φωνής δεν είναι διαθέσιμο. Δες το Terminal.';return}
 beforeTraining=picker.value;picker.value=-1;consent(true)
}
function cancelTraining(){
 if(beforeTraining!==null)picker.value=beforeTraining
 beforeTraining=null;requested=false;updateSignal()
}
$('cancel').onclick=()=>{cancelTraining();$('consent').close()}
$('consent').oncancel=cancelTraining
$('skip').onclick=()=>{picker.value=-2;profiles=[[],[]];resetVoices();begin(epoch);display()}
const changeMode=picker.onchange
picker.onchange=()=>{
 if(!voiceOK&&+picker.value===-1){picker.value=-2;$('err').textContent='Χρησιμοποίησε το Space. Το αυτόματο μοντέλο δεν πέρασε τον έλεγχο.'}
 window.flushAudio?.();holding=false;picker.blur();roleGuess=channel();changeMode();updateSignal()
}
function clearPreview(){
 window.draftSpeaker=null;window.previewFrames=null
 draft=null;forced=null;interim=''
}
window.endCapture=()=>{
 if(active)cancelWork('close')
 lastSpoken=-1e6
 device.disabled=false;holding=false;window.listening=false;window.flushAudio=null;window.drainCapture=null;window.enroll=null;window.recalibrate=null
 window.currentPreview=null;window.finishing=false;$('mic').disabled=false
 clearPreview()
}
window.captureStatus=updateSignal
window.localStart=async id=>{
 beforeTraining=null;device.disabled=true;devices()
 eventLog('speaker-probe',voiceOK?'ok':'failed')
 let audio=ctx,s=stream,rate=audio.sampleRate,blocks=[],pending=0,chain=Promise.resolve(),started=false,previewed=false,serial=0
 const step=2048/rate,N=t=>Math.ceil(t/step)
 const gate=noiseGate(rate)
 let loud=0,quiet=0,who=-1,probe=false,nextProbe=N(1.5),calVoice=0,calQuiet=0,switches=0
 let segment={},assigned=channel(),closing=false
 await audio.audioWorklet.addModule('pcm.js');if(epoch!==id)return
 let node=new AudioWorkletNode(audio,'capture');audio.createMediaStreamSource(s).connect(node);node.connect(audio.destination)
 async function vectorFor(pcm){
  try{return JSON.parse(await api('voice',pcm))}
  catch{if(id===epoch)$('err').textContent='Σφάλμα μοντέλου φωνής. Χρησιμοποίησε το Space.';return []}
 }
 window.enroll=role=>{
  if(role===1)resetVoices()
  const g=gen,pcm=convert(blocks.slice(0,blocks.length-calQuiet+N(.08)),rate)
  blocks=[];calVoice=calQuiet=0
  refs[role]=vectorFor(pcm)
  Promise.all(refs).then(pair=>{
   if(id!==epoch||g!==gen||pair.includes(null)||closing)return
   if(pair.some(x=>!x.length)||matchVoice(pair[0],pair)<0){
    $('err').textContent='Τα δείγματα δεν ξεχωρίζουν. Ενεργοποιήθηκε το Space. Κράτα το όταν μιλάς εσύ.'
    profiles=[[],[]];resetVoices()
    if(+picker.value===-1){picker.value=-2;picker.onchange()}
   }else $('err').textContent=''
   eventLog('samples',pair.map(x=>x.length).join('/'))
  })
 }
 window.beginCapture=()=>{blocks=[];calQuiet=calVoice=0;started=true;window.listening=true;picker.blur();roleGuess=channel();updateSignal()}
 async function identifyPCM(pcm,mode,part,full=false){
  if(mode===-3){
   try{
    const result=await api('mine',pcm)
    if(result==='1'||result==='0')return Number(result)
    const v=JSON.parse(result)
    if(Number.isFinite(v.score)){
     const list=part.scores??=[]
     if(!full)list.push(v.score)
     const average=list.reduce((a,b)=>a+b,0)/Math.max(1,list.length)
     const score=full&&list.length ? .75*v.score+.25*average : v.score
     if(score>=v.high)return 1
     if(score<v.low&&!(pcm.length<32000&&part.noisy))return 0
    }
   }catch{if(id===epoch)$('err').textContent='Αποτυχία σύγκρισης με τη φωνή σου. Χρησιμοποίησε το Space.'}
   return -1
  }
  const [v,pair]=await Promise.all([vectorFor(pcm),Promise.all(refs)])
  return matchVoice(v,pair)
 }
 function resetPart(){
  frames=[];blocks=[];serial++;previewed=false;loud=quiet=0;who=-1;switches=0;nextProbe=N(1.5);segment={}
 }
 window.recalibrate=()=>{
  started=false;window.listening=false;resetPart();calQuiet=calVoice=0
  profiles=[[],[]];resetVoices();calibrate(1);display()
 }
 function submit(partial){
  const role=assigned, data=frames.slice(),pcm=convert(blocks,rate),at=now(),part=segment,key=serial
  const head=Math.max(0,part.head||0),tail=Math.max(head,blocks.length-quiet+N(.08))
  const clean=role<0?convert(blocks.slice(head,Math.max(tail,head+N(.82))),rate):null
  let detected=role<0?who:role,committedRow=null
  if(!partial){part.closing=true;resetPart()}else previewed=true
  pending++;engineBusy=true
  eventLog(partial?'preview-request':'segment','audio_ms='+Math.round(pcm.length/16)+' queue='+pending)
  if(pending>=4)$('err').textContent='Η μεταγραφή έχει καθυστέρηση. Οι φράσεις περιμένουν με τη σειρά τους.'
  if(role<0&&!partial){
   identifyPCM(clean,role,part,true).then(guess=>{
    if(id!==epoch&&(!committedRow||!rows.includes(committedRow)))return
    detected=guess
    if(committedRow?.estimated&&committedRow.s!==guess){
     committedRow.s=guess;eventLog('role-update',guess);refresh()
    }
   })
  }
  const task=async()=>{
   if(id!==epoch)return
   let t=''
   try{t=await api('speech',pcm,key,partial?'preview':'final')}
   catch{if(id===epoch){eventLog('speech-error');if(!partial)$('err').textContent='Σφάλμα μεταγραφής. Ελέγξτε την τελευταία φράση.'}}
   if(id!==epoch||part.done)return
   const ms=Math.round(now()-at)
   if(t&&!part.received){part.received=true;eventLog('first-text',Math.round(now()-(part.start??at)))}
   if(partial){
    if(!t||part.split)return
    part.text=t
    if(part.closing)return
    lastText=now();window.currentPreview=part;window.draftSpeaker=detected;window.previewFrames=data
    interim=t;display()
    eventLog('partial','role='+detected+' ms='+ms)
   }else{
    if(!t&&part.pendingPreview&&!part.text)await Promise.race([part.pendingPreview,new Promise(resolve=>setTimeout(resolve,300))])
    if(id!==epoch)return
    part.done=true
    const final=t||part.text
    if(!t&&part.text){eventLog('preview-kept');$('err').textContent='Διατηρήθηκε προσωρινή μεταγραφή. Έλεγξε τη φράση.'}
    const correction=window.currentPreview===part?forced:null
    clearPreview();window.currentPreview=null;lastText=now()
    eventLog('processed','role='+detected+' ms='+ms)
    if(final){
     forced=correction
     say(final,data,role,detected)
     committedRow=rows.at(-1)
     $('lag').textContent='Επεξεργασία '+ms+' ms'
    }else eventLog('no-text')
   }
  }
  const work=partial?task():chain.then(task)
  const done=work.catch(()=>{if(id===epoch){clearPreview();$('err').textContent='Σφάλμα ενημέρωσης διαλόγου.'}})
   .finally(()=>{if(id===epoch){engineBusy=--pending>0;display()}})
  if(partial)part.pendingPreview=done
  else chain=done
 }
 window.flushAudio=()=>{if(loud>=N(.12))submit(false);else resetPart()}
 window.drainCapture=()=>{
  if(closing)return
  closing=true;window.listening=false;window.finishing=true
  s?.getTracks().forEach(t=>t.stop())
  clearInterval(timer);$('mic').disabled=true;picker.disabled=true
  if(started)window.flushAudio()
  display()
  chain.finally(()=>{if(id===epoch)stop($('err').textContent)})
 }
 function scan(){
  if(probe||blocks.length<nextProbe||assigned>=0||quiet>0)return
  probe=true
  const key=serial,end=blocks.length,tail=blocks.slice(-N(1.65))
  nextProbe=end+N(.48)
  identifyPCM(convert(tail,rate),assigned,segment).then(candidate=>{
   if(id!==epoch||serial!==key)return
   if(candidate<0){switches=0;return}
   if(who>=0&&candidate!==who){
    if(++switches<2)return
    let cut=end-N(1.25),low=Infinity
    for(let i=Math.max(N(.8),end-N(1.75));i<=end-N(.8);i++){
     let sum=0;for(let v of blocks[i])sum+=v*v
     if(sum<low){low=sum;cut=i}
    }
    const rest=blocks.splice(cut),pivot=now()-rest.length*step*1000
    const later=frames.filter(f=>f.time>=pivot)
    frames=frames.filter(f=>f.time<pivot)
    segment.split=true
    if(window.currentPreview===segment){clearPreview();window.currentPreview=null}
    segment.text=''
    submit(false);segment.start=pivot;blocks=rest;frames=later;loud=rest.length;nextProbe=rest.length+N(.4)
    eventLog('speaker-cut',candidate)
   }
   switches=0;who=candidate;markRole(candidate)
  }).finally(()=>{probe=false})
 }
 node.port.onmessage=e=>{
  if(epoch!==id||closing)return
  let energy=0;for(const x of e.data)energy+=x*x
  const rms=Math.sqrt(energy/e.data.length)
  const {voiced,floor}=gate(rms)
  if(!started){
   if(cal<0||now()<calStart)return
   blocks.push(e.data);if(blocks.length>N(9))blocks.shift()
   if(voiced){calVoice++;calQuiet=0}else calQuiet++
   if(!calVoice&&blocks.length>N(.25))blocks.shift()
   $('progress').textContent=calVoice>=N(2)?'Τελείωσε τη φράση και κάνε παύση.':'Μιλήστε τώρα · '+Math.min(100,Math.round(calVoice/N(2)*100))+'%'
   if(calVoice>=N(2)&&calQuiet>=N(.6)){
    profiles[cal]=[1];window.enroll(cal)
    if(cal)calibrate(0);else begin(id)
   }
   return
  }
  blocks.push(e.data)
  if(voiced){
   if(!loud){if(window.generating)cancelWork('audio');segment.start=now();segment.head=Math.max(0,blocks.length-N(.08));assigned=channel();eventLog('audio-start',assigned)}
   lastSpoken=now();if(floor>.002&&rms/floor<6)segment.noisy=true
   loud++;quiet=0
  }else quiet++
  if(!loud){while(blocks.length>N(.48))blocks.shift();return}
  if(quiet>=N(.70)||blocks.length>=N(14)||(blocks.length>=N(12)&&quiet>=N(.2))){
   window.flushAudio();return
  }
  scan()
  if(!pending&&loud>=N(1.1)&&quiet===0&&blocks.length>=N(previewed?7.5:2.8)&&!segment.second){
   if(previewed)segment.second=true
   submit(true)
  }
 }
}
window.refine=async()=>{
 if(window.generating?.session===epoch&&window.generating.rev!==revision)cancelWork('revision')
 if(components.Qwen&&components.Qwen!=='έτοιμο')return
 const latest=rows.at(-1)
 let rev=revision,a=coach(latest?.s===-1?[...rows.slice(0,-1),{...latest,s:0}]:rows),session=epoch
 if(window.finishing||!active||practice||!a.alt||!latest||latest.s===1||['Λήξη','Χρόνος','Έλεγχος'].includes(a.stage))return
 await new Promise(resolve=>setTimeout(resolve,300))
 if(rev!==revision||session!==epoch||window.finishing||window.generating?.session===session)return
 if(now()-lastSpoken<680||engineBusy){setTimeout(()=>{if(session===epoch&&rev===revision&&active)refine()},300);return}
 const request={session,rev};window.generating=request
 let turns=rows.slice(-6).map(r=>[r.s===0?'Πελάτης':r.s===1?'Πωλητής':'Άγνωστος',r.t.slice(-160)])
 try{
 let t=(await api('coach',JSON.stringify({διάλογος:turns,μετρήσεις:rows.at(-1).m,στρατηγική:a.why}),rev)).replace(/[«»"]/g,'')
 if(rev!==revision||session!==epoch||now()-lastSpoken<680||window.finishing||variant||!validAdvice(t,rows)||t.length>160||!/[α-ω]/.test(t)||!/^([^;?\n<>0-9€]+)[;?]$/.test(t)||t.split(' ').length>23)return
 ai={...a,q:t,alt:a.q,stage:a.stage+' · Qwen'};display()
 }catch{if(session===epoch&&rev===revision)$('err').textContent='Δεν απάντησε το Qwen. Παραμένει η πρόταση κανόνων.'}finally{if(window.generating===request){window.generating=null;if(session===epoch&&rev!==revision&&active)refine()}}
}

mode(false)
picker.value=window.personalEnabled?-3:-2;updateSignal()
if(!voiceOK)$('err').textContent='Ο έλεγχος του μοντέλου φωνής απέτυχε. Χρησιμοποίησε το Space.'
if(!window.personalEnabled)$('help').textContent='Στη χειροκίνητη επιλογή κράτα Space πριν αρχίσεις να μιλάς και άφησέ το όταν τελειώσεις. Για αυτόματο διαχωρισμό επίλεξε Ρύθμιση φωνών.'

if(Object.values(components).includes('σφάλμα φόρτωσης'))$('err').textContent='Δεν φορτώθηκε κάποιο μοντέλο. Λεπτομέρειες στο ~/Library/Application Support/EchoSales/startup.log'
