"""Ntore local restaurant lab. Money in cents, stock in grams or ml."""
import json
from settings import configure, migrate, report
import sqlite3
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone

ROOT = Path(__file__).parent
DB = ROOT / 'ntore.db'
STOCK = {
    'Ντομάτα': [5000, 1200], 'Φέτα': [2000, 1850], 'Ελαιόλαδο': [3000, 3000],
    'Ψωμί': [3000, 900], 'Κοτόπουλο': [6000, 4200], 'Πατάτα': [8000, 1200],
    'Λεμόνι': [1500, 450], 'Σόδα': [6000, 900]
}
MENU = {
    'Χωριάτικη': [900, {'Ντομάτα': 220, 'Φέτα': 90, 'Ελαιόλαδο': 20}],
    'Ντάκος': [750, {'Ψωμί': 110, 'Ντομάτα': 150, 'Φέτα': 60, 'Ελαιόλαδο': 15}],
    'Κοτόπουλο σχάρας': [1450, {'Κοτόπουλο': 250, 'Πατάτα': 180, 'Ελαιόλαδο': 15}],
    'Πατάτες φούρνου': [500, {'Πατάτα': 240, 'Ελαιόλαδο': 20, 'Λεμόνι': 15}],
    'Φέτα λαδορίγανη': [550, {'Φέτα': 140, 'Ελαιόλαδο': 10}],
    'Λεμονάδα': [400, {'Λεμόνι': 90, 'Σόδα': 250}]
}


def init():
    with sqlite3.connect(DB) as db:
        db.execute('create table if not exists snapshots (revision integer primary key, key text unique, request text, data text)')
        seed = dict(stock=STOCK, orders=[], moves=[], revision=0)
        db.execute("insert or ignore into snapshots values (0,'','',?)", (json.dumps(seed),))


def positive(x):
    if type(x) is not int or not 1 <= x <= 10000000:
        raise ValueError('Έλεγξε την ποσότητα και την αξία.')
    return x


def cost(stock, qty):
    amount, value = stock
    if not amount:
        return None
    return (2 * qty * value + amount) // (2 * amount)


def move(state, name, delta, reason, value=None):
    stock = state['stock'][name]
    if stock[0] + delta < 0:
        raise ValueError('Ανεπαρκές απόθεμα • ' + name)
    if delta < 0:
        value = -cost(stock, -delta)
    stock[0] += delta
    stock[1] += value
    state['moves'].append(dict(name=name, qty=delta, value=value, reason=reason,
                               time=datetime.now(timezone.utc).isoformat()))
    return value


def change(s, p):
    action = p['action']
    if action in ('shop', 'ingredient', 'dish'):
        configure(s, p)
        return
    if action == 'settle':
        table = positive(p['table'])
        orders = [o for o in s['orders'] if o['table'] == table and o['status'] != 'closed']
        if not orders or any(o['pending'] for o in orders):
            raise ValueError('Το τραπέζι δεν είναι έτοιμο για κλείσιμο.')
        for o in orders:
            o['status'] = 'closed'
            o['group'] = orders[0]['id']
            o['bill_total'] = sum(item['total'] for item in orders)
        return
    if action in ('waste', 'receive'):
        qty = positive(p['qty'])
        if action == 'receive':
            move(s, p['name'], qty, 'Παραλαβή', positive(p['value']))
        else:
            reason = p['reason'].strip()
            if not reason or len(reason) > 120:
                raise ValueError('Χρειάζεται αιτία φύρας.')
            move(s, p['name'], -qty, 'Φύρα • ' + reason)
        return
    if action == 'send':
        table = positive(p['table'])
        if table > s['shop']['tables'] or not isinstance(p['items'], dict) or not p['items']:
            raise ValueError('Έλεγξε το τραπέζι και την παραγγελία.')
        order = dict(id=len(s['orders']) + 1, table=table, lines=[], total=0,
                     cost=0, status='queue', pending=[], stations=[],
                     created=datetime.now(timezone.utc).isoformat(), note=str(p.get('note', ''))[:150])
        for dish, count in p['items'].items():
            entry = s['catalog'][dish]
            if not entry['active']:
                raise ValueError('Το είδος είναι σε παύση.')
            price, recipe = entry['price'], entry['recipe']
            station = entry['station']
            order['stations'].append(station)
            if station not in order['pending']:
                order['pending'].append(station)
            total = price * positive(count)
            order['total'] += total
            order['lines'].append([dish, count, total])
            for name, qty in recipe.items():
                order['cost'] -= move(s, name, -qty * count, f"Δελτίο #{order['id']}")
        s['orders'].append(order)
        return
    order = s['orders'][positive(p['id']) - 1]
    if (order['status'], action) not in [('queue', 'ready'), ('ready', 'closed')]:
        raise ValueError('Η κατάσταση του δελτίου άλλαξε.')
    if action == 'ready':
        station = p.get('station')
        if station is None and len(order['pending']) == 1:
            station = order['pending'][0]
        if station not in order['pending']:
            raise ValueError('Έλεγξε τον σταθμό.')
        order['pending'].remove(station)
        if order['pending']:
            return
    order['status'] = action


def transact(p=None):
    with sqlite3.connect(DB, timeout=10) as db:
        if p is not None:
            db.execute('begin immediate')
        s = json.loads(db.execute('select data from snapshots order by revision desc limit 1').fetchone()[0])
        migrate(s, MENU)
        if p is not None:
            key = p['key']
            if not isinstance(key, str) or not 1 <= len(key) <= 64:
                raise ValueError('Άκυρο κλειδί.')
            request = json.dumps(p, sort_keys=True)
            prior = db.execute('select request from snapshots where key=?', (key,)).fetchone()
            if prior and prior[0] != request:
                raise ValueError('Διαφορετικό αίτημα με ίδιο κλειδί.')
            if not prior:
                # Independent stations can finish the same ticket concurrently.
                # Explicit station names are checked against the immutable ticket.
                station_update = (p['action'] == 'ready' and isinstance(p.get('station'), str)
                                  and type(p['revision']) is int and 0 <= p['revision'] < s['revision'])
                if s['revision'] != p['revision'] and not station_update:
                    raise ValueError('Αλλαγές από άλλη συσκευή. Έλεγξε και επανάλαβε.')
                change(s, p)
                s['revision'] += 1
                db.execute('insert into snapshots values (?,?,?,?)',
                           (s['revision'], key, request, json.dumps(s)))
    report(s, cost)
    return s


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime='application/json', status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/state':
            self.reply(json.dumps(transact()).encode())
        elif self.path in ('/', '/app.js', '/style.css'):
            name = self.path[1:] or 'index.html'
            mime = {'js':'application/javascript', 'css':'text/css', 'html':'text/html'}
            self.reply((ROOT / name).read_bytes(), mime[name.split('.')[-1]])
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != '/action' or self.headers.get('Content-Type') != 'application/json':
            return self.send_error(400)
        try:
            length = int(self.headers['Content-Length'])
            if not 0 < length <= 65536:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                return self.send_error(400)
            data = transact(payload)
            self.reply(json.dumps(data).encode())
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            message = str(exc) if type(exc) is ValueError else 'Έλεγξε τα στοιχεία.'
            self.reply(json.dumps({'error': message}).encode(), status=409)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=3000)
    args = parser.parse_args()
    init()
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
