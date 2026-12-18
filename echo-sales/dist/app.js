const $=id=>document.getElementById(id),now=()=>performance.now(),R=window.SpeechRecognition||window.webkitSpeechRecognition
const demoLines=['Στα οικογενειακά τραπέζια δυσκολεύομαι να παρακολουθήσω την κουβέντα.','Τι θα θέλατε να αλλάξει εκεί;','Να ακούω τα εγγόνια μου. Αλλά τα ακουστικά μού φαίνονται ακριβά.','Σας απασχολεί περισσότερο το ποσό ή το αν θα αξίζει για εσάς;','Φοβάμαι μήπως τα αγοράσω και τελικά μείνουν στο συρτάρι.','Τι θα θέλατε να ελέγξετε πρώτα;','Μπορώ να τα δοκιμάσω πρώτα;','Να ελέγξουμε μαζί τους όρους δοκιμής και τις διαθέσιμες ημέρες;','Ναι, ας κλείσουμε ραντεβού.']
const scenarios=[demoLines,
 ['Πήρα ακουστικά 2.000 ευρώ και δεν τα χρησιμοποίησα ποτέ.','Πώς θέλετε να συνεχίσουμε;','Θα το σκεφτώ.'],
 ['Μπορώ να διαθέσω μέχρι 900 ευρώ.','Πώς θέλετε να συνεχίσουμε;','Θα το σκεφτώ.'],
 ['Αποφασίζουμε μαζί με τη σύζυγό μου.','Πώς θέλετε να συνεχίσουμε;','Θα το σκεφτώ.']]
