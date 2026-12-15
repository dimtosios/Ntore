"""Non-fiscal restaurant records, in integer base units and euro cents."""
from datetime import date, datetime, timedelta
import traceability
from settings import label, number
from service import active_orders, now

MAIN = 'Κουζίνα'
STORES = (MAIN, 'Κεντρική', 'Μπαρ', 'Ψυγείο')


def initialize(s):
    for key in ('suppliers', 'documents', 'bookings', 'production'):
        s.setdefault(key, [])
    s.setdefault('stores', {k:{} for k in STORES[1:]})
    s.setdefault('formulas', {})
    if 'lots' not in s:
        s['lots'] = [dict(name=k, qty=v[0], location=MAIN, lot='', expiry='', source=0)
                     for k, v in s['stock'].items() if v[0]]
    traceability.init(s)


def by_id(items, key):
    return items[number(key, 1, len(items))-1]


def day(value):
    return date.fromisoformat(value).isoformat()


def adjust_lots(s, name, delta, location, source, lot, expiry, expired_ok, uid, inputs):
    if delta > 0:
        traceability.inbound(s,name,delta,location,source,lot,expiry,inputs)
        return []
    remaining = -delta
    used = []
    today = date.today().isoformat()
    for entry in sorted(s['lots'], key=lambda x:x['expiry'] or '9999-12-31'):
        if entry['location'] != location or entry['name'] != name:
            continue
        if source is not None and entry['source'] != source:
            continue
        if uid is not None and entry['uid']!=uid:
            continue
        if not expired_ok and not traceability.usable(s,entry):
            continue
        take = min(remaining, entry['qty'])
        entry['qty'] -= take
        used.append(dict(entry, qty=take))
        remaining -= take
        if not remaining:
            break
    if remaining:
        raise ValueError('Ανεπαρκές απόθεμα • '+name+' • έλεγξε παρτίδα και λήξη.')
    s['lots'] = [x for x in s['lots'] if x['qty']]
    return used


def availability(s,location=MAIN):
    usable = {k:0 for k in s['stock']}
    today = date.today().isoformat()
    for lot in s['lots']:
        if lot['location'] == location and traceability.usable(s,lot):
            usable[lot['name']] += lot['qty']
    return usable


def purchase(s, p, actor, move):
    kind = p['kind']
    if kind not in ('PO','INV','RETURN','PAY','CREDIT'):
        raise ValueError('Άγνωστο παραστατικό.')
    vendor = by_id(s['suppliers'], p['supplier'])
    ref = label(p['ref'])
    issued = day(p['date'])
    history = s['documents']
    if any(d['supplier']==vendor['id'] and d['kind']==kind and d['ref'].casefold()==ref.casefold()
           for d in history):
        raise ValueError('Το παραστατικό υπάρχει ήδη.')
    doc = dict(id=len(history)+1, supplier=vendor['id'], kind=kind, ref=ref, date=issued,
               actor=actor, created=now(), lines=[], net=0, vat=0, total=0)
    parent = None
    if p.get('source'):
        parent = by_id(history,p['source'])
        expected = {'INV':'PO','RETURN':'INV','CREDIT':'INV'}.get(kind)
        if parent['kind']!=expected or parent['supplier']!=vendor['id'] or issued<parent['date']:
            raise ValueError('Ακατάλληλο παραστατικό προέλευσης.')
        doc['source'] = parent['id']
    if kind in ('RETURN','CREDIT') and not parent:
        raise ValueError('Επίλεξε τιμολόγιο.')
    if kind in ('PAY','CREDIT'):
        amount = number(p['amount'],1,1000000000)
        if kind=='PAY' and amount>vendor['balance']:
            raise ValueError('Το ποσό υπερβαίνει το υπόλοιπο.')
        doc.update(total=amount, reason=label(p['reason']))
    else:
        rows = p['lines']
        if not isinstance(rows,list) or not 1<=len(rows)<=100:
            raise ValueError('Συμπλήρωσε γραμμές.')
        for row in rows:
            name = row['name']
            if name not in s['stock'] or any(x['name']==name for x in doc['lines']):
                raise ValueError('Άγνωστο ή διπλό υλικό.')
            qty = number(row['qty'],1,10000000)
            original = None
            if parent:
                original = next((x for x in parent['lines'] if x['name']==name),None)
                if not original or original.get('applied',0)+qty>original['qty']:
                    raise ValueError('Υπέρβαση διαθέσιμης ποσότητας παραστατικού.')
                previous = original.get('applied',0)
                original['applied'] = previous+qty
            if kind=='RETURN':
                # Cumulative rounding preserves the last cent across partial returns.
                def portion(field):
                    def accumulated(n):
                        return (2*original[field]*n+original['qty'])//(2*original['qty'])
                    return accumulated(previous+qty)-accumulated(previous)
                net, vat, rate = portion('net'), portion('vat'), original['rate']
            else:
                net = number(row['net'],1,1000000000)
                rate = number(row['rate'],0,100)
                vat = (net*rate+50)//100
            line = dict(name=name, qty=qty, net=net, rate=rate, vat=vat)
            if kind=='INV':
                expiry = day(row['expiry']) if row.get('expiry') else ''
                if expiry and expiry<issued:
                    raise ValueError('Λήξη πριν την ημερομηνία τιμολογίου.')
                lot = label(row['lot']) if row.get('lot') else ref
                line.update(expiry=expiry,lot=lot)
                move(s,name,qty,'Τιμολόγιο '+ref,net,source=doc['id'],lot=lot,expiry=expiry)
            if kind=='RETURN':
                outgoing = -move(s,name,-qty,'Επιστροφή '+ref,source=parent['id'],expired_ok=True)
                line.update(stockValue=outgoing, variance=net-outgoing)
                doc['variance'] = doc.get('variance',0)+net-outgoing
            doc['lines'].append(line)
            doc['net'] += net
            doc['vat'] += vat
        doc['total'] = doc['net']+doc['vat']
    if kind in ('CREDIT','RETURN'):
        parent['credited'] = parent.get('credited',0)+doc['total']
        if parent['credited']>parent['total']:
            raise ValueError('Υπέρβαση αξίας τιμολογίου.')
    if kind!='PO':
        vendor['balance'] += doc['total'] if kind=='INV' else -doc['total']
    history.append(doc)


