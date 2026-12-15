"""Lot identity survives transfers, transformations and ticket restoration."""
from datetime import date
from settings import label


def init(s):
    registry = s.setdefault('registry', {})
    s.setdefault('perishable', [])
    for entry in s['lots']:
        if 'uid' not in entry:
            register(s,entry,[])


def register(s, entry, inputs):
    registry = s['registry']
    uid = str(len(registry)+1)
    entry['uid'] = uid
    registry[uid] = dict(entry, inputs=inputs, blocked=False)


def inbound(s,name,qty,location,source,lot,expiry,inputs):
    if name in s['perishable'] and not (lot and expiry):
        raise ValueError('Για ευπαθή υλικά απαιτούνται παρτίδα και λήξη.')
    entry = dict(name=name, qty=qty, location=location, source=source or 0, lot=lot, expiry=expiry)
    register(s,entry,inputs)
    s['lots'].append(entry)


def usable(s,x):
    return not s['registry'][x['uid']]['blocked'] and (
        x['expiry'] >= date.today().isoformat() if x['expiry'] else x['name'] not in s['perishable'])


def recall(s,uid,reason,actor):
    reason = label(reason)
    affected = {uid}
    if s['registry'][uid]['blocked']:
        raise ValueError('Ήδη δεσμευμένη παρτίδα.')
    # New production can only consume earlier lots. Registry follows creation order.
    for key,entry in s['registry'].items():
        if key in affected or any(x['uid'] in affected for x in entry['inputs']):
            affected.add(key)
            entry.update(blocked=True,reason=reason,actor=actor)


def trace(s):
    for entry in s['registry'].values():
        entry['tickets'] = []
    for order in s['orders']:
        if order.get('status') in ('cancelled','moved') and 'discarded' not in order:
            continue
        for line in order.get('usage',[]):
            for m in line:
                for part in m['parts']:
                    tickets=s['registry'][part['uid']]['tickets']
                    if order['id'] not in tickets:
                        tickets.append(order['id'])
