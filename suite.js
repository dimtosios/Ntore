const can=action=>state.me.actions.includes(action);
const opts=names=>names.map(n=>[n,n]);
const fold=(title,body)=>'<details><summary>'+esc(title)+'</summary>'+body+'</details>';
const card=(title,body)=>'<article><h2>'+esc(title)+'</h2>'+body+'</article>';
const panel=(title,body)=>'<h1>'+esc(title)+'</h1><div class="ops">'+body+'</div>';
const hidden=(key,value)=>`<input type="hidden" name="${key}" value="${esc(value)}">`;
const numeric=['id','qty','line','target','table','rate','guests','vat','weekday','priority','x','y'];
const places=()=>['Κουζίνα',...Object.keys(state.stores)];
function task(action,fields,title){
  return `<form onsubmit="event.preventDefault();runTask(this,'${action}')"><div class="fields">${fields}</div><button class="primary">${esc(title)}</button></form>`;
}
function runTask(f,action){
  const data=new FormData(f),p=Object.fromEntries(data);
  for(const key of numeric)if(key in p)p[key]=+p[key];
  for(const key of ['price','amount','cash'])if(key in p)p[key]=cents(p[key]);
  for(const key of ['active','local','weight'])if(key in p)p[key]=p[key]==='on';
  if(data.has('sites'))p.sites=data.getAll('sites');
  if(action==='price_rule')p.recipe=Object.fromEntries([...f.querySelectorAll('[data-mat]')].filter(e=>+e.value).map(e=>[e.dataset.mat,+e.value]));
  act({...p,action});
}
function labelOrder(o){
  return (o.channel==='delivery'?'Διανομή':o.channel==='pickup'?'Παραλαβή':'Τραπέζι '+o.table)+' · #'+o.id;
}
function itemActions(o){
  if(!o.meta)return '';
  return join(o.lines,([name,q],i)=>{
    const fields=hidden('id',o.id)+hidden('line',i)+amountField('Ποσότητα','qty',1,'min="1" max="'+q+'"');
    const buttons=[];
    if(can('cancel_item'))buttons.push(task('cancel_item',fields+choice('Υλικά','mode',[['restore','Επαναφορά'],['waste','Φύρα']])+requiredText('Αιτία','reason'),'Ακύρωση είδους'));
    if(!o.dispatch && !o.pending.includes(o.stations[i])){
      buttons.push(task('pay_item',fields+choice('Τρόπος','method',[['cash','Μετρητά'],['card','Κάρτα']]),'Είσπραξη είδους'));
      if(can('split_move'))buttons.push(task('split_move',fields+amountField('Σε τραπέζι','target'),'Μεταφορά είδους'));
    }
    return buttons.length?fold(name+' · Ανά είδος',buttons.join('')):'';
  });
}
function taxes(orders){
  const map=new Map();
  for(const o of orders)for(const {rate,net,tax} of o.breakdown){
    const pair=map.get(rate)||[0,0];
    map.set(rate,[pair[0]+net,pair[1]+tax]);
  }
  return join([...map],([rate,[net,tax]])=>row('Καθαρή αξία '+money(net)+' · ΦΠΑ '+rate+'%',money(tax)));
}
function taxReceipt(o){
  if(!o.group)return '';
  return row('Τύπος',esc(o.document||'Λιανική'))+taxes(state.orders.filter(x=>x.group===o.group))+row('Μετρητά / Κάρτα',money(o.cash)+' / '+money(o.card))+
    (o.reversal?'ΑΝΤΙΛΟΓΙΣΜΟΣ · '+esc(o.reversal.reason):'');
}
function refunds(o){
  if(o.reversal)return ' · Αντιλογισμός';
  return can('reverse')&&state.shiftOpen&&o.shift===state.shifts.at(-1)?.id?fold('Αντιλογισμός #'+o.id,task('reverse',hidden('id',o.id)+requiredText('Αιτία','reason'),'Επιστροφή πληρωμής')):'';
}
function cashEntries(sh){
  if(!sh||sh.closed)return '';
  return fold('Κινήσεις συρταριού',task('drawer',choice('Κίνηση','kind',[['in','Εισροή'],['out','Εκροή']])+euros('Αξία €','amount')+requiredText('Αιτία','reason'),'Καταγραφή')+join(sh.entries||[],e=>row(esc(e.actor+' · '+e.reason),money(e.amount))));
}
function reception(){
  const q=state.queue;
  return card('Αναμονή',fold('Νέα παρέα',task('wait',requiredText('Όνομα','name')+amountField('Άτομα','guests',2),'Προσθήκη στην ουρά'))+
    join(q,x=>row(esc(x.name)+' · '+x.guests+' άτομα · '+Math.floor((Date.parse(x.end)||Date.now())/60000-Date.parse(x.time)/60000)+'′',
      x.status==='waiting'?button('Κλήση',`act({action:'call',id:${x.id},status:'called'})`)+button('Ακύρωση',`act({action:'call',id:${x.id},status:'cancelled'})`):x.status==='called'?'Κλήθηκε':'Ακυρώθηκε')))+
    (can('assign')?card('Ανάθεση',task('assign',amountField('Τραπέζι','table')+choice('Σερβιτόρος','waiter',opts(state.team.filter(x=>x[2]&&['floor','owner'].includes(x[1])).map(x=>x[0]))),'Ανάθεση')):'');
}
function traceView(){
  const items=Object.entries(state.registry);
  function details(uid){
    const chain=new Set([uid]),ids=new Set(),outputs=[];
    for(const [key,r] of items){
      if(r.inputs.some(p=>chain.has(p.uid))){chain.add(key);outputs.push(esc(r.name)+' #'+key)}
      if(chain.has(key))r.tickets.forEach(t=>ids.add(t));
    }
    const r=state.registry[uid];
    return row('Παραγωγές',outputs.join(', ')||'—')+row('Δελτία',[...ids].join(', ')||'—')+
      row('Πηγές',r.inputs.map(x=>'#'+x.uid+' × '+x.qty).join(', ')||'—')+
      (r.blocked?'Δέσμευση · '+esc(r.reason):can('recall')?task('recall',hidden('uid',uid)+requiredText('Αιτία','reason'),'Ανάκληση παρτίδας'):'');
  }
  return card('Ιχνηλασιμότητα',join(items.reverse(),([key,r])=>fold('#'+key+' · '+r.name+' · '+r.lot+(r.blocked?' · ΔΕΣΜΕΥΣΗ':''),details(key))));
}
function purchaseComparison(){
  const rows=new Map();
  for(const d of state.documents)for(const l of d.lines){
    const key=d.supplier+' '+l.name;
    if(!rows.has(key))rows.set(key,{name:l.name,v:state.suppliers[d.supplier-1].name,buy:0,back:0});
    const x=rows.get(key);
    if(d.kind==='INV'){x.buy+=l.qty;x.invoice=l.net/l.qty}
    if(d.kind==='PO')x.offer=l.net/l.qty;
    if(d.kind==='RETURN')x.back+=l.qty;
  }
  return card('Σύγκριση προμηθευτών',join([...rows.values()].sort((a,b)=>a.name.localeCompare(b.name)),x=>{
    const n=unit(x.name)==='τεμ.'?1:1000;
    return row(esc(x.name)+' · '+esc(x.v)+'<br><small>Παραγγελία / αγορά ανά '+n+' '+unit(x.name)+'</small>',
      (x.offer?money(n*x.offer):'—')+' / '+(x.invoice?money(n*x.invoice):'—')+'<br>Επιστροφές '+(x.buy?(100*x.back/x.buy).toFixed(1)+'%':'—'));
  }));
}
function pricing(){
  const dish=choice('Είδος','dish',opts(Object.keys(state.menu)));
  const rules={zone:'Επιβράβευση περιοχής',area:'Αίθουσα',channel:'Κανάλι',document:'Τύπος λογαριασμού',customer:'Πελάτης',happy:'Happy hour',event:'Εκδήλωση',combo:'Συνδυασμός'};
  return panel('Τιμολόγηση',card('Κωδικός και αποθήκη',task('price_rule',dish+hidden('rule','item')+requiredText('Κωδικός','code')+
    choice('Ανάλωση από','location',opts(places()))+amountField('ΦΠΑ εντός τιμής %','vat',0,'min="0" max="100"')+
    '<label><input type="checkbox" name="weight"> Τιμή και συνταγή ανά kg, πώληση σε g</label><label><input type="checkbox" name="local"> Εξαίρεση από κεντρικές τιμές</label>','Εφαρμογή ρυθμίσεων'))+
    card('Νέος κανόνας','<small>Προτεραιότητα από χαμηλή σε υψηλή. Ο τελευταίος κανόνας ίδιου τύπου υπερισχύει. Ο συνδυασμός ισχύει σε ίσες ποσότητες όταν συμφέρει.</small>'+
    join(Object.entries(rules),([key,title])=>fold(title,task('price_rule',hidden('rule',key)+dish+euros('Τελική τιμή €','price')+
      (key==='combo'?choice('Μαζί με','second',opts(Object.keys(state.menu))):
       ['happy','event'].includes(key)?choice('Ημέρα για Happy hour','weekday',['Δευ','Τρί','Τετ','Πέμ','Παρ','Σάβ','Κυρ'].map((x,i)=>[i,x]))+
       field('Από','start','',key==='happy'?'time':'datetime-local','required')+field('Έως','end','',key==='happy'?'time':'datetime-local','required'):
       (key==='document'?choice('Τύπος λογαριασμού','keyValue',opts(['Λιανική','Τιμολόγιο'])):requiredText(key==='channel'?'hall / pickup / delivery':title,'keyValue'))+fold('Εναλλακτική συνταγή',join(Object.keys(state.stock),n=>field(n,'mat','','number',`min="0" data-mat="${esc(n)}"`)))),'Νέα τιμή'))))+
    card('Κανόνες',join(state.pricing,(r,i)=>row(esc([r.dish,rules[r.rule],r.key||r.second||r.start,r.end||''].join(' '))+' · '+money(r.price),button('Αφαίρεση',`act({action:'remove_rule',index:${i}})`))))+
    card('Κατάλογος',join(Object.entries(state.menu),([n,m])=>row(esc(n)+' · '+esc(m.code||'—')+'<br>'+esc(m.location||'Κουζίνα'),money(m.price)+(m.weight?' / kg':'')+' · '+(m.vat||0)+'%'))));
}
function network(){
  const all=Object.entries(state.locations),companies=new Map(),zones=new Map();
  const summary=join(all,([k,name])=>{
    const x=state.network[k];
    companies.set(x.company,(companies.get(x.company)||0)+x.sales);
    for(const [z,v] of Object.entries(x.zones))zones.set(z,(zones.get(z)||0)+v);
    return card(name,row(esc(x.company),money(x.sales))+row('Αγορές / επιστροφές',money(x.purchases)+' / '+money(x.returns))+row('Φύρα',money(x.waste))+
      (k===state.site?'Ενεργό σημείο':button('Επιλογή',`act({action:'switch',dest:'${k}'})`)));
  })+card('Εταιρείες',join([...companies],([k,v])=>row(esc(k),money(v))))+card('Πωλήσεις ανά περιοχή',join([...zones],([k,v])=>row(esc(k),money(v))));
  if(!can('branch'))return panel('Δίκτυο',summary);
  const points=join(all,([k,v])=>`<label><input type="checkbox" name="sites" value="${k}"> ${esc(v)}</label>`);
  return panel('Δίκτυο',summary+card('Επιβράβευση περιοχής',task('reward',requiredText('Ζώνη διανομής','zone')+choice('Είδος','dish',opts(Object.keys(state.menu)))+euros('Τελική τιμή €','price'),'Προσφορά σε όλα τα σημεία'))+card('Νέο κατάστημα',task('branch',requiredText('Εταιρεία','company')+requiredText('Κατάστημα','title'),'Δημιουργία'))+
    card('Πρόσβαση',task('grant',choice('Χειριστής','login',opts(state.team.filter(x=>x[1]!=='owner').map(x=>x[0])))+points,'Ενημέρωση πρόσβασης'))+
    card('Κεντρικός κατάλογος',task('bulk',choice('Είδος','dish',opts(Object.keys(state.menu)))+euros('Τιμή €','price')+'<label><input type="checkbox" name="active" checked> Ενεργό</label>'+points,'Μαζική ενημέρωση'))+
    (all.length>1?card('Ενδοδιακίνηση',task('ship',choice('Προορισμός','dest',all.filter(x=>x[0]!==state.site))+material('Υλικό','name')+amountField('Ποσότητα','qty'),'Μεταφορά από κουζίνα')):''));
}
function takeaway(){
  const orders=state.orders.filter(o=>o.dispatch);
  const completed=orders.filter(o=>o.status==='closed');
  const times=completed.filter(o=>o.finished&&Object.keys(o.finished).length).map(o=>Math.max(...Object.values(o.finished).map(Date.parse))-Date.parse(o.created));
  const avg=times.length?Math.round(times.reduce((a,b)=>a+b)/times.length/60000):state.shop.minutes;
  const open=orders.filter(o=>['ready','queue'].includes(o.status));
  const eta=o=>Date.parse(o.dispatch.promise)-60000*(o.status==='ready'?0:avg);
  open.sort((a,b)=>eta(a)-eta(b));
  const couriers=new Map();
  for(const o of completed)if(o.dispatch.courier&&!o.reversal){
    const c=o.dispatch.courier;
    couriers.set(c,(couriers.get(c)||0)+o.total);
  }
  const route=open.filter(o=>o.channel==='delivery').sort((a,b)=>a.dispatch.zone.localeCompare(b.dispatch.zone));
  return panel('Παραλαβή και διανομή',card('Νέα παραγγελία',`<form id="take" onsubmit="event.preventDefault();sendTake(this)">
    ${field('Τηλέφωνο','phone','','tel','required')}<button type="button" onclick="lookupPhone(this.form)">Ιστορικό και επανάληψη</button><div id="past"></div>
    ${requiredText('Πελάτης','customer')}${choice('Τύπος λογαριασμού','document',opts(['Λιανική','Τιμολόγιο']))}${choice('Κανάλι','channel',[['pickup','Παραλαβή'],['delivery','Διανομή']])}
    ${field('Υπόσχεση','promise',localDay()+'T21:00','datetime-local','required')}
    ${field('Διεύθυνση διανομής','address','')}${field('Ζώνη','zone','')}
    <small>Θέση στο τοπικό διάγραμμα διανομής (0–100)</small>
    ${amountField('Χ','x',50,'min="0" max="100"')}${amountField('Υ','y',50,'min="0" max="100"')}
    ${join(Object.entries(state.menu),([name,m],i)=>field(name+(m.weight?' · g':'')+' · '+money(m.price),'d'+i,0,'number','min="0"'))}
    <button class="primary">Αποστολή για παρασκευή</button></form>`)+
    card('Σειρά εκτέλεσης','<small>Βάσει υπόσχεσης και '+(times.length?'μέσης':'αρχικής')+' διάρκειας '+avg+'′</small>'+
    join(open,o=>{
      const d=o.dispatch;
      return bill(o)+row(esc(d.customer+' · '+d.phone),d.promise.replace('T',' '))+row('Προτεινόμενη έναρξη',localTime(eta(o)))+
        row(esc(d.address||'Παραλαβή'),d.stage==='sent'?'Σε διανομή':d.ready?'🔔 Έτοιμο':'Σε παρασκευή')+
        (o.channel==='delivery'&&d.stage==='prep'?esc(d.courier||'Χωρίς ανάθεση')+
        (d.courier&&d.ready?button('Αναχώρηση',`act({action:'depart',id:${o.id}})`):''):
        (d.ready?task('settle',hidden('table',o.table)+field('Μετρητά € (υπόλοιπο κάρτα)','cash',(o.total/100).toFixed(2),'number','min="0" step="0.01" required'),'Παράδοση και είσπραξη'):''));}))+
    card('Διανομείς',task('courier',amountField('Κωδικός δελτίου','id')+requiredText('Διανομέας','courier'),'Ανάθεση')+
      join([...couriers],([k,v])=>row(esc(k),money(v))))+
    card('Τοπική διαδρομή','<div id="route"><div class="map">'+join(route,({dispatch:d,id})=>`<b style="left:${d.x}%;top:${d.y}%">${id}</b>`)+'</div>'+
    join(route,({dispatch:d,id})=>row(esc(d.zone+' · #'+id+' · '+d.address),esc(d.courier||'—')))+'</div>'+button('Εκτύπωση διαδρομής',"printBlock('route')")));
}
function lookupPhone(f){
  const found=state.orders.filter(o=>o.dispatch?.phone===f.elements.phone.value&&o.status!=='cancelled');
  document.querySelector('#past').innerHTML=join(found,o=>row(labelOrder(o),money(o.total)))||'Δεν βρέθηκε';
  if(!found.length)return;
  const o=found.at(-1);
  for(const key of ['customer','address','zone','x','y'])f.elements[key].value=o.dispatch[key]??(key==='x'||key==='y'?50:'');
  f.elements.channel.value=o.channel;
  Object.keys(state.menu).forEach((n,i)=>f.elements['d'+i].value=o.lines.find(l=>l[0]===n)?.[1]||0);
}
function sendTake(f){
  const p=Object.fromEntries(new FormData(f));
  const items=Object.fromEntries(Object.keys(state.menu).map((k,i)=>[k,+p['d'+i]]).filter(x=>x[1]));
  confirmPrice({...p,x:+p.x,y:+p.y,action:'send',items});
}
function codeOrder(f){
  const i=Object.values(state.menu).findIndex(m=>m.code===f.sku.value);
  if(i<0){alertBox.textContent='Δεν βρέθηκε κωδικός.';return}
  edit(i,+f.units.value);
}
let docKind='',ownTables=false,lineNotes={},clientName='',commonDue='';
function notes(name){
  const i=Object.keys(state.menu).indexOf(name),info=lineNotes[name]||{};
  return fold('Θέση και οδηγία',field('Θέση (0 για κοινό)','seat',info.seat||0,'number',`min="0" onchange="setLine(${i},'seat',+this.value)"`)+
    field('Οδηγία','instruction',info.instruction||'','text',`maxlength="100" oninput="setLine(${i},'instruction',this.value)"`));
}
function setLine(i,k,v){
  (lineNotes[Object.keys(state.menu)[i]]??={})[k]=v;
}
function kds(o,area){
  const times=o.stations.map((s,i)=>s===area?o.prep?.[i]||state.shop.minutes:0);
  const trigger=Date.parse(o.due)-Math.max(...times)*60000;
  return (o.due?row('Κοινή παράδοση '+o.due.slice(11),Date.now()>=trigger?'🔔 Έναρξη τώρα':'Έναρξη '+localTime(trigger)):'')+
    (can('priority')?fold('Προτεραιότητα '+(o.priority||0),task('priority',hidden('id',o.id)+amountField('Βαθμός','priority',o.priority||0,'min="0" max="99"'),'Αλλαγή σειράς')):'');
}
function printBlock(id){
  document.querySelector('#paper').innerHTML='<b>ΜΗ ΦΟΡΟΛΟΓΙΚΟ · '+esc(state.shop.title)+'</b>'+document.getElementById(id).innerHTML;
  window.print();
}
let previewNumber=0,pricingBusy=false;
async function quote(payload){
  const res=await fetch('/quote',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...payload,site:state.site})});
  if(res.status===401)throw Error('Χρειάζεται νέα σύνδεση.');
  const result=await res.json();
  if(!res.ok)throw Error(result.error||'Έλεγξε τα είδη.');
  return result;
}
async function previewTotal(){
  const target=document.getElementById('basketTotal'),seq=++previewNumber;
  if(!target)return;
  try{
    const q=await quote({action:'send',table,items:draft,guests:covers,document:docKind,customer:clientName});
    if(seq===previewNumber)target.textContent='Σύνολο γύρου · '+money(q.total);
  }catch(e){if(seq===previewNumber)target.textContent=e.message}
}
async function confirmPrice(payload){
  if(pricingBusy||busy)return;
  pricingBusy=true;
  const snapshot=JSON.parse(JSON.stringify(payload)),site=state.site;
  try{
    const q=await quote(snapshot);
    if(site!==state.site||JSON.stringify(payload)!==JSON.stringify(snapshot))throw Error('Η παραγγελία άλλαξε. Δοκίμασε ξανά.');
    if(q.lines.some(([k,n,v])=>v!==Math.round(state.menu[k].price*n/(state.menu[k].weight?1000:1))) &&
        !confirm('Ειδική τιμή · '+money(q.total)+' · Αποστολή;'))return;
    await act({...snapshot,expected:q.total,expectedLines:q.lines});
  }catch(e){alertBox.textContent=e.message;window.scrollTo(0,0)}
  finally{pricingBusy=false}
}
