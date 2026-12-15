function esc(value) {
  const node=document.createElement('span');
  node.textContent=String(value);
  return node.innerHTML.replaceAll('"','&quot;').replaceAll("'",'&#39;');
}
const uuid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)), n=>n.toString(16).padStart(2,'0')).join('');
let lastMinute;
let zone='', covers=1, hold=false;
let category='', station=localStorage.station || '', editor='shop', selected='';
const main = document.querySelector('main');
const alertBox = document.querySelector('[role=alert]');
const pages = ['Σάλα','Κουζίνα','Ταμείο','Αποθήκη','Food cost','Ρυθμίσεις','Βάρδια','Ομάδα','Αγορές','Κρατήσεις','Παραγωγή','Διανομή','Τιμολόγηση','Αναφορές','Δίκτυο'];
let state, page = 0, table = 0, draft = Object.create(null), note = '', busy = false;
const money = x => x == null ? '—' : (x/100).toLocaleString('el-GR',{style:'currency',currency:'EUR'});
const unit = name => state.units[name];
const join = (list, fn) => list.map(fn).join('');
const row = (a,b) => `<div class="row"><div>${a}</div><b>${b}</b></div>`;
const button = (text,code,css='') => `<button class="${css}" onclick="${code}">${text}</button>`;
function go(index, number=0) {
  if (Object.keys(draft).length && !confirm('Να απορριφθούν οι μη απεσταλμένες επιλογές;')) return;
  if(index===0 && number && !state.bills[number]) zone='';
  docKind=clientName=commonDue='';lineNotes={};covers=1; hold=false; category=''; page=index; table=number; draft=Object.create(null); note=''; alertBox.textContent='';
  render(); window.scrollTo(0,0);
  document.querySelector('nav [aria-current]')?.scrollIntoView({block:'nearest',inline:'nearest'});
}
function bill(o, area) {
  const lines=join(o.lines,([name,n,total],index)=>{
    if (area && o.stations[index]!==area) return '';
    const detail=area?(o.prep?.[index]||state.shop.minutes)+'′':money(total);
    const info=o.meta?.[index];
    return row(n+(info?.weight?' g · ':' × ')+esc(name)+(info?'<br><small>'+esc((info.seat?'Θέση '+info.seat+' ':'')+info.instruction)+'</small>':''),detail);
  });
  return `<h2>${labelOrder(o)}</h2>`+lines+
    (o.note ? '<p>'+esc(o.note)+'</p>' : '') + (area?'':(o.discount?row('Έκπτωση · '+esc(o.discountReason),'−'+money(o.discount)):'')+row('Σύνολο', money(o.total)));
}
function printBill(id) {
  const order=state.orders.find(o=>o.id===id);
  document.querySelector('#paper').innerHTML='<h2>'+esc(state.shop.title)+' • ΜΗ ΦΟΡΟΛΟΓΙΚΟ</h2>'+
    (order.group ? join(state.orders.filter(o=>o.group===order.group),o=>bill(o))+row('Τελικό σύνολο',money(order.bill_total)) : bill(order))+
    (order.payments?join(order.payments,([amount,method],i)=>row('Άτομο '+(i+1)+' · '+(method==='cash'?'Μετρητά':'Κάρτα'),money(amount))):'')+
    taxReceipt(order)+'Δοκιμαστικός λογαριασμός';
  window.print();
}
function edit(index, delta) {
  const name=Object.keys(state.menu)[index];
  draft[name]=(draft[name]||0)+delta;
  if (!draft[name]) delete draft[name];
  render();
}
function hall() {
  const open=state.orders.filter(o=>['queue','ready'].includes(o.status));
  if (!table) return floorView(open);
  const items=Object.entries(state.menu);
  if(!items.some(([,dish])=>dish.active && dish.category===category)) category='';
  return row('<h1>Τραπέζι '+table+'</h1>',button('Πίσω','go(0)'))+
    (!state.bills[table] && state.seated[table]?row('Κράτηση',state.seated[table]+' άτομα'):!state.bills[table]?`<label>Άτομα<select onchange="covers=+this.value">${join(Array.from({length:state.floor[table].seats},(_,i)=>i+1),n=>'<option '+(covers===n?'selected':'')+'>'+n+'</option>')}</select></label>`:'')+
    (state.bills[table] && !Object.keys(draft).length ? transfer(table) : '')+
    '<form onsubmit="event.preventDefault();codeOrder(this)"><details><summary>Κωδικός ή βάρος</summary>'+requiredText('Κωδικός','sku')+amountField('Τεμάχια ή g','units',1)+'<button>Προσθήκη με κωδικό</button></details></form>'+
    '<div class="ordering"><div>'+filters(['Όλα',...new Set(items.filter(([,m])=>m.active).map(([,m])=>m.category))],category,'category')+
    '<div class="grid">'+join(items,([name,m],i)=>{
      if (!m.active || (category && category!==m.category)) return '';
      const picture=Object.hasOwn(illustrations,name)?illustrations[name]:'plate';
      const info=`<div class="dish-art ${picture}" aria-hidden="true"><i></i></div><b>${esc(name)}</b><div class="price">${money(m.price)}${m.weight?' / kg':''}${icon('plus')}</div>`;
      if (!m.available&&!m.hasVariants) return '<button class="tile" disabled>'+info+'<small>Εξαντλήθηκε</small></button>';
      return button(info+'<small>'+m.available+(m.weight?' g':'')+' διαθέσιμα</small>','edit('+i+',1)','tile');
    })+'</div>'+
    '</div><div class="basket">'+
    (Object.keys(draft).length ? '<article><h2>Νέα παραγγελία</h2><b id="basketTotal"></b>'+
      join(Object.entries(draft),([name,n])=>row(n+' × '+esc(name),button('−','edit('+Object.keys(state.menu).indexOf(name)+',-1)')+button('+','edit('+Object.keys(state.menu).indexOf(name)+',1)'))+notes(name))+
      fold('Πελάτης και συγχρονισμός',(state.bills[table]?'':choice('Τύπος λογαριασμού','document',opts(['Λιανική','Τιμολόγιο'].sort((a,b)=>Number(b===docKind)-Number(a===docKind))),`onchange="docKind=this.value;previewTotal()"`))+field('Κωδικός πελάτη','customer',clientName,'text','oninput="clientName=this.value;previewTotal()"')+field('Κοινή παράδοση','due',commonDue,'datetime-local','onchange="commonDue=this.value"'))+
      `<label>Σχόλιο κουζίνας<input maxlength="150" value="${esc(note)}" oninput="note=this.value"></label>`+
      `<label><input type="checkbox" onchange="hold=this.checked;render()" ${hold?'checked':''}> Αναμονή για επόμενο πιάτο</label>`+
      (state.shiftOpen?button(hold?'Καταχώριση σε αναμονή':'Αποστολή στην κουζίνα','sendOrder()','primary'):'Αναμονή ανοίγματος βάρδιας')+'</article>':state.bills[table]?'':'<article class="empty">'+icon('cash')+'<h2>Νέα παραγγελία</h2>Επίλεξε είδη από το μενού.</article>')+
    join(open.filter(o=>o.table===table),o=>'<article>'+bill(o)+(o.held?button('Ξεκίνα τώρα',`act({action:'fire',id:${o.id}})`,'primary'):o.status==='queue'?'Στην κουζίνα' :'Έτοιμο')+'</article>')+'</div></div>'+
    (Object.keys(draft).length?button('Παραγγελία · '+Object.values(draft).reduce((sum,n)=>sum+n,0),'showBasket()','jump'):'');
}
function showBasket() {
  document.querySelector('.basket').scrollIntoView({block:'start'});
  document.querySelector('.jump').hidden=true;
}
function filters(options, current, key) {
  return '<div class="filters">'+join(options,(v,i)=>button(esc(v),
    key+'=this.dataset.choice;render()', (i===0?!current:v===current)?'active':'')
    .replace('<button ', '<button data-choice="'+esc(i?v:'')+'" '))+'</div>';
}
function tickets() {
  if (page===1) {
    const queue=state.orders.filter(o=>o.status==='queue');
    const areas=[...new Set([...Object.values(state.menu).map(m=>m.station),...queue.flatMap(o=>o.pending)])];
    if (!areas.includes(station)) { station=''; localStorage.station=''; }
    const jobs=queue.flatMap(o=>o.pending.map((area,i)=>{
      const times=o.stations.map((name,j)=>name===area?(o.prep?.[j]||state.shop.minutes):0);
      const start=Date.parse(o.fired||o.created)||Date.now();
      const minutes=Math.max(...times);
      return {o,area,i,start,minutes,due:start+minutes*60000};
    })).filter(job=>!station || station===job.area);
    jobs.sort((a,b)=>(b.o.priority||0)-(a.o.priority||0)||Number(a.o.held||false)-Number(b.o.held||false)||a.due-b.due);
    const totals=new Map();
    for(const {o,area} of jobs) {
      if(o.held) continue;
      o.lines.forEach(([dish,quantity],index)=>{
        if(o.stations[index]===area) totals.set(dish,(totals.get(dish)||0)+quantity);
      });
    }
    const summary=totals.size?'<div class="batch">'+join([...totals],([name,n])=>'<b>'+n+' × '+esc(name)+'</b>')+'</div>':'';
    const cards=join(jobs,({o,area,i,start,minutes,due})=>{
      const age=Math.max(0,Math.floor((Date.now()-start)/60000));
      const started=Object.hasOwn(o.started||{},area);
      const status=o.held?'Αναμονή σέρβις':started?'Σε παρασκευή':'Νέο';
      return '<article class="'+(o.held?'held':Date.now()>=due?'late':'')+'">'+
        row(esc(area),status)+(!o.held?'<small>'+age+' λεπτά · στόχος '+minutes+'′</small>':'')+
        kds(o,area)+bill(o,area)+(o.held?'':(started?'':button('Έναρξη','complete('+o.id+','+i+',true)'))+
        button('Έτοιμο','complete('+o.id+','+i+')','primary'))+'</article>';
    });
    return '<h1>Παρασκευή</h1>'+filters(['Όλοι',...areas],station,'station')+summary+
      '<div class="grid">'+(cards||'<p>Δεν υπάρχουν εκκρεμή δελτία.</p>')+'</div>';
  }
  const bills=join(Object.entries(state.bills),([num,b])=>{
    const orders=state.orders.filter(o=>o.table===Number(num) && ['queue','ready'].includes(o.status));
    return '<article>'+join(orders,o=>bill(o)+cancelForm(o)+itemActions(o))+(+num<100000?transfer(+num):'')+row('Σύνολο τραπεζιού',money(b.total))+
      (b.ready?payment(+num,b.total):'Αναμονή παρασκευής')+'</article>';
  });
  const history=state.orders.filter(o=>o.status==='closed' && (!o.group||o.group===o.id)).reverse();
  return '<h1>Ταμείο</h1>'+(bills||'Δεν υπάρχουν ανοικτοί λογαριασμοί.')+
    '<h2>Κλειστοί λογαριασμοί</h2>'+join(history,o=>row(labelOrder(o)+' · '+money(o.bill_total??o.total),
      button('Εκτύπωση • Μη φορολογικό','printBill('+o.id+')'))+refunds(o));
}
function complete(id,i,start=false) {
  const order=state.orders.find(o=>o.id===id);
  act({action:start?'start':'ready',id,station:order.pending[i]});
}
function inventory() {
  return '<h1>Αποθήκη</h1>'+row('Συνολικό κόστος φύρας',money(state.waste))+
    '<article><form onsubmit="record(event)"><label>Κίνηση<select name="kind" onchange="toggleFields(this.form)"><option value="waste">Φύρα</option><option value="receive">Παραλαβή</option></select></label>'+
    warehousePicker()+field('Παρτίδα παραλαβής','lot','')+field('Λήξη','expiry','','date')+field('ID παρτίδας φύρας','uid','')+'<label>Υλικό<select name="ingredient">'+join(Object.keys(state.stock),n=>`<option value="${esc(n)}">${esc(n)} (${unit(n)})</option>`)+'</select></label>'+
    '<label>Ποσότητα στη μονάδα του υλικού<input required type="number" min="1" name="qty"></label><label>Αιτία φύρας<input name="reason" required maxlength="120"></label><label hidden>Συνολική καθαρή αξία (€)<input disabled type="number" min="0.01" step="0.01" name="amount" required></label><button class="primary">Καταχώριση</button></form></article>'+
    countForm()+'<h2>Υπόλοιπα κουζίνας</h2>'+join(Object.entries(state.stock),([name,[q,v]])=>row(esc(name)+' · '+q+' '+unit(name)+(q<=state.minimum[name]?' <span>Χαμηλό</span>':''),money(v)))+
    '<h2>Τελευταίες κινήσεις</h2>'+join(state.moves.slice(-20).reverse(),m=>row(esc(m.location||'Κουζίνα')+' · '+esc(m.reason)+' · '+esc(m.name)+' '+m.qty+' '+unit(m.name),money(m.value)));
}
function toggleFields(form) {
  for (const field of [form.reason,form.amount]) {
    field.disabled=(field===form.reason)!==(form.kind.value==='waste');
    field.parentElement.hidden=field.disabled;
  }
}
function record(e) {
  e.preventDefault();
  const f=e.target;
  act({action:f.kind.value,warehouse:f.warehouse.value,lot:f.lot.value,expiry:f.expiry.value,uid:f.uid.value,name:f.ingredient.value,qty:Number(f.qty.value),reason:f.reason.value,value:Math.round(Number(f.amount.value)*100)});
}
function costs() {
  return '<h1>Food cost</h1><article><h2>Όλοι οι κλειστοί λογαριασμοί</h2>'+
    row('Πωλήσεις με ΦΠΑ',money(state.sales))+row('Καθαρές πωλήσεις',money(state.netSales))+row('Αναλώσεις',money(state.used))+row('Φύρα',money(state.waste))+
    row('Πωλήσεις μείον αναλώσεις και φύρα',money(state.netSales-state.used-state.waste))+
    row('Κόστος υλικών / πωλήσεις',state.netSales?(100*state.used/state.netSales).toFixed(1)+'%':'—')+
    '</article><h1>Κόστος ανά μερίδα</h1><p>Υλικά ως ποσοστό της ενδεικτικής καθαρής τιμής πώλησης</p>'+
    join(Object.entries(state.menu),([name,m])=>'<article>'+row('<h2>'+esc(name)+'</h2>',m.percent==null?'Χωρίς απόθεμα':m.percent+'%')+
      join(Object.entries(m.recipe),([k,q])=>esc(k)+' '+q+' '+unit(k)+' · ')+row('Κόστος / Τιμή',money(m.cost)+' / '+money(m.price))+row('Τιμή για στόχο '+state.shop.target+'%',money(m.suggested))+'</article>');
}
function render() {
  if (!state.me.pages.includes(page)) page=state.me.pages[0];
  navigation();
  lastMinute=Math.floor(Date.now()/60000);
  document.querySelector('strong').textContent=state.shop.title;
  document.title=state.shop.title+' · '+pages[page];
  document.documentElement.style.setProperty('--brand',state.shop.color);
  const rgb=state.shop.color.slice(1).match(/../g).map(hex=>parseInt(hex,16)/255);
  const [r,g,b]=rgb.map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4);
  const light=0.2126*r+0.7152*g+0.0722*b>0.179;
  document.documentElement.style.setProperty('--ink',light?'#101010':'white');
  localStorage.station=station;
  const focusSearch=document.activeElement.matches('.search input');
  main.innerHTML=[hall,tickets,tickets,inventory,costs,settings,shiftView,team,purchases,reservations,production,takeaway,pricing,reports,network][page]();
  if(page===13)for(const el of main.querySelectorAll('select'))if(filtersReport[el.name])el.value=filtersReport[el.name];
  const currentFilter=main.querySelector('.filters .active');
  if (currentFilter) {
    const strip=currentFilter.parentElement;
    strip.scrollLeft=currentFilter.offsetLeft-strip.offsetLeft-(strip.clientWidth-currentFilter.offsetWidth)/2;
  }
  if(!page && !table) {
    filterTables();
    if(focusSearch) main.querySelector('.search input').focus({preventScroll:true});
  }
  if(page===0&&table&&Object.keys(draft).length)previewTotal();
  if(page===3) toggleFields(main.querySelector('form'));
}
function sendOrder() { confirmPrice({action:'send',table,items:draft,note,guests:covers,hold,meta:lineNotes,document:docKind,customer:clientName,due:commonDue}); }
async function act(payload) {
  if (busy) return;
  busy=true; main.inert=true; document.querySelector('nav').inert=true;
  localStorage.device??=uuid();
  const body=sessionStorage.pending || JSON.stringify({...payload,site:state.site,device:localStorage.device,operator:state.me.login,key:uuid(),revision:state.revision});
  if (payload.action!=='staff') {
    sessionStorage.pending=body;
    sessionStorage.pendingActor=state.me.login;
  }
  try {
    const res=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if (res.status===401) return loginView();
    const result=await res.json();
    if (!res.ok && res.status!==409) throw Error();
    delete sessionStorage.pending;
    if (result.error) {
      alertBox.textContent=result.error;
      const response=await fetch('/state');
      if(response.status===401) return loginView();
      const latest=await response.json();
      if (latest.revision===state.revision) {
        window.scrollTo(0,0);
        return;
      }
      if(page>=8 && latest.me.login===state.me.login){
        state=latest;
        alertBox.textContent+=' Έλεγξε τα στοιχεία πριν επαναλάβεις.';
        window.scrollTo(0,0);
        return;
      }
      state=latest;
    } else {
      state=result;
      if(payload.action==='switch'){filtersReport={};docKind=clientName=commonDue='';lineNotes={};zone='';station='';selected='';category=''}
      if (page===5) selected=payload.name?.trim()||'';
      docKind=commonDue=clientName='';lineNotes={};draft=Object.create(null); note=''; table=0; alertBox.textContent=page===5?'Αποθηκεύτηκε.':'';
    }
    render(); window.scrollTo(0,0);
  } catch {
    alertBox.innerHTML='Η σύνδεση διακόπηκε. '+button('Επανάληψη','location.reload()');
  } finally {
    busy=false;
    main.inert=document.querySelector('nav').inert=!!sessionStorage.pending;
  }
}
async function refresh() {
  if (busy || !state) return;
  try {
    const response=await fetch('/state');
    if (response.status===401) return loginView();
    const latest=await response.json();
    if (!state || busy || sessionStorage.pending) return;
    if (latest.me.login!==state.me.login) return location.reload();
    if(latest.site!==state.site){location.reload();return}
    if(page===11&&main.querySelector('form[data-edited]'))return;
    if (table && latest.shiftOpen!==state.shiftOpen) {
      state=latest;
      if (table>state.shop.tables) table=0;
      render();
      return;
    }
    if (table && !Object.keys(draft).length && table>latest.shop.tables) table=0;
    if ([3,5,7].includes(page) || (table && Object.keys(draft).length) || main.querySelector('details[open]') ||
        (page===6 && main.querySelector('form[data-edited]'))) return;
    if (!state || latest.revision>state.revision || (page===0&&!table&&JSON.stringify(state.reserved)!==JSON.stringify(latest.reserved)) || (page===1 && latest.revision===state.revision && Math.floor(Date.now()/60000)!==lastMinute)) {state=latest; render();}
  } catch {alertBox.textContent='Αδυναμία σύνδεσης στον διακομιστή.';}
}
const illustrations={
  'Ντάκος':'dakos', 'Χωριάτικη':'salad', 'Φέτα λαδορίγανη':'feta',
  'Πατάτες φούρνου':'potatoes', 'Λεμονάδα':'juice', 'Κοτόπουλο σχάρας':'grill'
};
const paths = {
  calendar:'M3 5h18v16H3z M7 3v4 M17 3v4 M3 10h18 M7 14h2 M12 14h2 M7 17h2',
  floor:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  chef:'M6 17v-6a4 4 0 1 1 2-7 5 5 0 0 1 8 0 4 4 0 1 1 2 7v6z M6 20h12 M10 13v-2 M14 13v-2',
  cash:'M5 3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2-3 2z M9 9h6 M9 13h4',
  box:'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5',
  chart:'M4 20v-7h3v7z M11 20V4h3v16z M18 20V9h3v11z',
  settings:'M3 6h4m4 0h10 M3 12h10m4 0h4 M3 18h4m4 0h10 M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M17 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M11 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2',
  people:'M13 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M2 20v-1a7 5 0 0 1 14 0v1 M17 5a3 3 0 0 1 0 6 M18 15q4 1 4 5',
  exit:'M10 3H4v18h6 M10 12h11m-5-5 5 5-5 5',
  moon:'M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  list:'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6',
  plus:'M5 12h14M12 5v14'
};
function icon(key) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`;
}
const darkPreference=matchMedia('(prefers-color-scheme: dark)');
function applyTheme() {
  const dark=localStorage.theme?localStorage.theme==='dark':darkPreference.matches;
  document.documentElement.dataset.theme=dark?'dark':'light';
  const control=document.querySelector('#theme');
  control.innerHTML=icon(dark?'sun':'moon');
  control.title=dark?'Φωτεινή εμφάνιση':'Σκούρα εμφάνιση';
  control.setAttribute('aria-label',control.title);
}
function toggleTheme() {
  localStorage.theme=document.documentElement.dataset.theme==='dark'?'light':'dark';
  applyTheme();
}
applyTheme();
darkPreference.addEventListener('change',applyTheme);
function updateTime() {
  document.querySelector('time').textContent=new Date().toLocaleString('el-GR',{
    weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'
  });
}
updateTime();
setInterval(updateTime,15000);

const navIcons=['floor','chef','cash','box','chart','settings','clock','people','cash','calendar','chef','box','cash','chart','floor'];
function navigation() {
  const me=state.me;
  const groups=[['Λειτουργία',[0,9,1,11,2,6]],['Διαχείριση',[8,3,10,4,12,13,14,7,5]]];
  document.body.classList.remove('signed-out');
  document.querySelector('#account').innerHTML=`<div class="avatar">${esc(me.login[0].toUpperCase())}</div>
    <div><b>${esc(me.login)}</b><small>${esc(me.title)}</small></div>
    <button aria-label="Έξοδος" title="Έξοδος" onclick="logout()">${icon('exit')}</button>`;
  document.querySelector('#shift').innerHTML=`<i class="${state.shiftOpen?'live':''}"></i>${state.shiftOpen?'Ανοιχτή βάρδια':'Κλειστή βάρδια'}<small>Δοκιμαστική λειτουργία</small>`;
  const nav=document.querySelector('nav');
  const previous=nav.scrollLeft;
  nav.innerHTML=join(groups,([title,items])=>{
    const visible=items.filter(i=>me.pages.includes(i));
    if(!visible.length) return '';
    return '<small>'+title+'</small>'+join(visible,i=>
      `<button onclick="go(${i})" ${page===i?'aria-current="page"':''}><i class="nav${i}">${icon(navIcons[i])}</i>${pages[i]}</button>`);
  });
  if(Object.keys(state.locations).length>1)nav.innerHTML+=choice('Σημείο','site',Object.entries(state.locations).sort(([a],[b])=>Number(b===state.site)-Number(a===state.site)),`onchange="act({action:'switch',dest:this.value})"`);
  nav.scrollLeft=previous;
  main.dataset.page=page;
}
let layout=localStorage.floorLayout==='list'?'list':'grid';
let floorFilter='', query='';
function tableGraphic(seats) {
  const count=Math.min(seats,8);
  const chairs=Array.from({length:count},(_,i)=>
    `<i style="transform:rotate(${i*360/count}deg) translateY(-30px)"></i>`).join('');
  return `<div class="plan" aria-hidden="true">${chairs}<div class="surface"><i></i><i></i></div></div>`;
}
function filterTables() {
  let matches=0;
  for(const item of main.querySelectorAll('.floor .tile')) {
    item.hidden=!!((query && !item.dataset.number.startsWith(query)) ||
      (floorFilter && !item.classList.contains(floorFilter)));
    if(!item.hidden) matches++;
  }
  main.querySelector('.no-results').hidden=matches>0;
}
function floorView(open) {
  const zones=[...new Set(Object.values(state.floor).map(t=>t.area))];
  if(!zones.includes(zone)) zone='';
  const tables=Object.keys(state.floor).map(Number).filter(n=>(!ownTables||state.assignments[n]===state.me.login)&&(!zone || state.floor[n].area===zone));
  const occupied=tables.filter(n=>state.bills[n] || state.seated[n]);
  const guests=occupied.reduce((sum,n)=>sum+(state.splits[n]?.length||state.seated[n]),0);
  tables.sort((a,b)=>Number(!!state.bills[b])-Number(!!state.bills[a]));
  const tiles=join(tables,n=>{
    const orders=open.filter(o=>o.table===n);
    const waiting=orders.some(o=>o.held);
    const queued=orders.some(o=>o.status==='queue' && !o.held);
    const kind=queued?'busy':waiting?'held':orders.length?'ready':state.seated[n]?'held':'free';
    const status={free:state.reserved[n]?'Κράτηση · '+state.reserved[n][0].slice(11)+' · '+state.reserved[n][1]+' άτομα':'Ελεύθερο',busy:'Στην κουζίνα',held:orders.length?'Αναμονή εντολής':'Άφιξη · '+state.seated[n]+' άτομα',ready:'Έτοιμο'}[kind];
    const info=state.floor[n];
    const seats=(orders.length?state.splits[n].length+'/':'')+info.seats;
    return `<button data-number="${n}" onclick="go(0,${n})" class="tile ${kind} ${orders.length||state.seated[n]?'occupied':''} ${waiting?'waiting':''}">
      <b>Τραπέζι ${n}</b><small class="capacity">${icon('people')}${seats}</small>
      ${tableGraphic(info.seats)}<small class="area">${esc(info.area)}</small>
      <div class="status"><i></i>${status}${queued&&waiting?' + αναμονή':''}</div>
      ${orders.length?'<em>'+money(state.bills[n].total)+'</em>':''}</button>`;
  });
  return `<div class="row heading"><div><h1>Τραπέζια</h1>
      <small>${occupied.length} από ${tables.length} ανοιχτά · ${guests} άτομα</small></div>
      <div class="tools"><label class="search">${icon('search')}<input type="search" inputmode="numeric" aria-label="Αριθμός τραπεζιού" placeholder="Αρ. τραπεζιού" value="${esc(query)}" oninput="query=this.value.trim();filterTables()"></label>
      <div class="switch">${join(['grid','list'],v=>`<button aria-label="${v==='grid'?'Πλέγμα':'Λίστα'}" aria-pressed="${v===layout}" onclick="layout=localStorage.floorLayout='${v}';render()">${icon(v==='grid'?'floor':'list')}</button>`)}</div></div></div>
    ${button(ownTables?'Όλα τα τραπέζια':'Δικά μου','ownTables=!ownTables;render()')}
    <div class="toolbar">${filters(['Όλοι οι χώροι',...zones],zone,'zone')}
    <select aria-label="Κατάσταση" onchange="floorFilter=this.value;filterTables()">
      ${join(Object.entries({'':'Όλες οι καταστάσεις',occupied:'Ανοιχτά',free:'Ελεύθερα',busy:'Σε παρασκευή',waiting:'Σε αναμονή',ready:'Έτοιμα'}),([key,text])=>`<option value="${key}" ${key===floorFilter?'selected':''}>${text}</option>`)}</select></div>
    <div class="grid floor ${layout==='list'?'compact':''}">${tiles}</div>
    <p class="no-results" hidden>Δεν βρέθηκε τραπέζι. ${button('Καθαρισμός φίλτρων',"query=zone=floorFilter='';render()")}</p>`;
}

start();
setInterval(refresh,3500);
document.addEventListener('visibilitychange',()=>{
  if (!document.hidden) refresh();
});

function field(title,key,value,type='text',extra='') {
  return `<label>${esc(title)}<input name="${key}" type="${type}" value="${esc(value)}" ${extra}></label>`;
}
function settings() {
  const tabs={shop:'Κατάστημα',zone:'Ζώνες',dish:'Μενού',ingredient:'Υλικά'};
  let html='<h1>Ρυθμίσεις</h1><div class="filters">'+join(Object.entries(tabs),([k,v])=>
    button(v,`editor='${k}';selected='';render()`,editor===k?'active':''))+'</div>';
  const shop=state.shop;
  let fields='';
  if (editor==='zone') {
    fields=field('Χώρος','area','','text','required maxlength="60"')+
      field('Από τραπέζι','first',1,'number','min="1" required')+
      field('Έως τραπέζι','last',shop.tables,'number','min="1" required')+
      field('Θέσεις ανά τραπέζι','seats',4,'number','min="1" max="40" required');
    const groups=new Map();
    for(const [n,t] of Object.entries(state.floor)) {
      const key=t.area+' · '+t.seats+' θέσεις';
      if(!groups.has(key)) groups.set(key,[]);
      groups.get(key).push(n);
    }
    html+=join([...groups],([k,v])=>row(esc(k),v.join(', ')));
  } else if (editor==='shop') {
    fields=field('Επωνυμία','title',shop.title,'text','required maxlength="60"')+
      field('Αριθμός τραπεζιών','tables',shop.tables,'number','min="1" max="200" required')+
      field('Στόχος food cost (%)','target',shop.target,'number','min="1" max="100" required')+
      field('Επισήμανση καθυστέρησης (λεπτά)','minutes',shop.minutes,'number','min="1" max="240" required')+
      field('Χρώμα επιλογής','color',shop.color,'color');
  } else {
    const dish=editor==='dish';
    const names=Object.keys(dish?state.menu:state.stock);
    if (!names.includes(selected)) selected='';
    html+='<label>Επιλογή<select onchange="selected=this.value;render()"><option value="">Νέα καταχώριση</option>'+
      join(names,n=>`<option value="${esc(n)}" ${n===selected?'selected':''}>${esc(n)}</option>`)+'</select></label>';
    fields=field('Ονομασία','name',selected,'text',selected?'readonly':'required maxlength="60"');
    if (dish) {
      const m=state.menu[selected];
      fields+=field('Τελική τιμή με ΦΠΑ (€)','price',m?m.price/100:'','number','required min="0.01" step="0.01"')+
        field('Κατηγορία','category',m?.category||'Φαγητό','text','required')+
        field('Χρόνος παρασκευής (λεπτά)','prep',m?.prep||shop.minutes,'number','min="1" max="240" required')+
        field('Σταθμός παρασκευής','station',m?.station||'Κουζίνα','text','required')+
        `<label><input type="checkbox" name="active" ${m?.active===false?'':'checked'}> Διαθέσιμο στη σάλα</label>`+
        '<h2>Συνταγή ανά μερίδα</h2><div class="grid">'+join(Object.keys(state.stock),(n,i)=>
          field(n+' ('+unit(n)+')','qty'+i,m?.recipe[n]||'','number','min="0" placeholder="0"'))+'</div>';
    } else {
      fields+='<label>Μονάδα<select name="unit">'+join(selected?[unit(selected)]:['g','ml','τεμ.'],u=>'<option>'+u+'</option>')+
        '</select></label>'+'<label><input type="checkbox" name="perishable" '+(state.perishable.includes(selected)?'checked':'')+'> Ευπαθές · απαιτείται λήξη</label>'+field('Όριο χαμηλού αποθέματος','minimum',state.minimum[selected]||0,'number','min="0" required');
    }
  }
  return html+'<article><form onsubmit="saveSettings(event)">'+fields+'<button class="primary">Αποθήκευση</button></form></article>';
}
function saveSettings(event) {
  event.preventDefault();
  const data=Object.fromEntries(new FormData(event.target));
  if (editor==='zone') {
    act({action:'zone',area:data.area,first:+data.first,last:+data.last,seats:+data.seats});
    return;
  }
  if (editor==='shop') {
    act({...data,action:editor,tables:+data.tables,target:+data.target,minutes:+data.minutes});
    return;
  }
  const name=data.name.trim();
  if (!selected && Object.hasOwn(editor==='dish'?state.menu:state.stock,name)) {
    alertBox.textContent='Η ονομασία υπάρχει ήδη. Επίλεξε την καταχώριση για επεξεργασία.';
    window.scrollTo(0,0);
    return;
  }
  if (editor==='ingredient') {
    act({action:editor,name,unit:data.unit,minimum:+data.minimum,perishable:!!data.perishable});
    return;
  }
  const recipe=Object.fromEntries(Object.keys(state.stock).map((n,i)=>[n,+data['qty'+i]]).filter(([,q])=>q>0));
  act({action:editor,name,recipe,price:Math.round(+data.price*100),category:data.category,
    station:data.station,prep:+data.prep,active:!!data.active});
}

function loginView() {
  document.body.classList.add('signed-out');
  document.querySelector('#shift').textContent='Δοκιμαστική λειτουργία';
  state=null;
  page=0;
  draft=Object.create(null);
  table=0;
  note='';
  selected='';
  for (const selector of ['nav','#account','#paper']) document.querySelector(selector).replaceChildren();
  main.inert=false;
  main.innerHTML=`<article class="login"><div class="art"><div class="sun"></div><div class="sea"></div><div class="coast"></div><div class="shore"></div><div class="wordmark">Ντορέ.</div></div><form onsubmit="signIn(event)"><img src="/icon.svg" width="48" height="48" alt=""><h1>Σύνδεση</h1>
    <label>Χρήστης<input name="login" required autocomplete="username"></label>
    <label>Κωδικός<input name="password" type="password" required autocomplete="current-password"></label>
    <button class="primary">Είσοδος</button></form></article>`;
}
async function signIn(e) {
  e.preventDefault();
  const body=JSON.stringify(Object.fromEntries(new FormData(e.target)));
  try {
    const result=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if (!result.ok) {
      alertBox.textContent='Αποτυχία σύνδεσης. Έλεγξε τα στοιχεία ή δοκίμασε ξανά σε 5 λεπτά.';
      return;
    }
    location.reload();
  } catch {alertBox.textContent='Ο διακομιστής δεν απαντά.';}
}
async function logout() {
  if (busy) return;
  const response=await fetch('/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  if(response.ok) location.reload();
}
async function start() {
  try {
    const code=location.hash.match(/^#training=(\d{10})$/);
    if(document.body.dataset.training==='phone' && code) {
      history.replaceState(null,'','/');
      const login=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({login:'sala',password:code[1]})});
      if(!login.ok) {
        alertBox.textContent='Ο κωδικός έληξε. Σάρωσε το νέο QR στον υπολογιστή.';
        return loginView();
      }
    }
    const response=await fetch('/state');
    if(response.status===401) return loginView();
    state=await response.json();
    if (sessionStorage.pending) {
      if(sessionStorage.pendingActor===state.me.login) return act({});
      delete sessionStorage.pending;
      alertBox.textContent='Εκκρεμεί έλεγχος προηγούμενης υποβολής από άλλο χειριστή.';
    }
    render();
  } catch {alertBox.innerHTML=button('Επανασύνδεση','location.reload()');}
}
function transfer(num) {
  const size=state.splits[num].length;
  const targets=Array.from({length:state.shop.tables},(_,i)=>i+1).filter(n=>!state.bills[n] && !state.seated[n] && state.floor[n].seats>=size);
  if(!targets.length) return '';
  return `<details><summary>Μεταφορά τραπεζιού</summary>
    <form onsubmit="event.preventDefault();act({action:'move',table:${num},target:+this.destination.value})">
    <label>Νέο τραπέζι<select name="destination">${join(targets,n=>'<option>'+n+'</option>')}</select></label>
    <button>Μεταφορά</button></form></details>`;
}
function cancelForm(o) {
  if(!state.me.actions.includes('cancel')) return '';
  const untouched=!Object.keys(o.started||{}).length && new Set(o.stations).size===o.pending.length;
  return `<details><summary>Ακύρωση #${o.id}</summary><form onsubmit="event.preventDefault();act({action:'cancel',id:${o.id},reason:this.reason.value,mode:this.mode.value})">
    <label>Χειρισμός υλικών<select name="mode" required><option value="">Επίλεξε</option>
    ${untouched?'<option value="restore">Δεν παρασκευάστηκε • επιστροφή υλικών</option>':''}
    ${o.held?'':'<option value="waste">Παρασκευάστηκε • φύρα όλου του δελτίου</option>'}</select></label>
    ${field('Αιτία','reason','','text','required maxlength="60"')}<button>Ακύρωση δελτίου</button></form></details>`;
}
const cents = v => Math.round(Number(v)*100);
function payment(num,total) {
  if(!state.shiftOpen) return 'Απαιτείται ανοιχτή βάρδια.';
  const parts=state.splits[num];
  const split=parts.length<2?'':`<details><summary>Ισόποσα ανά άτομο · ${parts.length}</summary>
    <form onsubmit="event.preventDefault();act({action:'settle',table:${num},methods:new FormData(this).getAll('method')})">
    ${join(parts,(amount,i)=>`<label>Άτομο ${i+1} · ${money(amount)}
      <select name="method"><option value="cash">Μετρητά</option><option value="card">Κάρτα</option></select></label>`)}
    <small>Δοκιμαστική καταγραφή όλων των μεριδίων μαζί.</small>
    <button class="primary">Κλείσιμο με διαχωρισμό</button></form></details>`;
  return (num<100000?discountForm(num):'')+split+`<details><summary>Κλείσιμο τραπεζιού</summary>
    <form onsubmit="event.preventDefault();act({action:'settle',table:${num},cash:cents(this.cash.value)})">
    ${field('Μετρητά (€)','cash',(total/100).toFixed(2),'number',`min="0" max="${total/100}" step="0.01" required`)}
    <small>Το υπόλοιπο καταγράφεται ως κάρτα. Δεν εκτελείται χρέωση POS.</small>
    <button class="primary">Δοκιμαστικό κλείσιμο</button></form></details>`;
}
function countForm() {
  return `<details><summary>Καταμέτρηση υλικού</summary>
    <form onsubmit="event.preventDefault();act({action:'count',uid:this.uid.value,lot:this.lot.value,expiry:this.expiry.value,warehouse:this.warehouse.value,name:this.item.value,quantity:+this.physical.value,reason:this.explanation.value,value:cents(this.amount.value)})">
    ${warehousePicker()}<label>Υλικό<select name="item">${join(Object.keys(state.stock),n=>`<option value="${esc(n)}">${esc(n)} (${unit(n)})</option>`)}</select></label>
    ${field('ID για μέτρηση παρτίδας','uid','')}${field('Παρτίδα για πλεόνασμα','lot','')}${field('Επιβεβαιωμένη λήξη','expiry','','date')}
    ${field('Πραγματική ποσότητα','physical','','number','required min="0"')}
    ${field('Αξία πλεονάσματος (€) μόνο για μηδενικό υπόλοιπο','amount','','number','min="0" step="0.01"')}
    ${field('Αιτία','explanation','','text','required maxlength="60"')}<button>Καταχώριση απογραφής</button></form></details>`;
}
const localTime = iso => new Date(iso).toLocaleString('el-GR');
main.addEventListener('input',e=>{
  if([6,11].includes(page) && e.target.form) e.target.form.dataset.edited='true';
});
function shiftView() {
  const current=state.shifts.at(-1);
  const history=state.shifts.filter(s=>s.closed).reverse();
  return '<h1>Βάρδια</h1><article>'+(state.shiftOpen?
    cashEntries(current)+row('Άνοιγμα '+esc(current.operator),localTime(current.opened))+row('Αρχικό ποσό',money(current.opening))+
    row('Μετρητά',money(current.cash))+row('Κάρτα',money(current.card))+row('Αναμενόμενα στο συρτάρι',money(current.expected))+
    `<form onsubmit="event.preventDefault();act({action:'close_shift',counted:cents(this.counted.value),reason:this.reason.value})">
    ${field('Καταμέτρηση (€)','counted','','number','min="0" step="0.01" required')}
    ${field('Αιτιολογία διαφοράς','reason','','text','maxlength="60"')}<button>Κλείσιμο βάρδιας</button></form>`:
    `<form onsubmit="event.preventDefault();act({action:'open_shift',opening:cents(this.opening.value)})">
    ${field('Αρχικό ποσό (€)','opening','0','number','min="0" step="0.01" required')}<button class="primary">Άνοιγμα βάρδιας</button></form>`)+
    '</article><h2>Προηγούμενες βάρδιες</h2>'+join(history,s=>'<article>'+row('#'+s.id+' · '+esc(s.closer),localTime(s.closed))+
      row('Μετρητά / Κάρτα',money(s.cash)+' / '+money(s.card))+row('Διαφορά '+esc(s.reason),money(s.difference))+'</article>');
}
const activity={vendor:'Προμηθευτής',purchase:'Αγορά',book:'Κράτηση',booking:'Αλλαγή κράτησης',transfer:'Διακίνηση',formula:'Συνταγή',produce:'Παραγωγή',discount:'Έκπτωση',zone:'Ζώνη',start:'Έναρξη',fire:'Εντολή παρασκευής',send:'Αποστολή',settle:'Κλείσιμο τραπεζιού',cancel:'Ακύρωση',move:'Μεταφορά',ready:'Έτοιμο',
  staff:'Πρόσβαση',open_shift:'Άνοιγμα βάρδιας',close_shift:'Κλείσιμο βάρδιας',count:'Καταμέτρηση',
  waste:'Φύρα',receive:'Παραλαβή',shop:'Κατάστημα',ingredient:'Υλικό',dish:'Μενού'};
function detailsText(detail) {
  const values=JSON.parse(detail);
  const fields={device:'Συσκευή',site:'Σημείο',table:'Τραπέζι',target:'Προορισμός',id:'Δελτίο',name:'Είδος',login:'Χρήστης',reason:'Αιτία',
    station:'Σταθμός',cash:'Μετρητά',quantity:'Μέτρηση',qty:'Ποσότητα',value:'Αξία'};
  return Object.entries(values).filter(([key])=>Object.hasOwn(fields,key))
    .map(([k,v])=>fields[k]+' '+esc(['cash','value'].includes(k)?money(v):v)).join(' · ');
}
function team() {
  const roles={supervisor:'Επόπτης',floor:'Σέρβις',kitchen:'Παρασκευή',cash:'Ταμείο',stock:'Αποθήκη'};
  return `<h1>Ομάδα</h1><article><h2>Νέος χειριστής ή αλλαγή πρόσβασης</h2>
    <form onsubmit="event.preventDefault();act({...Object.fromEntries(new FormData(this)),action:'staff',enabled:true})">
    ${field('Χρήστης','login','','text','required maxlength="32" autocomplete="off"')}
    <label>Ρόλος<select name="role">${join(Object.entries(roles),([k,v])=>'<option value="'+k+'">'+v+'</option>')}</select></label>
    ${field('Νέος κωδικός','password','','password','required minlength="10" autocomplete="new-password"')}
    <button class="primary">Αποθήκευση πρόσβασης</button></form></article>`+
    join(state.team,([user,role,on],i)=>row(esc(user)+' · '+(roles[role]||'Ιδιοκτήτης'),
      on && role!=='owner'?button('Απενεργοποίηση','disableUser('+i+')'):on?'Ενεργός':'Ανενεργός'))+
    '<h2>Αξίες πριν και μετά</h2>'+join([...state.audit].reverse(),x=>row(esc(x.actor+' · '+x.action+' #'+x.ref+' · '+x.reason)+'<br>'+localTime(x.time),money(x.before)+' → '+money(x.after)))+'<h2>Πρόσφατες ενέργειες</h2>'+join(state.events,([time,user,action,detail])=>
      '<article>'+row(esc(user),localTime(time))+esc(activity[action]||action)+' · '+detailsText(detail)+'</article>');
}
function disableUser(i) {
  const [login,role]=state.team[i];
  if(confirm('Απενεργοποίηση χρήστη '+login+';')) act({action:'staff',login,role,enabled:false});
}
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
