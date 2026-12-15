"""Ntore local restaurant lab. Money in cents, stock in grams or ml."""
import json
import hashlib
from http.cookies import SimpleCookie
import access
import service
import operations
import workflow, checks, menu_rules, outlets
from settings import configure, migrate, report, number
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
        access.init(db)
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


def move(state, name, delta, reason, value=None, *, location=operations.MAIN,
         source=None, lot='', expiry='', restore=None, expired_ok=False, uid=None, inputs=None):
    stock = state['stock'][name]
    if location != operations.MAIN:
        stock = state['stores'][location].setdefault(name,[0,0])
    if stock[0] + delta < 0:
        raise ValueError('Ανεπαρκές απόθεμα • ' + name)
    if delta < 0:
        value = -cost(stock, -delta)
    if restore:
        if sum(part['qty'] for part in restore) != delta:
            raise ValueError('Ασυμφωνία παρτίδας.')
        state['lots'].extend(dict(part,location=location) for part in restore)
        parts = []
    else:
        parts = operations.adjust_lots(state,name,delta,location,source,lot,expiry,
                                       expired_ok or reason.startswith(('Φύρα','Απογραφή')),uid,inputs or [])
    stock[0] += delta
    stock[1] += value
    state['moves'].append(dict(parts=parts, location=location, name=name, qty=delta, value=value, reason=reason,
                               time=datetime.now(timezone.utc).isoformat()))
    return value


