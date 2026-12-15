"""Item splits, visit discounts and auditable, same-shift financial reversals."""
from copy import deepcopy
from service import active_orders, now, shift
from settings import label, number
from operations import by_id


def price(o,rate,reason,scope):
    gross=sum(x[2] for x in o['lines'])
    discount=(gross*rate+50)//100
    o.update(discount=discount,discountReason=reason,total=gross-discount,rate=rate,scope=scope)


def partition(uses,qty,count):
    taken=[]
    for m in uses:
        q=m['qty']*qty//count
        value=(m['value']*qty*2+count)//(2*count)
        parts=[]
        remaining=q
        for part in m['parts']:
            n=min(remaining,part['qty'])
            if n:
                parts.append(dict(part,qty=n))
                part['qty']-=n
                remaining-=n
        m['parts']=[x for x in m['parts'] if x['qty']]
        m['qty']-=q
        m['value']-=value
        taken.append(dict(m,parts=parts,qty=q,value=value))
    return taken


def split(s,p,actor,move):
    o=by_id(s['orders'],p['id'])
    if o['status'] not in ('ready','queue') or not o.get('usage'):
        raise ValueError('Μη διαθέσιμο δελτίο.')
    i=number(p['line'],0,len(o['lines'])-1)
    name,count,gross=o['lines'][i]
    qty=number(p['qty'],1,count)
    station=o['stations'][i]
    transfer=p['action']=='split_move'
    pay=p['action']=='pay_item' or transfer
    if qty==count and len(o['lines'])==1:
        if not pay:
            raise ValueError('Χρησιμοποίησε ολική ακύρωση.')
        if len(active_orders(s,o['table']))==1:
            raise ValueError('Χρησιμοποίησε κλείσιμο τραπεζιού.')
    if pay and (station in o['pending'] or not shift(s) or o.get('channel','hall')!='hall'):
        raise ValueError('Απαιτείται έτοιμο είδος στη σάλα και ανοικτή βάρδια.')
    if qty<count and any(m['qty']*qty%count for m in o['usage'][i]):
        raise ValueError('Δεν προκύπτει ακέραιη μονάδα αποθήκης.')
    amount=gross*qty//count
    total=sum(x[2] for x in o['lines'])
    discount=(2*amount*o.get('discount',0)+total)//(2*total) if total else 0
    due=amount-discount
    uses=partition(o['usage'][i],qty,count)
    cost=sum(m['value'] for m in uses)
    whole=qty==count and len(o['lines'])==1
    if transfer:
        import menu_rules,operations
        target=number(p['target'],1,s['shop']['tables'])
        menu_rules.guard(s,target)
        if target==o['table'] or active_orders(s,target) or operations.seated(s,target):
            raise ValueError('Χρειάζεται άλλο ελεύθερο τραπέζι.')
        other=deepcopy(o)
        other.update(id=len(s['orders'])+1,parent=o['id'],table=target,guests=1,lines=[[name,qty,amount]],usage=[uses],
                     stations=[station],prep=[o['prep'][i]],meta=[o['meta'][i]],pending=[],total=due,discount=discount,cost=cost,status='ready')
        s['orders'].append(other)
        if whole:
            o.update(status='moved',pending=[])
            return
    elif pay:
        method=p['method']
        if method not in ('cash','card'):
            raise ValueError('Άγνωστη πληρωμή.')
        current=shift(s)
        current[method]+=due
        cash=due if method=='cash' else 0
        current['expected']+=cash
        paid=o if whole else deepcopy(o)
        if not whole:
            paid.update(id=len(s['orders'])+1,parent=o['id'])
            s['orders'].append(paid)
        paid.update(meta=[o['meta'][i]],lines=[[name,qty,amount]],usage=[uses],stations=[station],prep=[o['prep'][i]],
                    pending=[],total=due,discount=discount,cost=cost,status='closed',group=paid['id'],
                    bill_total=due,closed=now(),cashier=actor,shift=current['id'],cash=cash,card=due-cash)
        if whole:
            return
    else:
        reason=label(p['reason'])
        if p['mode']=='restore' and station in o['pending'] and station not in o['started']:
            for m in uses:
                move(s,m['name'],m['qty'],f"Διόρθωση #{o['id']} • "+reason,m['value'],
                     location=m['location'],restore=m['parts'])
        elif p['mode']=='waste' and not o.get('held'):
            s['lineWaste']+=cost
        else:
            raise ValueError('Έλεγξε στάδιο και τρόπο ακύρωσης.')
        s['corrections'].append(dict(order=o['id'],actor=actor,time=now(),item=name,qty=qty,
                                      mode=p['mode'],reason=reason,cost=cost,value=due,usage=uses))
    if qty==count:
        for field in ('lines','usage','stations','prep','meta'):
            o[field].pop(i)
        if station not in o['stations'] and station in o['pending']:
            o['pending'].remove(station)
        if not o['pending']:
            o['status']='ready'
    else:
        o['lines'][i]=[name,count-qty,gross-amount]
    o['total']-=due
    o['discount']=o.get('discount',0)-discount
    o['cost']-=cost


def reverse(s,p,actor):
    o=by_id(s['orders'],p['id'])
    current=shift(s)
    if not current or o.get('group')!=o['id'] or o.get('shift')!=current['id'] or o.get('reversal'):
        raise ValueError('Απαιτείται λογαριασμός της ανοικτής βάρδιας χωρίς προηγούμενη επιστροφή.')
    current['cash']-=o['cash']
    current['card']-=o['card']
    current['expected']-=o['cash']
    for ticket in s['orders']:
        if ticket.get('group')==o['id']:
            ticket['reversal']=dict(actor=actor,time=now(),reason=label(p['reason']))


def sales_breakdown(orders):
    """Allocate discounts to lines, then round net cumulatively per receipt and rate."""
    groups={}
    total_net=0
    for o in orders:
        if o['status']!='closed':
            continue
        rates=groups.setdefault(o.get('group',o['id']),{})
        gross=sum(x[2] for x in o['lines'])
        rest=o['total']
        o['breakdown']=[]
        for i,(_,_,v) in enumerate(o['lines']):
            amount=(2*v*rest+gross)//(2*gross) if gross else 0
            rest-=amount
            gross-=v
            rate=o['meta'][i]['vat'] if o.get('meta') else 0
            prior,net=rates.get(rate,(0,0))
            new=prior+amount
            updated=(200*new+100+rate)//(2*(100+rate))
            rates[rate]=(new,updated)
            o['breakdown'].append(dict(gross=amount,rate=rate,net=updated-net,tax=amount-updated+net))
            if not o.get('reversal'):
                total_net+=updated-net
    return total_net
