"""Shift, inventory and table operations. Amounts in euro cents."""
from datetime import datetime, timezone
from settings import number, label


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
        if not current or active_orders(state):
            raise ValueError('Έλεγξε τη βάρδια και τα ανοιχτά τραπέζια.')
        counted = number(p['counted'], 0, 1000000000)
        difference = counted-current['expected']
        reason = label(p['reason']) if difference else ''
        current.update(closed=now(), closer=actor, counted=counted, difference=difference, reason=reason)
    elif action == 'move':
        source = number(p['table'], 1, state['shop']['tables'])
        target = number(p['target'], 1, state['shop']['tables'])
        orders = active_orders(state, source)
        if not orders or target == source or active_orders(state, target):
            raise ValueError('Επίλεξε άλλο, ελεύθερο τραπέζι.')
        for order in orders:
            order['table'] = target
    elif action == 'cancel':
        order = state['orders'][number(p['id'], 1, len(state['orders']))-1]
        if order['status'] not in ('queue','ready'):
            raise ValueError('Το δελτίο έχει κλείσει.')
        reason = label(p['reason'])
        if p['mode'] == 'restore':
            if set(order['stations']) != set(order['pending']):
                raise ValueError('Για έτοιμα είδη χρειάζεται καταχώριση φύρας.')
            original = [m for m in state['moves'] if m['reason'] == f"Δελτίο #{order['id']}"]
            if not original or sum(-m['value'] for m in original) != order['cost']:
                raise ValueError('Δεν συμφωνεί η αρχική ανάλωση.')
            for m in original:
                move(state, m['name'], -m['qty'], f"Ακύρωση #{order['id']} • {reason}", -m['value'])
        elif p['mode'] == 'waste':
            order['discarded'] = order['cost']
        else:
            raise ValueError('Έλεγξε τον τρόπο ακύρωσης.')
        order.update(status='cancelled', pending=[], reason=reason, cancelled_by=actor, cancelled=now())
    elif action == 'count':
        name = p['name']
        stock = state['stock'][name]
        delta = number(p['quantity'], 0, 10000000) - stock[0]
        if delta:
            value = cost(stock, delta) if delta > 0 else None
            if delta > 0 and value is None:
                value = number(p['value'], 1, 100000000)
            move(state, name, delta, 'Απογραφή • '+label(p['reason']), value)
    elif action == 'settle':
        table = number(p['table'], 1, state['shop']['tables'])
        orders = active_orders(state, table)
        if not orders or any(o['pending'] for o in orders):
            raise ValueError('Το τραπέζι δεν είναι έτοιμο για κλείσιμο.')
        total = sum(o['total'] for o in orders)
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
