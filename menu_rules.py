"""Restaurant wall-clock time, gross sales in cents. No external fiscal operations."""
from datetime import datetime
from settings import label,number
from operations import STORES


def local():
    return datetime.now().isoformat(timespec='minutes')


def reserved(s,table):
    stamp=local()
    return next((b for b in s['bookings'] if b['table']==table and b['status']=='booked'
                 and b['start']<=stamp<b['end']),None)


def guard(s,table):
    if reserved(s,table):
        raise ValueError('Τρέχουσα κράτηση • δήλωσε άφιξη ή μη εμφάνιση στην υποδοχή.')


def set_rule(s,p):
    dish=p['dish']
    m=s['catalog'][dish]
    rule=p['rule']
    if rule=='item':
        code=label(p['code'])
        if any(k!=dish and x.get('code')==code for k,x in s['catalog'].items()):
            raise ValueError('Διπλός κωδικός είδους.')
        if p['location'] not in STORES:
            raise ValueError('Άγνωστη αποθήκη.')
        m.update(location=p['location'],code=code,weight=p.get('weight') is True,
                 vat=number(p['vat'],0,100),local=p.get('local') is True)
        return
    row=dict(dish=dish,rule=rule,price=number(p['price'],1,1000000))
    if rule=='combo':
        second=p['second']
        if second==dish or second not in s['catalog']:
            raise ValueError('Χρειάζονται δύο διαφορετικά είδη.')
        row.update(second=second)
    elif rule in ('area','channel','document','customer'):
        row.update(key=label(p['keyValue']))
        if p.get('recipe'):
            recipe=p['recipe']
            if not isinstance(recipe,dict) or not recipe.keys()<=s['stock'].keys():
                raise ValueError('Άγνωστο υλικό.')
            row['recipe']={k:number(v,1,1000000) for k,v in recipe.items()}
    elif rule in ('happy','event'):
        a,b=p['start'],p['end']
        fmt='%H:%M' if rule=='happy' else '%Y-%m-%dT%H:%M'
        if datetime.strptime(a,fmt)>=datetime.strptime(b,fmt):
            raise ValueError('Έλεγξε το διάστημα.')
        row.update(start=a,end=b,weekday=number(p['weekday'],0,6))
    else:
        raise ValueError('Άγνωστη τιμολόγηση.')
    s['pricing'].append(row)


def select(s,items,area,channel,customer,stamp,zone='',document='Λιανική'):
    entries={k:dict(s['catalog'][k]) for k in items}
    for kind in ('area','channel','zone','document','customer','happy','event'):
        for r in s['pricing']:
            k=r['dish']
            if k not in entries or r['rule']!=kind:
                continue
            if kind=='happy':
                if datetime.fromisoformat(stamp).weekday()!=r['weekday'] or not r['start']<=stamp[11:16]<r['end']:
                    continue
            elif kind=='event':
                if not r['start']<=stamp<r['end']:
                    continue
            elif r['key']!={'area':area,'channel':channel,'customer':customer,'zone':zone,'document':document}[kind]:
                continue
            entries[k].update(price=r['price'],recipe=r.get('recipe',entries[k]['recipe']),rule=kind)
    for k,m in entries.items():
        qty=number(items[k],1,10000000)
        m['total']=(m['price']*qty+500)//1000 if m.get('weight') else m['price']*qty
        if not m['total']:
            raise ValueError('Πολύ μικρή ποσότητα.')
    used=set()
    for r in reversed(s['pricing']):
        if r['rule']!='combo':
            continue
        a,b=r['dish'],r['second']
        if not {a,b}<=entries.keys() or used.intersection((a,b)):
            continue
        x,y=entries[a],entries[b]
        if x.get('weight') or y.get('weight') or items[a]!=items[b]:
            continue
        both=x['total']+y['total']
        offer=r['price']*items[a]
        if offer<both:
            x['total']=(x['total']*offer+both//2)//both
            y['total']=offer-x['total']
            used.update([a,b])
    return entries