def change(s, p):
    action = p['action']
    if action in ('shop', 'ingredient', 'dish', 'zone'):
        configure(s, p)
        return
    if action in ('waste', 'receive'):
        qty = positive(p['qty'])
        if action == 'receive':
            expiry = operations.day(p['expiry']) if p.get('expiry') else ''
            lot = operations.label(p['lot']) if p.get('lot') else ''
            move(s,p['name'],qty,'Παραλαβή',positive(p['value']),location=p.get('warehouse',operations.MAIN),lot=lot,expiry=expiry)
        else:
            reason = p['reason'].strip()
            if not reason or len(reason) > 120:
                raise ValueError('Χρειάζεται αιτία φύρας.')
            move(s, p['name'], -qty, 'Φύρα • ' + reason, uid=p.get('uid') or None, location=p.get('warehouse',operations.MAIN))
        return
    if action == 'send':
        dispatch=workflow.dispatch(s,p)
        channel=p.get('channel','hall')
        table=100000+len(s['orders'])+1 if dispatch else positive(p['table'])
        if (not dispatch and table > s['shop']['tables']) or not isinstance(p['items'], dict) or not p['items']:
            raise ValueError('Έλεγξε το τραπέζι και την παραγγελία.')
        seat = dict(seats=1,area=channel) if dispatch else s['floor'][str(table)]
        existing = service.active_orders(s, table)
        guests = existing[0].get('guests', 1) if existing else number(p.get('guests', 1), 1, seat['seats'])
        reservation = operations.seated(s,table)
        if reservation:
            guests = reservation['guests']
        if not existing and not reservation and not dispatch:
            menu_rules.guard(s,table)
        document=p.get('document') or (existing[0].get('document','Λιανική') if existing else 'Λιανική')
        if document not in ('Λιανική','Τιμολόγιο') or existing and existing[0].get('document','Λιανική')!=document:
            raise ValueError('Διαφορετικός τύπος λογαριασμού στο ίδιο τραπέζι.')
        entries=menu_rules.select(s,p['items'],seat['area'],channel,p.get('customer',''),menu_rules.local(),dispatch.get('zone','') if dispatch else '',document)
        order = dict(document=document,usage=[],meta=[],channel=channel,priority={'delivery':2,'pickup':1,'hall':0}[channel],guests=guests, prep=[], started={}, finished={}, held=p.get('hold') is True,
                     id=len(s['orders']) + 1, table=table, lines=[], total=0,
                     cost=0, status='queue', pending=[], stations=[],
                     created=datetime.now(timezone.utc).isoformat(), note=str(p.get('note', ''))[:150])
        for dish, count in p['items'].items():
            entry=entries[dish]
            if not entry['active']:
                raise ValueError('Το είδος είναι σε παύση.')
            price, recipe = entry['price'], entry['recipe']
            station = entry['station']
            order['stations'].append(station)
            order['prep'].append(entry.get('prep', s['shop']['minutes']))
            if station not in order['pending']:
                order['pending'].append(station)
            total=entry['total']
            info=p.get('meta',{}).get(dish,{})
            order['meta'].append(dict(seat=number(info.get('seat',0),0,guests),instruction=str(info.get('instruction',''))[:100],
                                      vat=entry.get('vat',0),weight=entry.get('weight',False),rule=entry.get('rule','base')))
            order['total'] += total
            order['lines'].append([dish, count, total])
            uses=[]
            location=entry.get('location',operations.MAIN)
            for name, qty in recipe.items():
                amount=qty*count
                if entry.get('weight'):
                    if amount%1000:
                        raise ValueError('Η ποσότητα δεν αντιστοιχεί σε ακέραιες μονάδες υλικού.')
                    amount//=1000
                value=-move(s,name,-amount,f"Δελτίο #{order['id']}",location=location)
                uses.append(dict(name=name,qty=amount,value=value,location=location,parts=s['moves'][-1]['parts']))
                order['cost']+=value
            order['usage'].append(uses)
        if dispatch:
            order['dispatch']=dispatch
        if p.get('due'):
            order['due']=datetime.strptime(p['due'],'%Y-%m-%dT%H:%M').isoformat(timespec='minutes')
        if existing and existing[-1].get('scope')=='visit':
            checks.price(order,existing[-1]['rate'],existing[-1]['discountReason'],'visit')
        if 'expected' in p and order['total']!=p['expected']:
            raise ValueError('Η τιμή άλλαξε. Έλεγξε το σύνολο.')
        if 'expectedLines' in p and order['lines']!=p['expectedLines']:
            raise ValueError('Οι τιμές άλλαξαν. Έλεγξε τον κατάλογο.')
        s['orders'].append(order)
        return
    order = s['orders'][positive(p['id']) - 1]
    if (order['status'], action) not in [('queue', 'ready'), ('ready', 'closed')]:
        raise ValueError('Η κατάσταση του δελτίου άλλαξε.')
    if order.get('held'):
        raise ValueError('Το δελτίο περιμένει εντολή παρασκευής.')
    if action == 'ready':
        station = p.get('station')
        if station is None and len(order['pending']) == 1:
            station = order['pending'][0]
        if station not in order['pending']:
            raise ValueError('Έλεγξε τον σταθμό.')
        order.setdefault('finished', {})[station] = service.now()
        order['pending'].remove(station)
        if order['pending']:
            return
    order['status'] = action


def independent_order(db, p, revision):
    """Allow other tables to progress while a waiter is building a ticket."""
    start = p['revision']
    if p['action'] != 'send' or type(start) is not int or not 0 <= start < revision:
        return False
    changes = db.execute('select action,detail from events where revision>?', (start,))
    seen = 0
    for action, detail in changes:
        seen += 1
        if action in ('ready','staff'):
            continue
        if action in ('send','move','settle'):
            fields = json.loads(detail)
            if p['table'] not in (fields.get('table'), fields.get('target')):
                continue
        return False
    return seen == revision-start


