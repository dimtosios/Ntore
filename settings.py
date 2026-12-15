"""Store settings are versioned with the restaurant state."""
import re
from math import ceil


def label(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 60:
        raise ValueError('Χρειάζεται ονομασία έως 60 χαρακτήρες.')
    if value.strip() in ('__proto__', 'constructor', 'prototype'):
        raise ValueError('Διάλεξε διαφορετική ονομασία.')
    return value.strip()


def number(value, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'Επίτρεπτες τιμές από {lower} έως {upper}.')
    return value


def migrate(s, menu):
    if 'shop' in s:
        return
    s['shop'] = dict(title='Ντορέ', tables=12, target=30, color='#176052', minutes=15)
    s['units'] = {k: 'ml' if k in ('Σόδα', 'Ελαιόλαδο') else 'g' for k in s['stock']}
    s['minimum'] = {k: 500 for k in s['stock']}
    s['catalog'] = {}
    for name, (price, recipe) in menu.items():
        bar = name == 'Λεμονάδα'
        s['catalog'][name] = dict(price=price, recipe=recipe, active=True,
                                  station='Μπαρ' if bar else 'Κουζίνα',
                                  category='Ποτά' if bar else 'Φαγητό')
    for order in s['orders']:
        order['stations'] = ['Κουζίνα'] * len(order['lines'])
        order['pending'] = ['Κουζίνα'] if order['status'] == 'queue' else []


def configure(s, p):
    action = p['action']
    if action == 'zone':
        first = number(p['first'], 1, s['shop']['tables'])
        last = number(p['last'], first, s['shop']['tables'])
        seats = number(p['seats'], 1, 40)
        area = label(p['area'])
        if any(first <= o['table'] <= last and o['status'] in ('queue','ready') for o in s['orders']):
            raise ValueError('Η ζώνη περιέχει ανοιχτό τραπέζι.')
        for table in range(first, last+1):
            s['floor'][str(table)] = dict(area=area, seats=seats)
        return
    if action == 'shop':
        tables = number(p['tables'], 1, 200)
        if any(o['table'] > tables and o['status'] in ('queue', 'ready') for o in s['orders']):
            raise ValueError('Υπάρχουν ανοικτά τραπέζια εκτός της νέας αρίθμησης.')
        if not re.fullmatch('#[0-9a-fA-F]{6}', p['color']):
            raise ValueError('Μη έγκυρο χρώμα.')
        s['floor'] = {str(n):s['floor'].get(str(n), dict(area='Σάλα', seats=4))
                      for n in range(1, tables+1)}
        s['shop'] = dict(title=label(p['title']), tables=tables, color=p['color'],
                         target=number(p['target'], 1, 100), minutes=number(p['minutes'], 1, 240))
        return
    name = label(p['name'])
    if action == 'ingredient':
        if p['unit'] not in ('g', 'ml', 'τεμ.') or s['units'].get(name, p['unit']) != p['unit']:
            raise ValueError('Η μονάδα υπάρχοντος υλικού παραμένει σταθερή.')
        s['stock'].setdefault(name, [0, 0])
        s['units'][name] = p['unit']
        if 'perishable' in p:
            if p['perishable'] and name not in s['perishable']:
                s['perishable'].append(name)
            elif not p['perishable'] and name in s['perishable']:
                s['perishable'].remove(name)
        s['minimum'][name] = number(p['minimum'], 0, 10000000)
        return
    recipe = p['recipe']
    if not isinstance(recipe, dict) or not recipe or not recipe.keys() <= s['stock'].keys():
        raise ValueError('Η συνταγή χρειάζεται γνωστά υλικά.')
    for qty in recipe.values():
        number(qty, 1, 1000000)
    if type(p['active']) is not bool:
        raise ValueError('Έλεγξε τη διαθεσιμότητα.')
    s['catalog'].setdefault(name,{}).update(price=number(p['price'], 1, 1000000), recipe=recipe,
                              prep=number(p.get('prep', s['shop']['minutes']), 1, 240),
                              active=p['active'], category=label(p['category']), station=label(p['station']))


def shares(total, guests):
    amount, remainder = divmod(total, guests)
    return [amount + int(i < remainder) for i in range(guests)]


def report(s, cost):
    from operations import availability
    from checks import sales_breakdown
    usable = {k:availability(s,k) for k in ['Κουζίνα',*s['stores']]}
    s['seated'] = {b['table']:b['guests'] for b in s['bookings'] if b['status']=='seated'}
    s['menu'] = {}
    for name, dish in s['catalog'].items():
        recipe = dish['recipe']
        loc=dish.get('location','Κουζίνα')
        store=s['stock'] if loc=='Κουζίνα' else s['stores'][loc]
        available=min(usable[loc][k]*(1000 if dish.get('weight') else 1)//q for k,q in recipe.items())
        parts = [cost(store.get(k,[0,0]),q) for k, q in recipe.items()]
        estimate = None if None in parts else sum(parts)
        price = dish['price']
        factor=100+dish.get('vat',0)
        s['menu'][name] = dict(**dish, hasVariants=any(r['dish']==name and r.get('recipe') for r in s['pricing']),cost=estimate, available=available,
                               suggested=None if estimate is None else ceil(factor * estimate / s['shop']['target']),
                               percent=None if estimate is None else round(factor * estimate / price, 1))
    s['waste'] = -sum(m['value'] for m in s['moves'] if m['reason'].startswith('Φύρα'))
    s['waste'] += s.get('lineWaste',0)+sum(o.get('discarded', 0) for o in s['orders'])
    closed = [o for o in s['orders'] if o['status'] == 'closed']
    s['sales'] = sum(o['total'] for o in closed if not o.get('reversal'))
    s['netSales']=sales_breakdown(closed)
    s['used'] = sum(o['cost'] for o in closed)
    s['bills'] = {}
    for o in s['orders']:
        if o['status'] in ('queue', 'ready'):
            bill = s['bills'].setdefault(o['table'], dict(total=0, ready=True))
            bill['total'] += o['total']
            bill['ready'] &= o['status'] == 'ready'
    s['splits'] = {}
    for o in s['orders']:
        if o['status'] in ('queue','ready') and o['table'] not in s['splits']:
            s['splits'][o['table']] = shares(s['bills'][o['table']]['total'], o.get('guests', 1))
    del s['catalog']
