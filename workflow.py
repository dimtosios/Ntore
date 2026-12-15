from datetime import datetime
import checks, operations, traceability, outlets, menu_rules
from settings import number,label
from service import active_orders,shift,now


def init(s):
    operations.initialize(s)
    for k in ('pricing','corrections','queue','audit','shifts'):
        s.setdefault(k,[])
    s.setdefault('lineWaste',0)
    s.setdefault('assignments',{})


def dispatch(s,p):
    channel=p.get('channel','hall')
    if channel=='hall':
        return None
    if channel not in ('delivery','pickup'):
        raise ValueError('Άγνωστο κανάλι.')
    data=dict(customer=label(p['customer']),phone=label(p['phone']),promise=datetime.strptime(
        p['promise'],'%Y-%m-%dT%H:%M').isoformat(timespec='minutes'),stage='prep')
    if channel=='delivery':
        data.update(address=label(p['address']),zone=label(p['zone']),x=number(p['x'],0,100),y=number(p['y'],0,100))
    return data


def handle(db,root,s,p,actor,move):
    action=p['action']
    if outlets.manage(db,root,s,p,actor,move):
        return True
    if action=='price_rule':
        menu_rules.set_rule(s,p)
    elif action=='remove_rule':
        s['pricing'].pop(number(p['index'],0,len(s['pricing'])-1))
    elif action=='recall':
        traceability.recall(s,p['uid'],p['reason'],actor)
        for _ in range(len(root['sites'])+1):
            changed=False
            for site in root['sites'].values():
                for uid,lot in site['registry'].items():
                    if lot.get('origin') and not lot['blocked']:
                        source,key=lot['origin']
                        if root['sites'][source]['registry'][key]['blocked']:
                            traceability.recall(site,uid,p['reason'],actor)
                            changed=True
            if not changed:
                break
    elif action in ('cancel_item','pay_item','split_move'):
        checks.split(s,p,actor,move)
    elif action=='reverse':
        checks.reverse(s,p,actor)
    elif action=='drawer':
        sh=shift(s)
        if not sh:
            raise ValueError('Απαιτείται βάρδια.')
        amount=number(p['amount'],1,100000000)
        if p['kind']=='out':
            amount=-amount
        if sh['expected']+amount<0:
            raise ValueError('Ανεπαρκές υπόλοιπο.')
        sh.setdefault('entries',[]).append(dict(amount=amount,reason=label(p['reason']),actor=actor,time=now()))
        sh['expected']+=amount
    elif action=='assign':
        table=number(p['table'],1,s['shop']['tables'])
        s['assignments'][str(table)]=label(p['waiter'])
    elif action=='wait':
        s['queue'].append(dict(id=len(s['queue'])+1,guests=number(p['guests'],1,40),
                               name=label(p['name']),time=now(),status='waiting'))
    elif action=='call':
        row=operations.by_id(s['queue'],p['id'])
        if row['status']!='waiting' or p['status'] not in ('called','cancelled'):
            raise ValueError('Έλεγξε σειρά αναμονής.')
        if p['status']=='called' and next(x for x in s['queue'] if x['status']=='waiting')!=row:
            raise ValueError('Προηγείται άλλη παρέα.')
        row.update(status=p['status'],end=now())
    elif action in ('priority','courier','depart'):
        o=operations.by_id(s['orders'],p['id'])
        if o['status'] not in ('queue','ready'):
            raise ValueError('Κλειστό δελτίο.')
        if action=='priority':
            o['priority']=number(p['priority'],0,99)
        elif o['channel']!='delivery':
            raise ValueError('Δεν πρόκειται για διανομή.')
        elif action=='courier' and o['dispatch']['stage']=='prep':
            o['dispatch']['courier']=label(p['courier'])
        elif action=='depart' and o['status']=='ready' and o['dispatch'].get('courier') and o['dispatch']['stage']=='prep':
            o['dispatch'].update(stage='sent',departed=now())
        else:
            raise ValueError('Έλεγξε ετοιμότητα και ανάθεση.')
    elif action=='discount':
        orders=active_orders(s,number(p['table'],1,s['shop']['tables']))
        if not orders:
            raise ValueError('Κενό τραπέζι.')
        for o in orders:
            checks.price(o,number(p['rate'],0,100),label(p['reason']),'visit' if p.get('scope')=='visit' else 'current')
    else:
        return False
    return True


def values(s,p):
    if p['action']=='purchase':
        return operations.by_id(s['suppliers'],p['supplier'])['balance']
    if p['action']=='discount':
        return sum(o['total'] for o in active_orders(s,p['table']))
    if p['action'] in ('cancel','reverse','cancel_item','pay_item','split_move'):
        o=operations.by_id(s['orders'],p['id'])
        if p['action']=='reverse':
            return 0 if o.get('reversal') else o.get('bill_total',0)
        return o['total'] if o['status'] in ('ready','queue') else 0
    return None


def report(s):
    traceability.trace(s)
    s['reserved']={b['table']:[b['start'],b['guests']] for b in s['bookings']
                   if b['status']=='booked' and menu_rules.reserved(s,b['table'])}
    for o in s['orders']:
        if o.get('dispatch') and o['status']=='ready':
            o['dispatch']['ready']=True