const scenario=()=>scenarios[$('scenario').selectedIndex]||demoLines
$('scenario').onchange=()=>{n=3;demo()}
let rows=[],practice=true,n=3,variant=false,stream,rec,ctx,timer,epoch=0,active=false,cal=-1,profiles=[[],[]],frames=[],sample=[],last=-1e6,startAt=0,readyAt=0,levels=[],floor=-65,calStart=0,requested=false,interim='',engineBusy=false,ai=null,revision=0
let events=[],zero=now(),lastChange='',roleGuess=-1,forced=null,lastProbe=0,readingStart=null
let cachedAdvice=null,cachedRevision=-1,lastCustomer='',lastResponse=''
const roles=['Πελάτης','Πωλητής']
function eventLog(kind,extra=''){
 if(practice)return
 events.push([Math.round(now()-zero),kind,extra].join(' '))
 if(events.length>400)events.shift()
 $('diagSummary').textContent='Προσωρινές μεταγραφές '+events.filter(x=>x.includes(' partial ')).length+' · Φράσεις διαλόγου '+events.filter(x=>x.includes(' final ')).length+' · Αλλαγές κάρτας '+events.filter(x=>x.includes(' card ')).length
}
const samples=['Τι σας έφερε σήμερα εδώ','Μου φαίνονται ακριβά τα ακουστικά','Τι θα σας βοηθούσε','Μπορώ να τα δοκιμάσω πρώτα']
function testMatch(t){
 const x=norm(t).split(' ')
 const errors=samples.map(line=>{
  const y=norm(line).split(' ')
  let d=y.map((_,i)=>i+1);d.unshift(0)
  for(const w of x){
   let next=[d[0]+1]
   for(let j=0;j<y.length;j++)next.push(Math.min(d[j+1]+1,next[j]+1,d[j]+Number(w!==y[j])))
   d=next
  }
  return d.at(-1)
 })
 const n=Math.min(...errors)
 return n<=2?' sample='+(errors.indexOf(n)+1)+' edits='+n:''
}
function reportText(){return (window.localStart?'Echo Sales 13':'Echo 8')+' · ms · '+(window.localStart?'Mac':R?'WebSpeech':'No ASR')+'\n'+events.join('\n')}
$('report').onclick=async()=>{let data=reportText();try{await navigator.clipboard.writeText(data);$('copied').textContent='Αντιγράφηκαν. Επικόλλησέ τα στη συνομιλία.'}catch{window.prompt('Αντιγραφή διαγνωστικών',data)}}
function localAdvice(list){
 const a=coach(list),r=list.at(-1)
 if(!practice&&r?.s===0&&a.alt&&a.q===lastResponse&&norm(r.t)!==lastCustomer&&a.stage!=='Λήξη')return {...a,q:a.alt,alt:a.q}
 return a
}
function estimate(data){
 if(data.length<5)return -1
 let i=data.length-1
 while(i>0&&data.length-i<22&&data[i].time-data[i-1].time<600)i--
 const slice=data.slice(i),first=identify(slice,profiles)
 if(first>=0||slice.length<8||profiles.some(v=>!v.length))return first
 // Use pitch only as a secondary cue when both reference voices are well separated.
 const pitch=median(slice.map(f=>f.v[0])),d=profiles.map(v=>Math.abs(pitch-v[0]))
 const best=+(d[1]<d[0])
 if(Math.abs(profiles[0][0]-profiles[1][0])<1.6||d[best]>.62||d[1-best]<1.25)return -1
 const consistent=slice.filter(f=>Math.abs(f.v[0]-profiles[best][0])<.9).length
 return consistent>=slice.length*.75?best:-1
}
function speakerNow(){
 if(forced!==null)return forced
 if(window.localStart&&window.draftSpeaker!=null)return window.draftSpeaker
 if(window.localStart&&channel()>=0)return channel()
 const selected=+$('speaker').value
 return selected<0?roleGuess:selected
}
function markRole(role){
 if(role===roleGuess)return
 roleGuess=role;eventLog('role',role)
 if(interim)preview()
}
function fixRole(s){
 if(interim){forced=s;preview()}
 else if(rows.length){let r=rows.at(-1);r.s=s;r.estimated=false;refresh()}
 eventLog('correct-role',s)
}
$('clientFix').onclick=()=>fixRole(0)
$('sellerFix').onclick=()=>fixRole(1)
$('editLine').onclick=()=>{
 const r=rows.at(-1);if(!r||interim)return
 const value=window.prompt('Διόρθωσε την τελευταία φράση',r.t)?.trim()
 if(value&&rows.at(-1)===r){r.t=value;eventLog('edit');refresh()}
}
function committed(){
 if(cachedRevision!==revision){
  cachedRevision=revision
  let r=rows.at(-1)
  cachedAdvice=localAdvice(r?.s===-1?[...rows.slice(0,-1),{...r,s:0}]:rows)
  if(!practice&&r?.s===0){lastCustomer=norm(r.t);lastResponse=cachedAdvice.q}
 }
 return cachedAdvice
}
function push(t,s,m={},estimated=false){if(!t.trim())return;rows.push({t:t.trim(),s,m,estimated});refresh()}
function refresh(){
 revision++;ai=null;variant=false;$('log').replaceChildren()
 rows.forEach(r=>{
 let d=document.createElement('div');d.className='msg'+(r.s===1?' me':'')
 let b=document.createElement('button');b.className='role';b.disabled=practice
 b.textContent=(r.s===-1?'Επιλογή ομιλητή':r.s?'Πωλητής':'Πελάτης')+(practice?'':r.estimated?' · εκτίμηση ▾':' ▾')
 b.onclick=()=>{r.s=r.s===0?1:0;r.estimated=false;refresh()}
 let v=document.createElement('div');v.className='bubble';v.textContent=r.t;d.append(b,v)
 if(r.s===-1){for(let i of [0,1]){let c=document.createElement('button');c.textContent=i?'Πωλητής':'Πελάτης';c.onclick=()=>{r.s=i;r.estimated=false;refresh()};d.append(c)}}
 $('log').append(d)})
 $('log').scrollTop=$('log').scrollHeight;$('count').textContent=practice?'Βήμα '+((n+1)/2)+' / '+Math.ceil(scenario().length/2):rows.length+' φράσεις'
 $('next').textContent=n===scenario().length?'Από την αρχή':'Συνέχεια διαλόγου →'
 let m=rows.filter(r=>!r.s).at(-1)?.m||{}
 $('tone').textContent=m.hz||'—';$('rate').textContent=m.pace||'—';$('gaps').textContent=m.gaps??'—'
 $('details').textContent=m.hz?'Τελευταία φράση πελάτη'+(m.max?' · Μεγαλύτερη παύση '+(m.max/1000).toFixed(1)+'″':'')+' · Αναμονή '+(waitTime(m)/1000).toFixed(1)+'″':'Οι μετρήσεις εμφανίζονται μετά την πρώτη φράση του πελάτη με ήχο.'
 $('hint').textContent=practice?'Ενδεικτικές μετρήσεις προσομοίωσης. Το μικρόφωνο είναι κλειστό.':'Οι αλλαγές στη φωνή επηρεάζουν την αναμονή και το μήκος της ερώτησης.'
 draw();display();if(window.refine)refine()
}
let draft=null,lastText=0,recognitionOnly=false,speechSince=0,firstVoice=0
function preview(){
 if(window.localStart){draft=null;display();return}
 draft=null
 if(interim.trim()){
  let role=speakerNow()
  const turn={t:interim.trim(),s:role<0?0:role,m:stats(window.previewFrames||frames,interim)}
  draft={advice:localAdvice([...rows,turn]),role}
 }
 display()
}
function display(){
 window.captureStatus?.()
 const tail=rows.at(-1),unknown=draft?draft.role<0:tail?.s===-1
 let a=draft?.advice||ai||committed()
 const retained=window.localStart&&!practice&&a.stage==='Ακρόαση'?window.recentAdvice?.():null
 if(retained)a=retained
 let cue=draft?'ΠΡΟΣΩΡΙΝΗ ΠΡΟΤΑΣΗ':'ΕΠΟΜΕΝΗ ΦΡΑΣΗ',q=variant&&!draft&&a.alt?a.alt:a.q,plan=a.why,stage=a.stage
 const speaking=active&&(now()-last<260||!!interim&&now()-lastText<500)
 if(retained)cue='ΤΕΛΕΥΤΑΙΑ ΠΡΟΤΑΣΗ · ΜΙΛΑ Ο ΠΩΛΗΤΗΣ'
 if(cal>=0){cue='ΡΥΘΜΙΣΗ';q=cal?'Μιλά μόνο ο πωλητής':'Μιλά μόνο ο πελάτης';plan='Διάβασε τη φράση πάνω από την κάρτα φυσικά, από τη θέση σου.';stage='Δείγμα '+(cal?1:2)+'/2'}
 else if(!a.alt&&!ai&&!draft)cue='ΚΑΘΟΔΗΓΗΣΗ'
 let timing=''
 if(cal<0&&!practice){
  if(retained)timing='Περιμένω την επόμενη απάντηση του πελάτη.'
  else if(unknown)timing='Πρόταση αν μίλησε ο πελάτης · Επιβεβαίωσε τον ρόλο με ένα πάτημα.'
  else if(active&&stage!=='Λήξη')timing=speaking?'Ακούω ακόμη · Άφησε τη φράση να ολοκληρωθεί.':now()<readyAt?'Δώσε λίγο χρόνο για συνέχεια.':engineBusy?'Νέα μεταγραφή σε εξέλιξη…':draft?'Η διατύπωση μπορεί να αλλάξει.':rows.length&&tail.s===0?'Πρόταση για την τελευταία απάντηση':''
 }
 for(let [id,v] of Object.entries({q,plan,stage,cue,timing}))if($(id).textContent!==v)$(id).textContent=v
 $('alt').hidden=!!draft||cal>=0||!a.alt;$('alt').textContent=variant?'↻ Αρχική διατύπωση':'↻ Άλλη διατύπωση'
 $('state').textContent=practice?'Προσομοίωση':!active?'Σε παύση':cal>=0?'Ρύθμιση':recognitionOnly?'Μόνο κείμενο':now()-last<260?'Ομιλία':last>0?'Σιωπή '+Math.min(99,(now()-last)/1000).toFixed(1)+'″':'Ακρόαση'
 $('monitor').hidden=practice||cal>=0
 $('retry').hidden=!!window.localStart||!active||cal>=0||!R
 $('simple').hidden=!!window.localStart||!R||recognitionOnly||!active
 $('diagnostics').hidden=practice
 if(!practice&&cal<0){
  const current=interim||active&&now()-last<320&&frames.length>=5?speakerNow():tail?.s
  $('who').textContent=current===undefined?'':(roles[current]||'Αβέβαιος ομιλητής')+([-1,-3].includes(+$('speaker').value)&&current>=0?' · εκτίμηση':'')
  $('editLine').disabled=!!interim||!tail
  $('clientFix').disabled=$('sellerFix').disabled=!interim&&!tail
  if(q!==lastChange){lastChange=q;if(tail||interim)eventLog('card',draft?'preview':ai?'AI':'local')}

  let slow=active&&!window.localStart&&((firstVoice&&now()-Math.max(firstVoice,lastText)>4500)||(!lastText&&now()-speechSince>9500))
  $('statusText').textContent=!active?'Η ακρόαση είναι κλειστή.':slow?(recognitionOnly?'Δεν έρχονται λέξεις. Έλεγξε τη σύνδεση ή γράψε τη φράση.':'Δεν έρχονται λέξεις. Αν μιλάς, δοκίμασε «Μόνο μεταγραφή».'):recognitionOnly?'Μόνο μεταγραφή · Χωρίς μέτρηση τόνου':interim?'Ζωντανή μεταγραφή':engineBusy?'Μεταγραφή…':lastText||tail?'Τελευταία φράση':'Περιμένω τις πρώτες λέξεις…'
  const heard=interim||tail?.t||''
  if($('heard').textContent!==heard){$('heard').textContent=heard;$('heard').scrollTop=$('heard').scrollHeight}
 }
}
function draw(){
 let c=$('wave'),g=c.getContext('2d');g.clearRect(0,0,900,100)
 for(let i=0;i<100;i++){let h=practice?5+Math.abs(Math.sin(i*1.73)*Math.cos(i*.11+n)*Math.sin(i*.043))*85:levels.at(i-100)||4;g.fillStyle=h<8?'#d8deee':i>80?'#219686':'#7568d6';g.fillRect(i*9,50-h/2,5,h)}
}
function demo(){rows=scenario().slice(0,n).map((t,i)=>({s:i%2,t,m:{hz:[153,157,184,158,150][i/2],pace:[132,139,92,124,145][i/2],max:[400,520,1150,0,0][i/2],gaps:[1,1,2,0,0][i/2]}}));refresh()}
function mode(p){stop();practice=p;zero=now();events=[];lastChange=lastCustomer=lastResponse='';$('lag').textContent=$('copied').textContent='';$('diagSummary').textContent='Περιμένω την έναρξη ακρόασης.';rows=[];profiles=[[],[]];window.resetVoices?.();$('speaker').value=window.localStart?(window.personalEnabled?-3:-2):0;$('phrase').value='';$('demo').classList.toggle('on',p);$('live').classList.toggle('on',!p);$('practice').hidden=!p;$('controls').hidden=$('entry').hidden=p;$('help').textContent=p?'Προχώρησε στον διάλογο και δες πώς αλλάζει η ερώτηση.':window.localStart?'Κράτα Space όταν μιλάς εσύ. Για αυτόματη εκτίμηση επίλεξε Ρύθμιση φωνών.':'Προεπιλογή «Πελάτης». Άλλαξε ομιλητή ή πάτησε το όνομα για διόρθωση.';if(p){n=3;demo()}else refresh()}
function stop(msg=''){
 window.endCapture?.();if(msg)eventLog('interrupted')
 if(active)eventLog('stop')
 clearASR()
 roleGuess=-1;forced=readingStart=null;epoch++;draft=null;lastText=firstVoice=0;recognitionOnly=false;active=false;cal=-1;clearInterval(timer);if(rec){rec.onend=null;rec.abort();rec=null}
 stream?.getTracks().forEach(t=>t.stop());ctx?.close();ctx=stream=null;frames=[];levels=[];sample=[];engineBusy=false;last=-1e6;readyAt=0
 $('mic').className='primary';$('mic').textContent='Έναρξη ακρόασης';$('setup').hidden=true;$('speaker').disabled=false;$('train').disabled=false;$('interim').textContent=interim='';$('err').textContent=msg;$('clock').textContent='';draw();display()
}
function say(t,data,role=+$('speaker').value,detected=-1){
 let s=role,guess=s<0,m=stats(data,t)
 if(forced!==null){s=forced;guess=false}
 else if(guess){
  s=detected>=0||window.localStart?detected:estimate(data)
  if(!window.localStart&&s<0&&data.length>=5&&now()-last<2000)s=roleGuess
  if(!window.localStart&&s<0&&data.length>=5)s=identify(data,profiles)
 }

 eventLog('final','role='+s+' words='+t.trim().split(/\s+/).length+($('diagnostics').open?testMatch(t):''))
 roleGuess=-1;forced=null;readingStart=null
 if(data.length)readyAt=Math.max(readyAt,data.at(-1).time+waitTime(m))
 push(t,s,m,guess)
}
let consumed=[],lastRaw='',lastAdvance=0,stalls=0,watchFrom=0,turnRole=-1,previousPartial='',restarting=false
function clearASR(){
 consumed=[];lastRaw='';lastAdvance=0;watchFrom=0;turnRole=-1;previousPartial='';stalls=0;restarting=false
}
function words(t){return t.trim().split(/\s+/).filter(Boolean)}
function finishPart(reason,count=Infinity){
 const tokens=words(interim)
 if(!tokens.length)return
 const part=tokens.slice(0,count),rest=tokens.slice(count)
 const n=rest.length?Math.round(frames.length*part.length/tokens.length):frames.length
 const data=frames.splice(0,n)
 consumed.push(...part)
 interim=rest.join(' ');draft=null;$('interim').textContent=interim
 eventLog('split',reason)
 const role=turnRole>=0?turnRole:roleGuess
 turnRole=-1
 say(part.join(' '),data,+$('speaker').value,role)
 if(rest.length){turnRole=role;preview()}
}
function remaining(text){
 const current=words(text)
 if(!consumed.length)return current.join(' ')
 // Keep prior segments fixed while Chrome revises the cumulative hypothesis.
 const n=Math.min(3,consumed.length,current.length)
 if(n&&current.length<consumed.length&&current.slice(0,n).every((w,i)=>norm(w)!==norm(consumed[i])))consumed=[]
 return current.slice(consumed.length).join(' ')
}
function recover(reason){
 if(!active||cal>=0||window.localStart||restarting||!rec)return
 const id=epoch,old=rec
 restarting=true
 if(interim)finishPart(reason)
 if(reason==='manual')stalls=0
 else stalls++
 eventLog('recover',reason+' attempt='+stalls)
 rec=null;old.onend=null;old.abort()
 frames=[];firstVoice=lastText=watchFrom=0;roleGuess=turnRole=-1;readingStart=null
 consumed=[];lastRaw=previousPartial='';last=-1e6;speechSince=now()
 if(stalls>2){
  if(!recognitionOnly){simpleStart();$('err').textContent='Δεν έρχονταν λέξεις. Ενεργοποιήθηκε μόνο μεταγραφή. Έλεγξε τον επιλεγμένο ρόλο.'}
  else stop('Η μεταγραφή δεν αποκρίνεται. Έλεγξε τη σύνδεση του Chrome και ξεκίνησε ξανά.')
  return
 }
 $('err').textContent='Επανεκκίνηση μεταγραφής…'
 setTimeout(()=>{if(id===epoch&&active){restarting=false;speech(id)}},350)
}
$('retry').onclick=()=>recover('manual')
function checkASR(time){
 if(!active||cal>=0||window.localStart||!rec||restarting)return
 if(interim&&time-lastAdvance>350&&((frames.length&&time-last>820)||time-lastAdvance>1800))finishPart('pause')
 if(!recognitionOnly&&frames.length>=4&&!watchFrom)watchFrom=Math.max(lastAdvance,frames[0].time)
 if(watchFrom&&time-watchFrom>=4800&&(recognitionOnly||frames.length>=4&&time-frames.at(-1).time<1700))recover('no-progress')
}
function speech(id){
 if(!R){stop('Ο browser δεν υποστηρίζει μεταγραφή. Άνοιξε τη σελίδα στον Chrome ή γράψε τη φράση στον διάλογο.');return}
 let r=rec=new R(),done=0,finals=[]
 r.lang='el-GR';r.continuous=!recognitionOnly;r.interimResults=true;r.maxAlternatives=3
 const current=()=>id===epoch&&rec===r&&active
 r.onstart=()=>{if(current()){eventLog('asr-start');if($('err').textContent==='Επανεκκίνηση μεταγραφής…')$('err').textContent=''}}
 r.onspeechstart=()=>{if(current()&&readingStart===null){readingStart=now();eventLog('speech');if(recognitionOnly)watchFrom=now()}}
 r.onresult=e=>{
  if(!current())return
  if(e.results.length<done||done&&e.results.length===done&&e.resultIndex===0&&(!e.results[0].isFinal||finals[0]!==e.results[0][0].transcript.trim())){
   done=0;finals=[];eventLog('index-reset')
  }
  let pending=[],results=[]
  for(let j=done;j<e.results.length;j++){
   let z=e.results[j],text=z[0].transcript.trim()
   if(z.isFinal){finals[j]=text;done=j+1;if(text)results.push(text)}
   else if(text)pending.push(text)
  }
  const raw=pending.join(' '),key=norm(raw)
  if(!results.length&&(!key||key===lastRaw))return
  const fresh=(results.length?norm(results.join(' '))!==lastRaw&&!!remaining(results.join(' ')):!!remaining(raw))
  if(fresh){
   if(readingStart!==null){
    const delay=Math.round(now()-readingStart);$('lag').textContent='Νέο κείμενο σε '+delay+' ms';eventLog('first-text',delay);readingStart=null
   }
   lastAdvance=lastText=now();firstVoice=watchFrom=stalls=0
  }
  if(results.length){
   // A final result can cover several turns already shown from interim text.
   const combined=results.join(' ')
   const allWords=words(combined)
   const carry=pending.length&&consumed.length>allWords.length&&norm(allWords[0])===norm(consumed[0])?consumed.slice(allWords.length):[]
   interim=remaining(combined);draft=null
   while(words(interim).length>20)finishPart('length',16)
   if(interim)finishPart('browser')
   consumed=carry;lastRaw=previousPartial=''
  }
  lastRaw=key;interim=remaining(raw);draft=null
  if(interim){
   if(turnRole<0)turnRole=roleGuess
   while(words(interim).length>=20)finishPart('length',16)
   const metric='words='+words(interim).length+' role='+speakerNow()
   if(previousPartial!==metric){eventLog('partial',metric);previousPartial=metric}
  }
  $('interim').textContent=interim;preview()
 }
 r.onerror=e=>{
  if(!current())return
  eventLog('asr-error',['network','aborted','no-speech','not-allowed','audio-capture','service-not-allowed','language-not-supported'].includes(e.error)?e.error:'other')
  if(e.error==='no-speech')return
  if(e.error==='audio-capture'&&!recognitionOnly){simpleStart();return}
  if(e.error==='network'&&stalls<2){recover('network');return}
  stop('Η μεταγραφή σταμάτησε ('+e.error+'). Έλεγξε την άδεια μικροφώνου και τη σύνδεση στον Chrome ή γράψε τη φράση.')
 }
 r.onend=()=>{
  if(!current())return
  if(interim)finishPart('end')
  consumed=[];lastRaw=previousPartial='';eventLog('asr-end')
  setTimeout(()=>{if(current()){done=0;finals=[];eventLog('restart');try{r.start()}catch{stop('Η ακρόαση διακόπηκε.')}}},300)
 }
 try{r.start()}catch{stop('Δεν ξεκίνησε η μεταγραφή.')}
}
function simpleStart(){
 if(!active||window.localStart)return
 stop();eventLog('transcript-only');active=true;recognitionOnly=true;startAt=speechSince=now()
 if($('speaker').value==='-1')$('speaker').value=0
 $('mic').className='danger';$('mic').textContent='Διακοπή';$('train').disabled=true
 timer=setInterval(()=>{checkASR(now());display();$('clock').textContent=new Date(now()-startAt).toISOString().slice(14,19)},200)
 display();speech(epoch)
}
$('simple').onclick=simpleStart
function calibrate(s){eventLog('calibrate',s);cal=s;$('progress').textContent='Ετοιμαστείτε…';sample=[];calStart=now()+(window.localStart?600:1600);$('setup').hidden=false;$('speaker').disabled=true;$('read').textContent=(s?'Πωλητής':'Πελάτης')+(window.localStart?' · «Σήμερα θα συζητήσουμε με ηρεμία για όσα έχουν σημασία για εμάς.»':' · «Σήμερα θα συζητήσουμε με ηρεμία για το τι έχει σημασία και για το πώς μπορούμε να βρούμε μια καλή λύση μαζί.»')}
function begin(id){eventLog('listen','role='+$('speaker').value);speechSince=now();cal=-1;$('setup').hidden=true;$('speaker').disabled=false;last=-1e6;frames=[];readyAt=0;sample=[];if(window.localStart)window.beginCapture(id);else speech(id)}
async function start(){
 let id=++epoch;active=true;$('err').textContent='';$('mic').className='danger';$('mic').textContent='Διακοπή';$('train').disabled=true
 try{
 ctx=new AudioContext();await ctx.resume();if(id!==epoch)return
 let s=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,...(window.localStart&&$("device").value?{deviceId:{exact:$("device").value}}:{}),autoGainControl:false,noiseSuppression:true}})
 if(id!==epoch)return s.getTracks().forEach(t=>t.stop())
 stream=s;let src=ctx.createMediaStreamSource(s),a=ctx.createAnalyser();a.fftSize=4096;a.smoothingTimeConstant=.25;src.connect(a)
 let x=new Float32Array(4096),bins=new Float32Array(2048),sr=ctx.sampleRate
 startAt=now();floor=-64
 timer=setInterval(()=>{
 let time=now();a.getFloatTimeDomainData(x);let e=0;for(let v of x)e+=v*v;let db=10*Math.log10(e/x.length+1e-10)
 if(db<floor+8)floor=Math.max(-82,floor*.96+db*.04)
 let hz=db>Math.max(-58,floor+9)?fundamental(x,sr):0
 levels.push(hz?Math.max(9,Math.min(94,(db+65)*2)):4);if(levels.length>100)levels.shift()
 if(hz){
 a.getFloatFrequencyData(bins);let v=[Math.log2(hz)*4],lo=120
 for(let hi of [350,650,1000,1500,2200,3200,4500]){let energy=0;for(let k=Math.ceil(lo*4096/sr);k<hi*4096/sr;k++)energy+=10**(bins[k]/10);v.push((10*Math.log10(energy+1e-12)-db)/12);lo=hi}
 let f={time,hz,v}
 if(cal>=0){if(!window.localStart&&time>=calStart)sample.push(f)}
 else{
 if(time-last>600){
  if(interim&&time-lastAdvance>220&&!window.localStart)finishPart('gap')
  readingStart=time;eventLog('voice');roleGuess=-1
 }
 if(!firstVoice)firstVoice=time;last=time;frames.push(f);
 if(!window.localStart&&+$('speaker').value===-1&&time-lastProbe>=180&&frames.length>=5){
  lastProbe=time;const candidate=estimate(frames)
  if(candidate>=0&&interim&&turnRole>=0&&candidate!==turnRole&&!window.localStart){
   const keep=frames.splice(Math.max(0,frames.length-6));finishPart('speaker');frames=keep
  }
  if(candidate>=0&&interim)turnRole=candidate
  if(candidate>=0||roleGuess<0)markRole(candidate)
 }
 if(frames.length>1500)frames.shift();readyAt=time+1250}
 }
 if(cal>=0&&!window.localStart){
 $('progress').textContent=time<calStart?'Ετοιμαστείτε…':'Μιλήστε τώρα · '+Math.round(sample.length/70*100)+'%'
 if(sample.length>=70){profiles[cal]=vector(sample);window.enroll?.(cal);if(cal)calibrate(0);else{if(!window.localStart&&Math.hypot(...profiles[0].map((x,i)=>x-profiles[1][i]))<.85)$('err').textContent='Παρόμοιες φωνές. Έλεγχε την απόδοση κάθε φράσης ή διάλεξε χειροκίνητα ομιλητή.';begin(id)}}
  }else if(!window.localStart){checkASR(time);if(time-last>5500&&frames.length){frames=[];roleGuess=-1;watchFrom=0;firstVoice=0}}
 $('clock').textContent=new Date(time-startAt).toISOString().slice(14,19);draw();display()
 },45)
 if(!window.localStart&&!R){stop('Η μεταγραφή δεν υποστηρίζεται. Δοκίμασε Chrome ή γράψε κείμενο.');return}
 if(window.localStart){await localStart(id);if(epoch!==id)return}
 if(requested||($('speaker').value==='-1'&&(!profiles[0].length||!profiles[1].length)))calibrate(1);else begin(id)
 display()
 }catch{if(id===epoch&&R&&!window.localStart){simpleStart();return}if(id===epoch)stop('Δεν άνοιξε το μικρόφωνο. Έλεγξε την άδεια και άνοιξε τη σελίδα σε εξωτερικό browser.')}
}
function consent(train){requested=train;$('ok').checked=false;$('go').disabled=true;$('consent').showModal()}
$('train').onclick=()=>{$('speaker').value=-1;consent(true)}
$('mic').onclick=()=>active?(window.drainCapture?window.drainCapture():stop()):consent(false)
$('ok').onchange=()=>{$('go').disabled=!$('ok').checked}
$('cancel').onclick=()=>$('consent').close()
$('go').onclick=()=>{if($('ok').checked){$('consent').close();start()}}
$('skip').onclick=()=>{$('speaker').value=0;begin(epoch)}
$('speaker').onchange=()=>{if(active&&+$('speaker').value===-1&&(!profiles[0].length||!profiles[1].length||recognitionOnly)){if(window.localStart){window.recalibrate?.();return}stop();consent(true)}else preview()}
$('entry').onsubmit=e=>{e.preventDefault();let t=$('phrase').value.trim();if(t){interim='';draft=null;$('interim').textContent='';push(t,Math.max(0,+$('speaker').value),stats(frames,t));frames=[];$('phrase').value=''}}
$('alt').onclick=()=>{variant=!variant;display()}
$('reset').onclick=()=>mode(false);$('demo').onclick=()=>{if(!practice)mode(true)};$('live').onclick=()=>{if(practice)mode(false)}
$('next').onclick=()=>{n=n===scenario().length?1:n+2;demo()}
window.onpagehide=()=>stop();mode(true)
