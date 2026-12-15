"""Shift, inventory and table operations. Amounts in euro cents."""
from datetime import datetime, timezone
from settings import number, label, shares


def now():
    return datetime.now(timezone.utc).isoformat()


def active_orders(state, table=None):
    return [o for o in state['orders'] if o['status'] in ('queue','ready')
            and (table is None or o['table'] == table)]


def shift(state):
    shifts = state['shifts']
    return shifts[-1] if shifts and not shifts[-1].get('closed') else None


def service(state, p, actor, move, cost):
    action = p['action']
    current = shift(state)
    if action == 'open_shift':
        if current:
            raise ValueError('Υπάρχει ήδη ανοιχτή βάρδια.')
        opening = number(p['opening'], 0, 100000000)
        state['shifts'].append(dict(id=len(state['shifts'])+1, opened=now(), operator=actor,
                                    opening=opening, cash=0, card=0, expected=opening))
    elif action == 'close_shift':
        if not current or active_orders(state) or any(b['status']=='seated' for b in state['bookings']):
            raise ValueError('Έλεγξε τη βάρδια και τα ανοιχτά τραπέζια.')
        counted = number(p['counted'], 0, 1000000000)
        difference = counted-current['expected']
        reason = label(p['reason']) if difference else ''
        current.update(closed=now(), closer=actor, counted=counted, difference=difference, reason=reason)
    elif action in ('fire', 'start'):
        order = state['orders'][number(p['id'], 1, len(state['orders']))-1]
        if order['status'] != 'queue':
            raise ValueError('Το δελτίο δεν είναι σε αναμονή.')
        if action == 'fire':
            if not order.get('held'):
                raise ValueError('Η παρασκευή έχει ήδη ζητηθεί.')
            order.update(held=False, fired=now(), fired_by=actor)
        else:
            station = p['station']
            started = order.setdefault('started', {})
            if order.get('held') or station not in order['pending'] or station in started:
                raise ValueError('Έλεγξε την κατάσταση του σταθμού.')
            started[station] = dict(time=now(), operator=actor)
    elif action == 'move':
        source = number(p['table'], 1, state['shop']['tables'])
        target = number(p['target'], 1, state['shop']['tables'])
        orders = active_orders(state, source)
        if not orders or target == source or active_orders(state, target):
            raise ValueError('Επίλεξε άλλο, ελεύθερο τραπέζι.')
        if orders[0].get('guests',1) > state['floor'][str(target)]['seats']:
            raise ValueError('Δεν επαρκούν οι θέσεις στο τραπέζι προορισμού.')
        import menu_rules
        menu_rules.guard(state,target)
        for order in orders:
            order['table'] = target
    elif action == 'cancel':
        order = state['orders'][number(p['id'], 1, len(state['orders']))-1]
        if order['status'] not in ('queue','ready'):
            raise ValueError('Το δελτίο έχει κλείσει.')
        reason = label(p['reason'])
        if p['mode'] == 'restore':
            if order.get('started') or set(order['stations']) != set(order['pending']):
                raise ValueError('Για έτοιμα είδη χρειάζεται καταχώριση φύρας.')
            original = [m for m in state['moves'] if m['reason'] == f"Δελτίο #{order['id']}"]
            if order.get('usage'):
                original=[dict(m,qty=-m['qty'],value=-m['value']) for row in order['usage'] for m in row]
            if not original or sum(-m['value'] for m in original) != order['cost']:
                raise ValueError('Δεν συμφωνεί η αρχική ανάλωση.')
            for m in original:
                move(state, m['name'], -m['qty'], f"Ακύρωση #{order['id']} • {reason}", -m['value'], restore=m.get('parts'),location=m.get('location','Κουζίνα'))
        elif p['mode'] == 'waste':
            if order.get('held'):
                raise ValueError('Το δελτίο είναι σε αναμονή. Επίλεξε επιστροφή υλικών.')
            order['discarded'] = order['cost']
        else:
            raise ValueError('Έλεγξε τον τρόπο ακύρωσης.')
        order.update(status='cancelled', pending=[], reason=reason, cancelled_by=actor, cancelled=now())
    elif action == 'count':
        name = p['name']
        location = p.get('warehouse','Κουζίνα')
        stock = state['stock'][name]
        if location!='Κουζίνα':
            stock = state['stores'][location].get(name,[0,0])
        uid = p.get('uid') or None
        actual = stock[0]
        if uid:
            actual = sum(x['qty'] for x in state['lots'] if x['uid']==uid and x['name']==name and x['location']==location)
            if not actual:
                raise ValueError('Έλεγξε παρτίδα και χώρο.')
        delta = number(p['quantity'], 0, 10000000) - actual
        if delta:
            value = cost(stock, delta) if delta > 0 else None
            if delta > 0 and value is None:
                value = number(p['value'], 1, 100000000)
            if delta>0 and uid:
                raise ValueError('Καταχώρισε πλεόνασμα με νέα τεκμηριωμένη παρτίδα.')
            lot = expiry = ''
            if delta>0:
                from datetime import date
                lot = label(p.get('lot',''))
                expiry = date.fromisoformat(p.get('expiry','')).isoformat()
                if expiry < date.today().isoformat():
                    raise ValueError('Ληγμένη παρτίδα.')
            move(state,name,delta,'Απογραφή • '+label(p['reason']),value,location=location,uid=uid,lot=lot,expiry=expiry)
    elif action == 'settle':
        table = number(p['table'],1,100000000)
        orders = active_orders(state, table)
        for o in orders:
            if o.get('channel')=='delivery' and o['dispatch']['stage']!='sent':
                raise ValueError('Προηγείται ανάθεση και αποστολή.')
            if o.get('dispatch'):
                o['dispatch']['stage']='delivered'
        if not orders or any(o['pending'] for o in orders):
            raise ValueError('Το τραπέζι δεν είναι έτοιμο για κλείσιμο.')
        total = sum(o['total'] for o in orders)
        if 'methods' in p:
            amounts = shares(total, orders[0].get('guests',1))
            methods = p['methods']
            if ('cash' in p or not isinstance(methods, list) or len(methods) != len(amounts)
                    or any(m not in ('cash','card') for m in methods)):
                raise ValueError('Έλεγξε τον τρόπο πληρωμής κάθε ατόμου.')
            orders[0]['payments'] = [list(pair) for pair in zip(amounts,methods)]
            cash = sum(v for v,m in orders[0]['payments'] if m == 'cash')
        else:
            cash = number(p.get('cash', total), 0, total)
        if current:
            current['cash'] += cash
            current['expected'] += cash
            current['card'] += total-cash
        for o in orders:
            o.update(status='closed', group=orders[0]['id'], bill_total=total,
                     closed=now(), cashier=actor, shift=current['id'] if current else None)
        orders[0].update(cash=cash, card=total-cash)
    else:
        return False
    return True
