function esc(value) {
  const node=document.createElement('span');
  node.textContent=String(value);
  return node.innerHTML.replaceAll('"','&quot;').replaceAll("'",'&#39;');
}
const uuid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)), n=>n.toString(16).padStart(2,'0')).join('');
let lastMinute;
let category='', station=localStorage.station || '', editor='shop', selected='';
const main = document.querySelector('main');
const alertBox = document.querySelector('[role=alert]');
const pages = ['Σάλα','Κουζίνα','Ταμείο','Αποθήκη','Food cost','Ρυθμίσεις'];
let state, page = 0, table = 0, draft = Object.create(null), note = '', busy = false;
const money = x => x == null ? '—' : (x/100).toLocaleString('el-GR',{style:'currency',currency:'EUR'});
const unit = name => state.units[name];
const join = (list, fn) => list.map(fn).join('');
const row = (a,b) => `<div class="row"><div>${a}</div><b>${b}</b></div>`;
const button = (text,code,css='') => `<button class="${css}" onclick="${code}">${text}</button>`;
function go(index, number=0) {
  if (Object.keys(draft).length && !confirm('Να απορριφθούν οι μη απεσταλμένες επιλογές;')) return;
  category=''; page=index; table=number; draft=Object.create(null); note=''; alertBox.textContent='';
  render(); window.scrollTo(0,0);
}
function bill(o, area) {
  return `<h2>Τραπέζι ${o.table} · #${o.id}</h2>` +
    join(o.lines.filter((line,i)=>!area || o.stations[i]===area), ([name,n,total])=>row(n+' × '+esc(name), money(total))) +
    (o.note ? '<p>'+esc(o.note)+'</p>' : '') + (area?'':row('Σύνολο', money(o.total)));
}
function printBill(id) {
  const order=state.orders.find(o=>o.id===id);
  document.querySelector('#paper').innerHTML='<h2>'+esc(state.shop.title)+' • ΜΗ ΦΟΡΟΛΟΓΙΚΟ</h2>'+
    (order.group ? join(state.orders.filter(o=>o.group===order.group),o=>bill(o))+row('Τελικό σύνολο',money(order.bill_total)) : bill(order))+
    'Δοκιμαστικός λογαριασμός';
  window.print();
}
function edit(index, delta) {
  const name=Object.keys(state.menu)[index];
  draft[name]=(draft[name]||0)+delta;
  if (!draft[name]) delete draft[name];
  render();
}
function hall() {
  const open=state.orders.filter(o=>o.status!=='closed');
  if (!table) return row('<h1>Τραπέζια</h1>',Object.keys(state.bills).length+' ανοιχτά')+'<div class="grid">'+join(Array.from({length:state.shop.tables},(_,i)=>i+1), n=>{
    const orders=open.filter(o=>o.table===n);
    const queued=orders.some(o=>o.status==='queue');
    return button(`<b>Τραπέζι ${n}</b><small>${queued?'Στην κουζίνα':orders.length?'Έτοιμο':'Ελεύθερο'}</small>${orders.length?money(state.bills[n].total):''}`,
      'go(0,'+n+')','tile '+(queued?'busy':orders.length?'ready':''));
  })+'</div>';
  const items=Object.entries(state.menu);
  return row('<h1>Τραπέζι '+table+'</h1>',button('Πίσω','go(0)'))+
    filters(['Όλα',...new Set(items.map(([,m])=>m.category))],category,'category')+
    '<div class="grid">'+join(items,([name,m],i)=>{
      if (!m.active || (category && category!==m.category)) return '';
      const info='<b>'+esc(name)+'</b>'+money(m.price);
      if (!m.available) return '<button class="tile" disabled>'+info+'<small>Εξαντλήθηκε</small></button>';
      return button(info+'<small>'+m.available+' διαθέσιμα ＋</small>','edit('+i+',1)','tile');
    })+'</div>'+
    (Object.keys(draft).length ? '<article><h2>Νέα παραγγελία</h2>'+
      join(Object.entries(draft),([name,n])=>row(n+' × '+esc(name),button('−','edit('+Object.keys(state.menu).indexOf(name)+',-1)')))+
      `<label>Σχόλιο κουζίνας<input maxlength="150" value="${esc(note)}" oninput="note=this.value"></label>`+
      button('Αποστολή στην κουζίνα','sendOrder()','primary')+'</article>':'')+
    join(open.filter(o=>o.table===table),o=>'<article>'+bill(o)+(o.status==='queue'?'Στην κουζίνα':'Έτοιμο')+'</article>');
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
    const cards=join(queue,o=>join(o.pending,(area,i)=>{
      if (station && station!==area) return '';
      const age=o.created?Math.max(0,Math.floor((Date.now()-Date.parse(o.created))/60000)):0;
      return '<article class="'+(age>=state.shop.minutes?'late':'')+'">'+
        row(esc(area),age+' λεπτά')+bill(o,area)+
        button('Έτοιμο','complete('+o.id+','+i+')','primary')+'</article>';
    }));
    return '<h1>Παρασκευή</h1>'+filters(['Όλοι',...areas],station,'station')+
      '<div class="grid">'+(cards||'<p>Δεν υπάρχουν εκκρεμή δελτία.</p>')+'</div>';
  }
  const bills=join(Object.entries(state.bills),([num,b])=>{
    const orders=state.orders.filter(o=>o.table===Number(num) && o.status!=='closed');
    return '<article>'+join(orders,o=>bill(o))+row('Σύνολο τραπεζιού',money(b.total))+
      (b.ready?button('Δοκιμαστικό κλείσιμο',`act({action:'settle',table:${num}})`,'primary'):'Αναμονή παρασκευής')+'</article>';
  });
  const history=state.orders.filter(o=>o.status==='closed' && (!o.group||o.group===o.id)).reverse();
  return '<h1>Ταμείο</h1>'+(bills||'Δεν υπάρχουν ανοικτοί λογαριασμοί.')+
    '<h2>Κλειστοί λογαριασμοί</h2>'+join(history,o=>row('Τραπέζι '+o.table+' · '+money(o.bill_total??o.total),
      button('Εκτύπωση • Μη φορολογικό','printBill('+o.id+')')));
}
function complete(id,i) {
  const order=state.orders.find(o=>o.id===id);
  act({action:'ready',id,station:order.pending[i]});
}
function inventory() {
  return '<h1>Αποθήκη</h1>'+row('Συνολικό κόστος φύρας',money(state.waste))+
    '<article><form onsubmit="record(event)"><label>Κίνηση<select name="kind" onchange="toggleFields(this.form)"><option value="waste">Φύρα</option><option value="receive">Παραλαβή</option></select></label>'+
    '<label>Υλικό<select name="ingredient">'+join(Object.keys(state.stock),n=>`<option value="${esc(n)}">${esc(n)} (${unit(n)})</option>`)+'</select></label>'+
    '<label>Ποσότητα στη μονάδα του υλικού<input required type="number" min="1" name="qty"></label><label>Αιτία φύρας<input name="reason" required maxlength="120"></label><label hidden>Συνολική καθαρή αξία (€)<input disabled type="number" min="0.01" step="0.01" name="amount" required></label><button class="primary">Καταχώριση</button></form></article>'+
    '<h2>Υπόλοιπα</h2>'+join(Object.entries(state.stock),([name,[q,v]])=>row(esc(name)+' · '+q+' '+unit(name)+(q<=state.minimum[name]?' <span>Χαμηλό</span>':''),money(v)))+
    '<h2>Τελευταίες κινήσεις</h2>'+join(state.moves.slice(-20).reverse(),m=>row(esc(m.reason)+' · '+esc(m.name)+' '+m.qty+' '+unit(m.name),money(m.value)));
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
  act({action:f.kind.value,name:f.ingredient.value,qty:Number(f.qty.value),reason:f.reason.value,value:Math.round(Number(f.amount.value)*100)});
}
function costs() {
  return '<h1>Food cost</h1><article><h2>Όλοι οι κλειστοί λογαριασμοί</h2>'+
    row('Καθαρές πωλήσεις',money(state.sales))+row('Αναλώσεις',money(state.used))+row('Φύρα',money(state.waste))+
    '</article><h1>Κόστος ανά μερίδα</h1><p>Υλικά ως ποσοστό της ενδεικτικής καθαρής τιμής πώλησης</p>'+
    join(Object.entries(state.menu),([name,m])=>'<article>'+row('<h2>'+esc(name)+'</h2>',m.percent==null?'Χωρίς απόθεμα':m.percent+'%')+
      join(Object.entries(m.recipe),([k,q])=>esc(k)+' '+q+' '+unit(k)+' · ')+row('Κόστος / Τιμή',money(m.cost)+' / '+money(m.price))+row('Τιμή για στόχο '+state.shop.target+'%',money(m.suggested))+'</article>');
}
function render() {
  lastMinute=Math.floor(Date.now()/60000);
  document.querySelector('strong').textContent=state.shop.title;
  document.title=state.shop.title+' · '+pages[page];
  document.documentElement.style.setProperty('--brand',state.shop.color);
  const rgb=state.shop.color.slice(1).match(/../g).map(hex=>parseInt(hex,16)/255);
  const [r,g,b]=rgb.map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4);
  const light=0.2126*r+0.7152*g+0.0722*b>0.179;
  document.documentElement.style.setProperty('--ink',light?'#101010':'white');
  localStorage.station=station;
  document.querySelector('nav').innerHTML=join(pages,(p,i)=>button(p,'go('+i+')',i===page?'active':''));
  main.innerHTML=[hall,tickets,tickets,inventory,costs,settings][page]();
  if(page===3) toggleFields(main.querySelector('form'));
}
function sendOrder() { act({action:'send',table,items:draft,note}); }
async function act(payload) {
  if (busy) return;
  busy=true; main.inert=true; document.querySelector('nav').inert=true;
  const body=sessionStorage.pending || JSON.stringify({...payload,key:uuid(),revision:state.revision});
  sessionStorage.pending=body;
  try {
    const res=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json'},body});
    const result=await res.json();
    if (!res.ok && res.status!==409) throw Error();
    delete sessionStorage.pending;
    if (result.error) {
      alertBox.textContent=result.error;
      const latest=await (await fetch('/state')).json();
      if (latest.revision===state.revision) {
        window.scrollTo(0,0);
        return;
      }
      state=latest;
    } else {
      state=result;
      if (page===5) selected=payload.name?.trim()||'';
      draft=Object.create(null); note=''; table=0; alertBox.textContent=page===5?'Αποθηκεύτηκε.':'';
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
  if (busy || sessionStorage.pending || (state && (page===3 || page===5 || table))) return;
  try {
    const latest=await (await fetch('/state')).json();
    if (busy || sessionStorage.pending || (state && (page===3 || page===5 || table))) return;
    if (!state || latest.revision>state.revision || (page===1 && latest.revision===state.revision && Math.floor(Date.now()/60000)!==lastMinute)) {state=latest; render();}
  } catch {alertBox.textContent='Αδυναμία σύνδεσης στον διακομιστή.';}
}
if (sessionStorage.pending) act({}); else refresh();
setInterval(refresh,3500);

function field(title,key,value,type='text',extra='') {
  return `<label>${esc(title)}<input name="${key}" type="${type}" value="${esc(value)}" ${extra}></label>`;
}
function settings() {
  const tabs={shop:'Κατάστημα',dish:'Μενού',ingredient:'Υλικά'};
  let html='<h1>Ρυθμίσεις</h1><div class="filters">'+join(Object.entries(tabs),([k,v])=>
    button(v,`editor='${k}';selected='';render()`,editor===k?'active':''))+'</div>';
  const shop=state.shop;
  let fields='';
  if (editor==='shop') {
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
      fields+=field('Καθαρή τιμή (€)','price',m?m.price/100:'','number','required min="0.01" step="0.01"')+
        field('Κατηγορία','category',m?.category||'Φαγητό','text','required')+
        field('Σταθμός παρασκευής','station',m?.station||'Κουζίνα','text','required')+
        `<label><input type="checkbox" name="active" ${m?.active===false?'':'checked'}> Διαθέσιμο στη σάλα</label>`+
        '<h2>Συνταγή ανά μερίδα</h2><div class="grid">'+join(Object.keys(state.stock),(n,i)=>
          field(n+' ('+unit(n)+')','qty'+i,m?.recipe[n]||'','number','min="0" placeholder="0"'))+'</div>';
    } else {
      fields+='<label>Μονάδα<select name="unit">'+join(selected?[unit(selected)]:['g','ml','τεμ.'],u=>'<option>'+u+'</option>')+
        '</select></label>'+field('Όριο χαμηλού αποθέματος','minimum',state.minimum[selected]||0,'number','min="0" required');
    }
  }
  return html+'<article><form onsubmit="saveSettings(event)">'+fields+'<button class="primary">Αποθήκευση</button></form></article>';
}
function saveSettings(event) {
  event.preventDefault();
  const data=Object.fromEntries(new FormData(event.target));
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
    act({action:editor,name,unit:data.unit,minimum:+data.minimum});
    return;
  }
  const recipe=Object.fromEntries(Object.keys(state.stock).map((n,i)=>[n,+data['qty'+i]]).filter(([,q])=>q>0));
  act({action:editor,name,recipe,price:Math.round(+data.price*100),category:data.category,
    station:data.station,active:!!data.active});
}
