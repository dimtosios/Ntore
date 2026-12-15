// Local restaurant operations. Monetary amounts cross the API in cents.
const docTitles={INV:'Τιμολόγιο με παραλαβή',PO:'Παραγγελία αγοράς',RETURN:'Επιστροφή με πίστωση',CREDIT:'Πίστωση αξίας',PAY:'Πληρωμή προμηθευτή'};
function localDay(offset=0){
  const d=new Date();
  d.setDate(d.getDate()+offset);
  return new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,10);
}
function choice(title,key,options,extra=''){
  return `<label>${esc(title)}<select name="${key}" ${extra}>${join(options,([k,v])=>`<option value="${esc(k)}">${esc(v)}</option>`)}</select></label>`;
}
const requiredText=(title,key)=>field(title,key,'','text','required maxlength="60"');
const amountField=(title,key,value='',attrs='min="1"')=>field(title,key,value,'number','required '+attrs);
const euros=(title,key)=>amountField(title,key,'','min="0.01" step="0.01"');
const material=(title,key,names=Object.keys(state.stock))=>choice(title,key,names.map(k=>[k,k+' · '+unit(k)]),'required');
function opForm(action,inputs,title){
  return `<form onsubmit="event.preventDefault();submitOperation(this,'${action}')"><div class="fields">${inputs}</div><button class="primary">${title}</button></form>`;
}
function submitOperation(form,action){
  const p=Object.fromEntries(new FormData(form));
  for(const key of ['guests','table','minutes','qty','yieldQty','rate']) if(key in p) p[key]=Number(p[key]);
  if(action==='formula'){
    p.ingredients=Object.fromEntries([...form.querySelectorAll('[data-ingredient]')].filter(el=>+el.value).map(el=>[el.dataset.ingredient,+el.value]));
  }
  act({...p,action});
}
function discountForm(num){
  if(!state.me.actions.includes('discount'))return '';
  return '<details><summary>Έκπτωση ή κέρασμα</summary><small>Επίλεξε πεδίο εφαρμογής. 100% για κέρασμα, 0% για αναίρεση.</small>'+
    opForm('discount',field('','table',num,'hidden')+choice('Ισχύς','scope',[['current','Τρέχοντα δελτία'],['visit','Όλη η επίσκεψη']])+amountField('Ποσοστό %','rate',10,'min="0" max="100"')+requiredText('Αιτία','reason'),'Εφαρμογή')+'</details>';
}
function documentView(d){
  const vendor=state.suppliers[d.supplier-1];
  return `<h2>${docTitles[d.kind]} · ${esc(d.ref)}</h2>`+row(esc(vendor.name),d.date)+
    (d.source?row('Σχετικό',esc(state.documents[d.source-1].ref)):'')+
    join(d.lines,l=>row(esc(l.name)+' · '+l.qty+' '+unit(l.name)+
      (l.lot?'<br><small>'+esc(l.lot)+' · '+(l.expiry||'χωρίς λήξη')+'</small>':'')+
      (d.kind==='PO'?'<br>Υπόλοιπο '+(l.qty-(l.applied||0))+' '+unit(l.name):''),money(l.net)+' + '+l.rate+'%'))+
    (d.reason?esc(d.reason):row('Καθαρή αξία / ΦΠΑ',money(d.net)+' / '+money(d.vat)))+
    row('Σύνολο',money(d.total))+(d.kind==='RETURN'?row('Αξία εξαγωγής / διαφορά τιμής',money(d.net-d.variance)+' / '+money(d.variance)):'')+(d.credited?row('Πιστώθηκε',money(d.credited)):'');
}
function printDocument(id){
  document.querySelector('#paper').innerHTML='<h2>ΜΗ ΦΟΡΟΛΟΓΙΚΟ · '+esc(state.shop.title)+'</h2>'+documentView(state.documents[id-1]);
  window.print();
}
function purchaseLine(kind){
  return '<fieldset><div class="fields">'+material('Υλικό','item')+amountField('Ποσότητα σε g, ml ή τεμ.','qty')+
    (kind==='RETURN'?'':euros('Καθαρή αξία γραμμής €','net')+amountField('ΦΠΑ %','rate',13,'min="0" max="100"'))+
    (kind==='INV'?field('Παρτίδα','lot','')+field('Λήξη','expiry','','date'):'')+
    '</div><button type="button" onclick="this.closest(\'fieldset\').remove()">Αφαίρεση</button></fieldset>';
}
function purchaseFields(f){
  const kind=f.elements.kind.value;
  const sourceKind={INV:'PO',RETURN:'INV',CREDIT:'INV'}[kind];
  const options=state.documents.filter(d=>d.supplier===+f.elements.supplier.value && d.kind===sourceKind)
    .map(d=>[d.id,d.ref+' · '+money(d.total)]);
  f.querySelector('.entries').innerHTML=(sourceKind?choice('Σχετικό παραστατικό','source',[['',kind==='INV'?'Χωρίς παραγγελία':'Επίλεξε'],...options],kind==='INV'?'':'required'):'')+
    (['CREDIT','PAY'].includes(kind)?euros('Ποσό €','amount')+requiredText('Αιτιολογία','reason'):
      purchaseLine(kind)+`<button type="button" onclick="this.insertAdjacentHTML('beforebegin',purchaseLine(this.form.elements.kind.value))">+ Γραμμή</button>`);
}
function submitPurchase(f){
  const data=new FormData(f);
  const p={action:'purchase',supplier:+data.get('supplier'),kind:data.get('kind'),ref:data.get('ref'),date:data.get('date'),source:+data.get('source')};
  if(data.has('amount')) Object.assign(p,{amount:cents(data.get('amount')),reason:data.get('reason')});
  else p.lines=[...f.querySelectorAll('fieldset')].map(line=>{
    const e=line.elements;
    return {name:e.namedItem("item").value,qty:+e.qty.value,rate:+e.rate?.value,net:cents(e.net?.value),lot:e.lot?.value,expiry:e.expiry?.value};
  });
  act(p);
}
function purchases(){
  const vendors=state.suppliers;
  return '<h1>Αγορές</h1><div class="ops">'+purchaseComparison()+'<article><h2>Προμηθευτές</h2>'+
    join(vendors,v=>row(esc(v.name)+'<br><small>'+esc(v.code)+'</small>',money(v.balance)))+
    row('Συνολικό υπόλοιπο',money(vendors.reduce((n,v)=>n+v.balance,0)))+
    '<details><summary>Νέος προμηθευτής</summary>'+opForm('vendor',requiredText('Επωνυμία','name')+requiredText('Κωδικός','code'),'Προσθήκη')+'</details></article>'+
    '<article><h2>Νέο παραστατικό</h2><small>Μη φορολογικό · Το τιμολόγιο αυξάνει το απόθεμα. Η επιστροφή μειώνει ποσότητα και οφειλή. Η πίστωση αφορά μόνο αξία.</small>'+
    (vendors.length?`<details ontoggle="if(this.open && !this.querySelector('.entries').children.length)purchaseFields(this.querySelector('form'))"><summary>Καταχώριση</summary>
      <form onsubmit="event.preventDefault();submitPurchase(this)">
      ${choice('Τύπος','kind',Object.entries(docTitles),'onchange="purchaseFields(this.form)"')}
      ${choice('Προμηθευτής','supplier',vendors.map(v=>[v.id,v.name]),'onchange="purchaseFields(this.form)"')}
      ${requiredText('Αριθμός','ref')}${field('Ημερομηνία','date',localDay(),'date','required')}
      <div class="entries"></div><button class="primary">Καταχώριση παραστατικού</button></form></details>`:'<p>Πρόσθεσε πρώτα προμηθευτή.</p>')+
    '</article><article class="wide"><h2>Ιστορικό παραστατικών</h2>'+
    join([...state.documents].reverse(),d=>`<details><summary>${esc(d.ref)} · ${docTitles[d.kind]} · ${money(d.total)}<br><small>${esc(vendors[d.supplier-1].name)} · ${d.date}</small></summary>${documentView(d)}${button('Εκτύπωση','printDocument('+d.id+')')}</details>`)+'</article></div>';
}
function reservations(){
  const titles={booked:'Αναμένεται',seated:'Στο τραπέζι',absent:'Δεν ήρθε',completed:'Ολοκληρώθηκε',cancelled:'Ακυρώθηκε'};
  const list=[...state.bookings].sort((a,b)=>a.start.localeCompare(b.start));
  const pending=list.filter(b=>['booked','seated'].includes(b.status));
  function card(b){
    const change=(title,status)=>button(title,`act({action:'booking',id:${b.id},status:'${status}'})`);
    return '<section>'+row('<b>'+esc(b.name)+' · Τ'+b.table+'</b><br><small>'+b.guests+' άτομα · '+titles[b.status]+'</small>',b.start.replace('T',' ')+' – '+b.end.slice(11))+
      '<div class="batch">'+(b.status==='booked'?change('Άφιξη','seated')+change('Δεν ήρθε','absent')+change('Ακύρωση','cancelled'):
       b.status==='seated'?((state.me.pages.includes(0)?button('Τραπέζι '+b.table,'go(0,'+b.table+')'):'')+(!state.bills[b.table]?change('Αποδέσμευση','cancelled'):'')):'')+'</div></section>';
  }
  return '<h1>Κρατήσεις</h1><div class="ops"><article><h2>Πρόγραμμα · '+pending.length+'</h2>'+
    join(pending,card)+'<details><summary>Ιστορικό</summary>'+join(list.filter(b=>!pending.includes(b)),card)+'</details></article>'+reception()+
    '<article><h2>Νέα κράτηση</h2><details><summary>Στοιχεία παρέας</summary>'+
    opForm('book',requiredText('Όνομα','name')+field('Άφιξη','start',localDay()+'T20:00','datetime-local','required')+
      choice('Τραπέζι','table',Object.entries(state.floor).map(([n,t])=>[n,n+' · '+t.area+' · '+t.seats+' θέσεις']))+
      amountField('Άτομα','guests',2)+amountField('Διάρκεια σε λεπτά','minutes',90,'min="15" max="720"'),'Κράτηση τραπεζιού')+
    '</details><small>Ώρες καταστήματος. Δήλωσε άφιξη πριν ανοίξεις παραγγελία. Η εξόφληση ολοκληρώνει την κράτηση.</small></article></div>';
}
function production(){
  const stores={'Κουζίνα':state.stock,...state.stores};
  const locations=Object.keys(stores).map(n=>[n,n]);
  const formulas=Object.keys(state.formulas);
  const lots=[...state.lots].sort((a,b)=>(a.expiry||'9999').localeCompare(b.expiry||'9999'));
  const soon=lots.filter(x=>x.expiry && x.expiry<=localDay(3));
  const lotRow=x=>row(esc(x.name)+' · '+esc(x.lot||'Χωρίς κωδικό')+'<br><small>'+x.location+'</small>',
    x.qty+' '+unit(x.name)+'<br>'+(x.expiry && x.expiry<=localDay(3)?'<mark>'+(x.expiry<localDay()?'Έληξε ':'')+x.expiry+'</mark>':x.expiry));
  return '<h1>Παραγωγή και διακίνηση</h1><div class="ops"><article><h2>Αποθήκες</h2>'+
    join(Object.entries(stores),([name,items])=>'<details><summary>'+name+' · '+money(Object.values(items).reduce((n,x)=>n+x[1],0))+'</summary>'+
      join(Object.entries(items),([k,v])=>row(esc(k),v[0]+' '+unit(k)+' · '+money(v[1])))+'</details>')+
    '<details><summary>Μεταφορά υλικών</summary>'+opForm('transfer',choice('Από','from',locations)+choice('Προς','to',[...locations.slice(1),locations[0]])+
      material('Υλικό','name')+amountField('Ποσότητα','qty'),'Μετακίνηση')+'</details></article>'+
    '<article><h2>Λήξεις εντός 3 ημερών · '+soon.length+'</h2>'+join(soon,lotRow)+
    '<details><summary>Όλες οι παρτίδες</summary>'+join(lots,lotRow)+'</details></article>'+
    '<article><h2>Συνταγές παραγωγής</h2><small>Μία εκτέλεση αναλώνει τις ποσότητες της συνταγής. Η πραγματική απόδοση καθορίζει το κόστος ανά μονάδα.</small>'+
    join(formulas,k=>row(esc(k)+'<br><small>'+join(Object.entries(state.formulas[k].ingredients),([i,q])=>esc(i)+' '+q+' '+unit(i)+' · ')+'</small>',state.formulas[k].yieldQty+' '+unit(k)))+
    '<details><summary>Ορισμός ή αντικατάσταση συνταγής</summary>'+opForm('formula',material('Προϊόν','name')+amountField('Αναμενόμενη απόδοση','yieldQty')+
     join(Object.keys(state.stock),k=>field(k+' · '+unit(k),'ingredient','','number',`min="0" data-ingredient="${esc(k)}"`)),'Αποθήκευση συνταγής')+'</details></article>'+
    traceView()+'<article><h2>Παρτίδες παραγωγής</h2>'+(formulas.length?'<details><summary>Νέα παραγωγή</summary>'+
      opForm('produce',material('Προϊόν','name',formulas)+requiredText('Παρτίδα','lot')+amountField('Πραγματική απόδοση','qty')+field('Λήξη','expiry','','date','required'),'Παραγωγή παρτίδας')+'</details>':'')+
    join([...state.production].reverse(),x=>row(esc(x.name)+' · '+esc(x.lot)+'<br><small>'+x.qty+' / '+x.formula.yieldQty+' '+unit(x.name)+' · Δ '+(x.qty-x.formula.yieldQty)+'</small>',money(x.value)))+'</article></div>';
}
function warehousePicker(){
  return choice('Αποθηκευτικός χώρος','warehouse',['Κουζίνα',...Object.keys(state.stores)].map(x=>[x,x]));
}