def transact(p=None, *, token=None, quote=False):
    """Direct calls are for local tests. HTTP always passes a token, including when empty."""
    with sqlite3.connect(DB, timeout=10) as db:
        db.execute('begin immediate' if p is not None else 'begin')
        actor, role = ('local', 'owner') if token is None else access.authorize(
            db, token, p['action'] if p is not None else None)
        row = db.execute('select data from current_state where id=1').fetchone()
        if not row:
            row = db.execute('select data from snapshots order by revision desc limit 1').fetchone()
        root = json.loads(row[0])
        if 'sites' not in root:
            root=dict(sites={'1':root},rights={},revision=root['revision'])
        keysite,allowed=outlets.select(db,root,actor,role,token,p)
        s=root['sites'][keysite]
        s['revision']=root['revision']
        migrate(s,MENU)
        workflow.init(s)
        s.setdefault('shifts', [])
        s.setdefault('floor', {str(n):dict(area='Σάλα', seats=4) for n in range(1, s['shop']['tables']+1)})
        if quote:
            if p.get('action')!='send' or p.get('site')!=keysite:
                raise ValueError('Έλεγξε το κατάστημα.')
            change(s,p)
            order=s['orders'][-1]
            return dict(lines=order['lines'],total=order['total'],revision=s['revision'])
        if p is not None:
            action = p['action']
            key = p['key']
            if not isinstance(key, str) or not 1 <= len(key) <= 64:
                raise ValueError('Άκυρο κλειδί.')
            if 'operator' in p and actor != p['operator']:
                raise ValueError('Άλλαξε ο χειριστής. Ανανέωσε τη σελίδα.')
            # Passwords are protected only by the salted staff hash.
            request = json.dumps({k:v for k,v in p.items() if k != 'password'}, sort_keys=True)
            fingerprint = hashlib.sha256(request.encode()).hexdigest()
            prior = db.execute('select fingerprint,actor from events where key=?', (key,)).fetchone()
            old = db.execute('select request from snapshots where key=?', (key,)).fetchone()
            if prior and action == 'staff':
                raise ValueError('Το αίτημα πρόσβασης έχει ήδη καταχωριστεί.')
            if (prior and prior != (fingerprint,actor)) or (old and old[0] != request):
                raise ValueError('Διαφορετικό αίτημα με ίδιο κλειδί.')
            if not prior and not old:
                station_update = (action in ('ready','start') and isinstance(p.get('station'), str)
                                  and type(p['revision']) is int and 0 <= p['revision'] < s['revision'])
                if s['revision'] != p['revision'] and not station_update and not independent_order(db, p, s['revision']):
                    raise ValueError('Αλλαγές από άλλη συσκευή. Έλεγξε και επανάλαβε.')
                if token is not None and action in ('send','settle') and not service.shift(s):
                    raise ValueError('Άνοιξε πρώτα βάρδια στο ταμείο.')
                before=workflow.values(s,p)
                if action == 'staff':
                    if p['role'] == 'owner':
                        raise ValueError('Μη διαθέσιμος ρόλος.')
                    access.staff(db, p['login'], p['role'], p.get('password'), p['enabled'])
                elif workflow.handle(db,root,s,p,actor,move):
                    pass
                elif not operations.handle(s,p,actor,move) and not service.service(s, p, actor, move, cost):
                    change(s, p)
                    if action == 'send':
                        s['orders'][-1]['operator'] = actor
                if action in ('move','settle'):
                    b = operations.seated(s,p['table'])
                    if action=='move':
                        if operations.seated(s,p['target']):
                            raise ValueError('Υπάρχει παρέα στο τραπέζι προορισμού.')
                        if b:
                            if any(t['table']==p['target'] and t['status']=='booked' and
                                   t['start']<b['end'] and t['end']>b['start'] for t in s['bookings']):
                                raise ValueError('Υπάρχει κράτηση στον προορισμό.')
                            b['table'] = p['target']
                    elif b:
                        b['status'] = 'completed'
                if before is not None:
                    s['audit'].append(dict(time=service.now(),actor=actor,action=action,before=before,
                        after=workflow.values(s,p),ref=p.get('ref',p.get('id',p.get('table'))),reason=p.get('reason',p.get('kind',''))))
                operations.check_tables(s)
                s['revision'] += 1
                detail = {k:p[k] for k in ('login','role','enabled','table','target','id','reason','name',
                                            'area','first','last','seats','guests','hold','mode','station','cash','quantity','qty','value') if k in p}
                root['revision']=s['revision']
                detail.update(site=keysite,device=str(p.get('device',''))[:40])
                db.execute('insert into events values (?,?,?,?,?,?,?)',
                           (s['revision'], key, fingerprint, actor, action, service.now(),
                            json.dumps(detail, ensure_ascii=False)))
                db.execute('insert or replace into current_state values (1,?)', (json.dumps(root),))
        s['shiftOpen'] = bool(service.shift(s))
        outlets.project(root,keysite,allowed,role,s)
        workflow.report(s)
        report(s, cost)
        if token is not None:
            access.project(db, s, actor, role)
        return s


