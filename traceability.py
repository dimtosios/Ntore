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


def recall(sites,site,uid,reason,actor):
    """Traverse each dependent lot once, including repeat journeys and production."""
    from collections import defaultdict
    reason=label(reason)
    if site['registry'][uid]['blocked']:
        raise ValueError('Ήδη δεσμευμένη παρτίδα.')
    children=defaultdict(list)
    for key,s in sites.items():
        for code,r in s['registry'].items():
            if r.get('origin'):
                children[tuple(r['origin'])].append((key,code))
            for part in r['inputs']:
                children[(key,part['uid'])].append((key,code))
    pending=[(next(k for k,v in sites.items() if v is site),uid)]
    visited=set()
    while pending:
        node=pending.pop()
        if node in visited:
            continue
        visited.add(node)
        key,code=node
        entry=sites[key]['registry'][code]
        if not entry['blocked']:
            entry.update(blocked=True,reason=reason,actor=actor)
        pending.extend(children[node])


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