def booking(s,p):
    if p['action']=='book':
        table = number(p['table'],1,s['shop']['tables'])
        guests = number(p['guests'],1,s['floor'][str(table)]['seats'])
        start = datetime.strptime(p['start'],'%Y-%m-%dT%H:%M')
        end = start+timedelta(minutes=number(p['minutes'],15,720))
        start, end = start.isoformat(timespec='minutes'), end.isoformat(timespec='minutes')
        if any(b['table']==table and b['status'] in ('booked','seated') and
               start < b['end'] and end > b['start'] for b in s['bookings']):
            raise ValueError('Υπάρχει κράτηση την ίδια ώρα.')
        s['bookings'].append(dict(id=len(s['bookings'])+1,table=table,guests=guests,
                                  name=label(p['name']),start=start,end=end,status='booked'))
        return
    b = by_id(s['bookings'],p['id'])
    status = p['status']
    if b['status']=='seated' and status=='cancelled' and not active_orders(s,b['table']):
        b['status'] = status
        return
    if b['status']!='booked' or status not in ('seated','cancelled','absent'):
        raise ValueError('Η κράτηση έχει ήδη ενημερωθεί.')
    if status=='seated' and (active_orders(s,b['table']) or seated(s,b['table'])):
        raise ValueError('Το τραπέζι είναι κατειλημμένο.')
    b['status'] = status


def seated(s,table):
    return next((b for b in s['bookings'] if b['table']==table and b['status']=='seated'),None)


def handle(s,p,actor,move):
    action = p['action']
    if action=='vendor':
        name, code = label(p['name']), label(p['code']).upper()
        if any(v['code']==code or v['name'].casefold()==name.casefold() for v in s['suppliers']):
            raise ValueError('Ο προμηθευτής υπάρχει ήδη.')
        s['suppliers'].append(dict(id=len(s['suppliers'])+1,name=name,code=code,balance=0))
    elif action=='purchase':
        purchase(s,p,actor,move)
    elif action in ('book','booking'):
        booking(s,p)
    elif action=='transfer':
        source, target = p['from'], p['to']
        if source==target or source not in STORES or target not in STORES:
            raise ValueError('Έλεγξε τις αποθήκες.')
        name = p['name']
        qty = number(p['qty'],1,10000000)
        reason = source+' → '+target
        value = -move(s,name,-qty,reason,location=source)
        parts = s['moves'][-1]['parts']
        move(s,name,qty,reason,value,location=target,restore=parts)
    elif action=='formula':
        name = p['name']
        ingredients = p['ingredients']
        if name not in s['stock'] or not isinstance(ingredients,dict) or not ingredients or name in ingredients:
            raise ValueError('Έλεγξε τη συνταγή παραγωγής.')
        for item,qty in ingredients.items():
            if item not in s['stock']:
                raise ValueError('Άγνωστο υλικό.')
            number(qty,1,10000000)
        s['formulas'][name] = dict(ingredients=ingredients,yieldQty=number(p['yieldQty'],1,10000000))
    elif action=='produce':
        name = p['name']
        formula = s['formulas'][name]
        qty = number(p['qty'],1,10000000)
        lot = label(p['lot'])
        expiry = day(p['expiry'])
        if expiry < date.today().isoformat():
            raise ValueError('Μη έγκυρη λήξη.')
        if any(x['name']==name and x['lot'].casefold()==lot.casefold() for x in s['production']):
            raise ValueError('Υπάρχει ήδη αυτή η παρτίδα παραγωγής.')
        value,inputs = 0,[]
        for k,q in formula['ingredients'].items():
            value -= move(s,k,-q,'Παραγωγή '+lot)
            inputs.extend(dict(uid=x['uid'],qty=x['qty']) for x in s['moves'][-1]['parts'])
        move(s,name,qty,'Παραγωγή '+lot,value,lot=lot,expiry=expiry,inputs=inputs)
        s['production'].append(dict(uid=s['lots'][-1]['uid'],name=name,lot=lot,qty=qty,value=value,formula=formula,time=now()))
    else:
        return False
    return True


def check_tables(s):
    for b in s['bookings']:
        if b['status'] in ('booked','seated') and s['floor'].get(str(b['table']),{}).get('seats',0)<b['guests']:
            raise ValueError('Η αλλαγή επηρεάζει ενεργή κράτηση.')
