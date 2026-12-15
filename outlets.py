"""One atomic snapshot per chain. A session can only project an authorized site."""
import copy
from settings import label, number
import operations
import access
import service


def select(db,root,actor,role,token,p):
    sites=root['sites']
    rights=root['rights']
    allowed=list(sites) if role=='owner' else rights.get(actor,['1'])
    session=access.token_id(token or '')
    row=db.execute('select site from selections where token=?',(session,)).fetchone()
    key=row[0] if row and row[0] in allowed else allowed[0]
    if p and p.get('site',key)!=key and p['action']!='switch':
        raise ValueError('Άλλαξε το κατάστημα.')
    if p and p['action']=='switch':
        key=p['dest']
        if key not in allowed:
            raise ValueError('Χωρίς πρόσβαση στο κατάστημα.')
        db.execute('insert or replace into selections values (?,?)',(session,key))
    return key,allowed


def manage(db,root,s,p,actor,move):
    sites=root['sites']
    action=p['action']
    if action=='switch':
        pass
    elif action=='branch':
        title=label(p['title'])
        if any(x['shop']['title']==title for x in sites.values()):
            raise ValueError('Υπάρχει σημείο με αυτό το όνομα.')
        other=copy.deepcopy({k:s[k] for k in ('shop','floor','catalog','units','minimum','formulas','perishable','pricing')})
        other.update(company=label(p['company']),stock={n:[0,0] for n in s['stock']},
                     orders=[],moves=[],shifts=[],revision=0)
        other['shop']['title']=title
        operations.initialize(other)
        sites[str(len(sites)+1)]=other
    elif action=='grant':
        user=p['login']
        row=db.execute('select role from staff where login=?',(user,)).fetchone()
        choices=p['sites']
        if not row or row[0]=='owner' or not isinstance(choices,list) or not choices or not set(choices)<=sites.keys():
            raise ValueError('Έλεγξε χρήστη και σημεία.')
        root['rights'][user]=list(dict.fromkeys(choices))
        db.execute('delete from sessions where login=?',(user,))
    elif action=='bulk':
        keys=p['sites']
        if not keys or not isinstance(keys,list):
            raise ValueError('Διάλεξε σημεία.')
        for key in keys:
            dest=sites[key]
            dish=dest['catalog'][p['dish']]
            if not dish.get('local'):
                dish.update(price=number(p['price'],1,1000000),active=p['active'] is True)
    elif action=='reward':
        zone=label(p['zone'])
        for site in sites.values():
            if p['dish'] in site['catalog']:
                site['pricing'].append(dict(rule='zone',key=zone,dish=p['dish'],price=number(p['price'],1,1000000)))
    elif action=='ship':
        target=sites[p['dest']]
        name=p['name']
        if s is target or target['units'][name]!=s['units'][name]:
            raise ValueError('Έλεγξε προορισμό και μονάδες.')
        qty=number(p['qty'],1,10000000)
        ref='Διακίνηση '+str(root['revision']+1)+' · '+s['shop']['title']+' → '+target['shop']['title']
        value=-move(s,name,-qty,ref)
        remaining=qty
        for part in s['moves'][-1]['parts']:
            v=(value*part['qty']+remaining//2)//remaining
            move(target,name,part['qty'],ref,v,lot=part['lot'],expiry=part['expiry'])
            remote=target['registry'][target['lots'][-1]['uid']]
            remote.update(origin=[next(k for k,v in sites.items() if v is s),part['uid']])
            remaining-=part['qty']
            value-=v
    else:
        return False
    return True


def summary(site):
    closed=[o for o in site['orders'] if o['status']=='closed' and not o.get('reversal')]
    def docs(k):
        return sum(d['net'] for d in site['documents'] if d['kind']==k)
    waste=sum(o.get('discarded',0) for o in site['orders'])+site.get('lineWaste',0)
    waste-=sum(m['value'] for m in site['moves'] if m['reason'].startswith('Φύρα'))
    zones={}
    for o in closed:
        zone=o.get('dispatch',{}).get('zone','Σάλα')
        zones[zone]=zones.get(zone,0)+o['total']
    return dict(company=site.get('company','Ντορέ'),sales=sum(o['total'] for o in closed),
                purchases=docs('INV'),returns=docs('RETURN'),waste=waste,zones=zones)


def project(root,key,allowed,role,s):
    if role=='owner':
        allowed=list(root['sites'])
    s['site']=key
    s['locations']={k:root['sites'][k]['shop']['title'] for k in allowed}
    if role=='owner':
        s['rights']=root['rights']
        s['network']={k:summary(v) for k,v in root['sites'].items()}
    if role=='supervisor':
        s['network']={k:summary(root['sites'][k]) for k in allowed}
