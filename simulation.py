"""Repeatable service rehearsal using a fresh database and the regular operator permissions."""
from pathlib import Path
import tempfile
import secrets
from html import escape
import demo
import server


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def rehearse():
    accounts = demo.seed(secrets.token_urlsafe())
    state = server.transact()

    def submit(actor,action,**fields):
        nonlocal state
        request = dict(action=action,revision=state['revision'],key=secrets.token_hex(),**fields)
        state = server.transact(request,token=accounts[actor])

    for key in (1,2):
        submit('tameio','booking',id=key,status='seated')
    submit('tameio','booking',id=3,status='absent')
    submit('sala','send',table=1,items={'Ντάκος':1})
    submit('manager','cancel',id=7,mode='restore',reason='Λάθος τραπέζι')
    menus = [{'Λεμονάδα':2,'Ντάκος':1}, {'Κοτόπουλο σχάρας':2,'Χωριάτικη':1},
             {'Πατάτες φούρνου':1,'Φέτα λαδορίγανη':1,'Λεμονάδα':1},
             {'Μπρουσκέτα':1,'Χωριάτικη':1}]
    for table in range(1,51):
        if table not in state['bills']:
            submit('sala','send',table=table,items=menus[table%4],guests=2)
    check(len(state['bills'])==50,'Τραπέζια')
    submit('manager','discount',table=5,rate=10,reason='Φιλοξενία')
    submit('sala','fire',id=3)
    for ticket in state['orders']:
        for station in ticket['pending']:
            if station not in ticket.get('started',{}):
                submit('chef','start',id=ticket['id'],station=station)
            submit('chef','ready',id=ticket['id'],station=station)
    state = server.transact()
    check(len(state['splits'][22])==4,'Άτομα κράτησης')
    for table,amounts in list(state['splits'].items()):
        methods = ['cash' if (table+i)%2 else 'card' for i in range(len(amounts))]
        submit('tameio','settle',table=table,methods=methods)
    state = server.transact()
    receipts = [o for o in state['orders'] if 'cash' in o]
    cash = sum(o['cash'] for o in receipts)
    card = sum(o['card'] for o in receipts)
    submit('tameio','close_shift',counted=15000+cash)
    state = server.transact()
    till = state['shifts'][0]
    check(not state['shiftOpen'] and not state['bills'] and not till['difference'],'Κλείσιμο')
    check(len(receipts)==51 and cash+card==state['sales']==till['cash']+till['card'],'Συμφωνία ταμείου')
    check([b['status'] for b in state['bookings']]==['completed','completed','absent'],'Κρατήσεις')
    check([v['balance'] for v in state['suppliers']]==[1579,3136],'Υπόλοιπα')
    for location,items in {'Κουζίνα':state['stock'],**state['stores']}.items():
        for name,(qty,value) in items.items():
            lots = sum(x['qty'] for x in state['lots'] if x['name']==name and x['location']==location)
            start = server.STOCK.get(name,[0,0]) if location=='Κουζίνα' else [0,0]
            moves = [m for m in state['moves'] if m['name']==name and m['location']==location]
            check(qty==lots==start[0]+sum(m['qty'] for m in moves) and qty>=0, name+' ποσότητα')
            check(value==start[1]+sum(m['value'] for m in moves) and value>=0, name+' αξία')
    return state


def simulate():
    old = server.DB
    try:
        with tempfile.TemporaryDirectory() as folder:
            server.DB = Path(folder)/'rehearsal.db'
            return rehearse()
    finally:
        server.DB = old


def report(s):
    def eur(n):
        return f'{n/100:.2f} €'.replace('.',',')
    def table(headers,rows):
        def tr(values):
            return '<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in values)+'</tr>'
        return '<div><table><thead>'+tr(headers)+'</thead><tbody>'+''.join(map(tr,rows))+'</tbody></table></div>'
    t=s['shifts'][0]
    kinds={'PO':'Παραγγελία','INV':'Τιμολόγιο','RETURN':'Επιστροφή με πίστωση','CREDIT':'Πίστωση','PAY':'Πληρωμή'}
    return """<!doctype html><html lang="el"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ντορέ · Κλείσιμο βάρδιας</title><style>
body{background:#f4f6fb;color:#192033;font:16px/1.5 system-ui;max-width:930px;margin:auto;padding:4vw}
h1{letter-spacing:-.04em} small,h2{color:#14584d}div{overflow:auto;border-radius:16px;background:white}
table{width:100%;border-collapse:collapse}td{padding:10px 14px;border-bottom:1px solid #e6ebf0}thead{background:#14584d;color:white}td:last-child{text-align:right}
</style><small>ΝΤΟΡΕ • ΠΡΟΣΟΜΟΙΩΣΗ • ΜΗ ΦΟΡΟΛΟΓΙΚΟ</small><h1>Κλείσιμο βάρδιας</h1>
<p>50 ταυτόχρονα ανοιχτά τραπέζια · 51 κλειστοί λογαριασμοί · 2 κρατήσεις ολοκληρώθηκαν · 1 μη εμφάνιση · 1 ακύρωση με επαναφορά υλικών</p>"""+table(
        ['Συμφωνία','Αξία'],[(k,eur(v)) for k,v in [('Πωλήσεις',s['sales']),('Μετρητά',t['cash']),('Κάρτα',t['card']),
        ('Αρχικό ποσό',t['opening']),('Καταμέτρηση',t['counted']),('Διαφορά',t['difference']),
        ('Ανάλωση',s['used']),('Φύρα',s['waste'])]])+'<h2>Αγορές</h2>'+table(
        ['Αριθμός','Τύπος','Προμηθευτής','Ποσό'],[(d['ref'],kinds[d['kind']],s['suppliers'][d['supplier']-1]['name'],eur(d['total'])) for d in s['documents']])+table(
        ['Προμηθευτής','Υπόλοιπο'],[(v['name'],eur(v['balance'])) for v in s['suppliers']])+'<h2>Τελική αποθήκη</h2>'+table(
        ['Χώρος','Υλικό','Ποσότητα','Αξία'],[(loc,k,str(q)+' '+s['units'][k],eur(v)) for loc,items in {'Κουζίνα':s['stock'],**s['stores']}.items() for k,(q,v) in items.items()])+'<h2>Λογαριασμοί</h2>'+table(
        ['#','Τραπέζι','Μετρητά','Κάρτα','Σύνολο'],[(o['id'],o['table'],eur(o['cash']),eur(o['card']),eur(o['bill_total'])) for o in s['orders'] if 'cash' in o])+'</html>'


if __name__=='__main__':
    print(report(simulate()))
