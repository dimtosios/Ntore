"""Local operators and revocable, time-limited sessions."""
import hashlib
import hmac
import secrets
import sqlite3
import time

ROLES = {
    'owner': ('Ιδιοκτήτης', [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
              'zone fire start send ready settle receive waste shop ingredient dish open_shift close_shift move cancel count staff vendor purchase book booking transfer formula produce discount assign wait call priority courier depart cancel_item pay_item split_move reverse drawer price_rule remove_rule recall switch grant branch bulk ship reward'),
    'supervisor': ('Επόπτης',[14],'switch'),
    'floor': ('Σέρβις', [0], 'send move fire switch'),
    'kitchen': ('Παρασκευή', [1], 'ready start switch'),
    'cash': ('Ταμείο', [2, 6, 9, 11], 'switch wait call drawer pay_item courier depart send book booking settle open_shift close_shift move'),
    'stock': ('Αποθήκη', [3, 4, 8, 10], 'vendor purchase transfer formula produce receive waste count switch'),
}


def init(db):
    db.executescript("""
        create table if not exists selections(token text primary key,site text);
        create table if not exists staff (
          login text primary key, role text not null, salt blob, digest blob, enabled integer);
        create table if not exists sessions (
          token blob primary key, login text, expires integer);
        create table if not exists attempts (login text primary key, failures integer, until integer);
        create table if not exists events (
          revision integer primary key, key text unique, fingerprint text,
          actor text, action text, created text, detail text);
        create table if not exists current_state (id integer primary key, data text);
    """)


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=67108864)


def staff(db, login, role, password, enabled=True):
    if not isinstance(login, str) or not 1 <= len(login) <= 32 or not login.replace('-', '').isalnum():
        raise ValueError('Χρησιμοποίησε γράμματα, αριθμούς ή παύλα για τον χρήστη.')
    if role not in ROLES or type(enabled) is not bool:
        raise ValueError('Έλεγξε τον ρόλο.')
    current = db.execute('select role from staff where login=?', (login,)).fetchone()
    if current and current[0] == 'owner':
        raise ValueError('Ο ιδιοκτήτης διαχειρίζεται τον λογαριασμό του τοπικά.')
    if enabled:
        if not isinstance(password, str) or not 10 <= len(password) <= 128:
            raise ValueError('Χρειάζεται κωδικός 10 έως 128 χαρακτήρων.')
        salt = secrets.token_bytes(16)
        db.execute('insert or replace into staff values (?,?,?,?,1)',
                   (login, role, salt, password_hash(password, salt)))
    elif current:
        db.execute('update staff set enabled=0 where login=?', (login,))
    else:
        raise ValueError('Άγνωστος χρήστης.')
    db.execute('delete from sessions where login=?', (login,))
    db.execute('delete from attempts where login=?', (login,))


def token_id(token):
    return hashlib.sha256(token.encode()).digest()


def login(path, name, password):
    if not isinstance(name, str) or not isinstance(password, str) or len(name)>32 or len(password)>128:
        raise PermissionError
    now = int(time.time())
    with sqlite3.connect(path) as db:
        db.execute('begin immediate')
        attempt = db.execute('select failures, until from attempts where login=?', (name,)).fetchone()
        failures, until = attempt if attempt and attempt[1] > now else (0, now + 300)
        if failures >= 8:
            raise PermissionError
        row = db.execute('select salt,digest from staff where login=? and enabled=1', (name,)).fetchone()
        check = password_hash(password, row[0] if row else bytes(16))
        if not row or not hmac.compare_digest(check, row[1]):
            db.execute('insert or replace into attempts values (?,?,?)', (name, failures+1, until))
            db.commit()
            raise PermissionError
        db.execute('delete from attempts where login=? or until<=?', (name, now))
        db.execute('delete from sessions where expires<=?', (now,))
        token = secrets.token_urlsafe(32)
        db.execute('insert into sessions values (?,?,?)', (token_id(token), name, now+43200))
        return token


def authorize(db, token, action):
    row = db.execute('''select login, role from sessions join staff using(login)
                        where token=? and expires>? and enabled=1''', (token_id(token), time.time())).fetchone()
    if not row:
        raise PermissionError
    if action and action not in ROLES[row[1]][2].split():
        raise ValueError('Δεν έχεις δικαίωμα για αυτή την ενέργεια.')
    return row


def project(db, s, actor, role):
    title, pages, actions = ROLES[role]
    s['me'] = dict(login=actor, title=title, pages=pages, actions=actions.split())
    if role == 'owner':
        s['team'] = db.execute('select login,role,enabled from staff order by login').fetchall()
        s['events'] = db.execute('select created,actor,action,detail from events order by revision desc limit 60').fetchall()
        return
    if role=='supervisor':
        for k in list(s):
            if k not in ('me','site','network','locations','shop','revision','shiftOpen'):
                del s[k]
        return
    for k in ('audit','corrections','lineWaste','pricing'):
        s.pop(k,None)
    if role != 'cash':
        s.pop('bookings')
        s.pop('queue')
    if role!='floor':
        s.pop('reserved')
        s.pop('assignments')
    if role not in ('cash','floor'):
        s.pop('seated')
    if role != 'stock':
        for k in ('registry','perishable','documents','suppliers','stores','lots','production','formulas'):
            s.pop(k)
        for k in ('stock','moves','minimum','units','sales','netSales','used','waste'):
            s.pop(k, None)
        for dish in s['menu'].values():
            for k in ('recipe','cost','percent','suggested'):
                dish.pop(k, None)
    if role != 'cash':
        s.pop('shifts', None)
    if role not in ('cash','floor'):
        s.pop('splits', None)
    if role == 'stock':
        s['orders'] = []
        s['bills'] = {}
    elif role != 'cash':
        s['orders'] = [o for o in s['orders'] if o['status'] in ('queue','ready')]
    for order in s['orders']:
        order.pop('cost', None)
        order.pop('usage',None)
        if role!='cash':
            order.pop('dispatch',None)
            order.pop('customer',None)
        if role == 'kitchen':
            order.pop('total', None)
            order.pop('discount', None)
            order.pop('discountReason', None)
            order['lines'] = [line[:2] for line in order['lines']]
    if role == 'kitchen':
        s['bills'] = {}
        for dish in s['menu'].values():
            dish.pop('price', None)
