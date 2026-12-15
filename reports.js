let filtersReport={};
const sumBy=(xs,fn)=>xs.reduce((v,x)=>v+fn(x),0);
const channelNames={hall:'Σάλα',pickup:'Παραλαβή',delivery:'Διανομή'};
const deltaPct=(x,y)=>y?((x-y)*100/y).toFixed(1)+'%':'— (μηδενική βάση)';
function aggregate(f,from,to){
  const groups=new Map(),days=new Map(),rows=[];
  let sales=0,netSales=0,cost=0,cash=0,card=0;
  for(const o of state.orders){
    if(o.status!=='closed')continue;
    const date=o.closed.slice(0,10),channel=o.channel||'hall';
    if(from&&date<from||to&&date>to||f.operator&&o.cashier!==f.operator||f.channel&&channel!==f.channel)continue;
    if(!o.reversal&&!f.dish){cash+=o.cash||0;card+=o.card||0}

    o.lines.forEach(([dish,qty,v],i)=>{
      const gross=o.reversal?0:o.breakdown[i].gross;
      const net=o.reversal?0:o.breakdown[i].net;
      if(f.dish&&f.dish!==dish)return;
      const used=o.usage?sumBy(o.usage[i],x=>x.value):(i?0:o.cost);
      const group=({operator:o.cashier,day:date,channel:channelNames[channel],shift:'#'+o.shift})[f.group]||dish;
      const x=groups.get(group)||{qty:0,sales:0,net:0,cost:0};
      x.qty+=qty;x.sales+=gross;x.net+=net;x.cost+=used;groups.set(group,x);
      days.set(date,(days.get(date)||0)+gross);
      sales+=gross;netSales+=net;cost+=used;
      rows.push([date,o.id,o.cashier,channelNames[channel],dish,qty,gross,net,used,net-used]);
    });
  }
  return {groups,days,rows,sales,netSales,cost,cash,card};
}
function ledger(f){
  const site=f.location||'Κουζίνα',item=f.item||Object.keys(state.stock)[0];
  const moves=state.moves.filter(x=>x.name===item&&(x.location||'Κουζίνα')===site);
  const end=(site==='Κουζίνα'?state.stock:state.stores[site])[item]||[0,0];
  const start=[end[0]-sumBy(moves,x=>x.qty),end[1]-sumBy(moves,x=>x.value)];
  const lines=[];
  for(const m of moves){
    const d=m.time.slice(0,10);
    if(f.from&&d<f.from){start[0]+=m.qty;start[1]+=m.value}
    else if(!f.to||d<=f.to)lines.push(m);
  }
  const last=[start[0]+sumBy(lines,x=>x.qty),start[1]+sumBy(lines,x=>x.value)];
  const total=test=>sumBy(lines.filter(test),m=>m.qty);
  const counts=total(m=>m.reason.startsWith('Απογραφή'));
  const wasted=-total(m=>m.reason.startsWith('Φύρα'));
  const theoretical=-total(m=>/^(Δελτίο #|Ακύρωση #|Διόρθωση #)/.test(m.reason));
  const supplied=total(m=>!/^(Δελτίο #|Ακύρωση #|Διόρθωση #|Απογραφή|Φύρα)/.test(m.reason));
  return {lines,start,last,html:card(escPlain(item,site),row('Αρχή',start[0]+' · '+money(start[1]))+
    row('Καθαρές εισροές μαζί με παραγωγή',supplied)+row('Αναλώσεις δελτίων / άμεση φύρα',theoretical+' / '+wasted)+
    row('Διαφορά καταμετρήσεων',counts)+row('Ανάλωση βάσει υπολοίπων',start[0]+supplied-last[0])+
    row('Τέλος',last[0]+' · '+money(last[1]))+
    join(lines,m=>row(esc(m.reason)+'<br><small>'+m.time.slice(0,10)+'</small>',m.qty+' · '+money(m.value))))};
}
function escPlain(item,site){return item+' · '+site+' · '+unit(item)}
function productivity(f){
  const map=new Map();
  for(const o of state.orders)if(!o.parent)for(const [station,end] of Object.entries(o.finished||{})){
    const day=end.slice(0,10);
    if(f.from&&day<f.from||f.to&&day>f.to)continue;
    const start=o.started?.[station],key=station+' · '+(start?.operator||'Χωρίς έναρξη');
    const arr=map.get(key)||[];
    arr.push(start?(Date.parse(end)-Date.parse(start.time))/1000:null);map.set(key,arr);
  }
  return card('Παρασκευή ανά σταθμό και χειριστή',join([...map],([k,v])=>row(esc(k),v.length+' δελτία · '+(v[0]==null?'ελλιπής χρόνος':Math.round(sumBy(v,x=>x)/v.length)+' δευτ. μ.ό.'))));
}
function reportBody(){
  const f=filtersReport,a=aggregate(f,f.from,f.to),b=aggregate(f,f.previous,f.until);
  const metric=(t,v)=>'<div><small>'+esc(t)+'</small><span class="metric">'+v+'</span></div>';
  const periods=[f.from||'Αρχή',f.to||'σήμερα',f.dish,f.operator,channelNames[f.channel]].filter(Boolean).join(' · ');
  const avgQty=sumBy([...a.groups.values()],x=>x.qty)/a.groups.size||0;
  const avgContribution=(a.netSales-a.cost)/a.groups.size||0;
  const max=Math.max(1,...a.days.values());
  return '<article class="wide"><h2>'+esc(periods)+'</h2><div class="trend">'+metric('Πωλήσεις',money(a.sales))+metric('Χωρίς ΦΠΑ',money(a.netSales))+metric('Υλικά',money(a.cost))+metric('Συνεισφορά',money(a.netSales-a.cost))+'</div>'+
    (!f.dish?row('Μετρητά / κάρτα',money(a.cash)+' / '+money(a.card)):'')+
    row('Σύγκριση '+esc((f.previous||'αρχή')+' – '+(f.until||'σήμερα')),money(b.sales))+
    row('Μεταβολή',money(a.sales-b.sales)+' · '+deltaPct(a.sales,b.sales))+
    row('Δ συνεισφοράς',money((a.netSales-a.cost)-(b.netSales-b.cost)))+
    join([...a.days].sort(),([day,v])=>row(day,money(v))+`<div class="chartbar" style="width:${100*v/max}%"></div>`)+'</article>'+
    card('Δημοτικότητα και συνεισφορά','<small>Όρια μέσου όρου · '+avgQty.toFixed(1)+' μονάδες · '+money(Math.round(avgContribution))+'</small>'+
      join([...a.groups].sort((a,b)=>b[1].net-b[1].cost-a[1].net+a[1].cost),([k,v])=>row(esc(k)+' × '+v.qty+'<br><small>'+(v.qty>=avgQty?'Υψηλή':'Χαμηλή')+' ζήτηση · '+(v.net-v.cost>=avgContribution?'υψηλή':'χαμηλή')+' συνεισφορά</small>',
      money(v.sales)+' / '+money(v.net-v.cost)+'<br>Δ '+money(v.sales-(b.groups.get(k)?.sales||0))+'<br>Δ συν. '+money(v.net-v.cost-(b.groups.get(k)?.net||0)+(b.groups.get(k)?.cost||0)))))+ledger(f).html+productivity(f);
}
function downloadLines(){
  const f=filtersReport,a=aggregate(f,f.from,f.to);
  const data=[['Ημέρα UTC','Δελτίο','Ταμίας','Κανάλι','Είδος','Μονάδες','Πωλήσεις λεπτά','Χωρίς ΦΠΑ λεπτά','Κόστος λεπτά','Συνεισφορά λεπτά'],...a.rows];
  const csv=data.map(r=>r.map(x=>'"'+(typeof x==='string'&&/^[=+@\-\s]/.test(x)?"'":'')+String(x).replaceAll('"','""')+'"').join(';')).join('\r\n');
  const link=document.createElement('a');link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));link.download='Ntore.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
}
function reportKey(){return 'ntore-view:'+state.me.login+':'+state.site}
function reports(){
  const date=(title,key)=>field(title,key,filtersReport[key]||'','date');
  const all=[['','Όλα']];
  return '<h1>Αναφορές</h1><article class="ops"><form class="wide" onsubmit="event.preventDefault();filtersReport=Object.fromEntries(new FormData(this));render()"><div class="fields">'+
    date('Από UTC','from')+date('Έως UTC','to')+date('Σύγκριση από','previous')+date('Μέχρι','until')+
    choice('Είδος','dish',all.concat(opts(Object.keys(state.menu))))+choice('Κανάλι','channel',all.concat(Object.entries(channelNames)))+
    choice('Ταμίας','operator',all.concat(opts([...new Set(state.orders.map(o=>o.cashier).filter(Boolean))])))+
    choice('Ομαδοποίηση','group',[['dish','Είδος'],['operator','Ταμίας'],['day','Ημέρα'],['channel','Κανάλι'],['shift','Βάρδια']])+
    material('Ισοζύγιο υλικού','item')+choice('Χώρος','location',opts(places()))+
    '</div><button class="primary">Εφαρμογή φίλτρων</button></form><div class="batch wide">'+button('Αποθήκευση προβολής','localStorage[reportKey()]=JSON.stringify(filtersReport)')+
    button('Ανάκληση προβολής',"filtersReport=JSON.parse(localStorage[reportKey()]||'{}');render()")+button('Εκτύπωση',"printBlock('report')")+button('CSV πωλήσεων','downloadLines()')+
    '</div></article><div id="report" class="ops">'+reportBody()+'</div>';
}