class Handler(BaseHTTPRequestHandler):
    cookie_name = "ntore"

    def reply(self, body, mime='application/json', status=200, cookie=None):
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        if cookie is not None:
            flags = '; Secure' if getattr(self.server, 'secure', False) else ''
            life = 43200 if cookie else 0
            self.send_header('Set-Cookie', f'{self.cookie_name}={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age={life}{flags}')
        self.end_headers()
        self.wfile.write(body)

    def token(self):
        item = SimpleCookie(self.headers.get('Cookie','')).get(self.cookie_name)
        return item.value if item else ''

    def do_GET(self):
        if self.path == '/state':
            try:
                self.reply(json.dumps(transact(token=self.token())).encode())
            except PermissionError:
                self.reply(b'{}', status=401)
        elif self.path in ('/', '/app.js', '/operations.js','/suite.js','/reports.js', '/style.css', '/manifest.webmanifest','/icon.svg','/sw.js'):
            name = self.path[1:] or 'index.html'
            mime = {'js':'application/javascript', 'css':'text/css', 'html':'text/html',
                    'webmanifest':'application/manifest+json','svg':'image/svg+xml'}
            self.reply((ROOT / name).read_bytes(), mime[name.split('.')[-1]])
        else:
            self.send_error(404)

    def authenticate(self, payload):
        return access.login(DB, payload['login'], payload['password'])

    def do_POST(self):
        if self.path not in ('/action','/login','/logout','/quote') or self.headers.get('Content-Type') != 'application/json':
            return self.send_error(400)
        try:
            length = int(self.headers['Content-Length'])
            if not 0 < length <= 65536:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                return self.send_error(400)
            if self.path == '/login':
                token = self.authenticate(payload)
                return self.reply(b'{}', cookie=token)
            if self.path == '/logout':
                with sqlite3.connect(DB) as db:
                    db.execute('delete from sessions where token=?',(access.token_id(self.token()),))
                return self.reply(b'{}', cookie='')
            if self.path=='/quote':
                if payload.get('action')!='send':
                    raise ValueError('Άκυρη προεπισκόπηση.')
                return self.reply(json.dumps(transact(payload,token=self.token(),quote=True)).encode())
            if not isinstance(payload.get('operator'), str):
                raise ValueError('Χρειάζεται ανανέωση της εφαρμογής.')
            data = transact(payload, token=self.token())
            self.reply(json.dumps(data).encode())
        except PermissionError:
            self.reply(b'{}', status=401)
        except (OverflowError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            message = str(exc) if type(exc) is ValueError else 'Έλεγξε τα στοιχεία.'
            self.reply(json.dumps({'error': message}).encode(), status=409)


if __name__ == '__main__':
    import argparse
    import getpass
    import ssl

    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=3000)
    parser.add_argument('--owner', help='Create first local owner and exit')
    parser.add_argument('--cert')
    parser.add_argument('--key')
    args = parser.parse_args()
    init()
    if args.owner:
        with sqlite3.connect(DB) as db:
            db.execute('begin immediate')
            if db.execute("select 1 from staff where role='owner'").fetchone():
                parser.error('Υπάρχει ήδη ιδιοκτήτης.')
            password = getpass.getpass('Κωδικός ιδιοκτήτη (10+ χαρακτήρες): ')
            if password != getpass.getpass('Επανάληψη: '):
                parser.error('Οι κωδικοί διαφέρουν.')
            access.staff(db, args.owner, 'owner', password)
        raise SystemExit
    if args.host not in ('127.0.0.1','localhost') and not (args.cert and args.key):
        parser.error('Για σύνδεση PDA μέσω δικτύου χρειάζονται --cert και --key.')
    http = ThreadingHTTPServer((args.host, args.port), Handler)
    if args.cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)
        http.socket = context.wrap_socket(http.socket, server_side=True)
        http.secure = True
    http.serve_forever()
