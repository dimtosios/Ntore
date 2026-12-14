"""A fresh, isolated 50-table service for local training."""
import argparse
import secrets
import sqlite3
import tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer

import access
import server

ZONES = [(1, 10, 'Σάλα', 2), (11, 20, 'Σάλα', 4),
         (21, 35, 'Βεράντα', 4), (36, 45, 'Αυλή', 6), (46, 50, 'Μπαρ', 2)]
DISHES = [
    ('Ντάκος', 'Κρύα κουζίνα', 'Ορεκτικά', 5),
    ('Χωριάτικη', 'Κρύα κουζίνα', 'Σαλάτες', 7),
    ('Φέτα λαδορίγανη', 'Κρύα κουζίνα', 'Ορεκτικά', 3),
    ('Κοτόπουλο σχάρας', 'Σχάρα', 'Κυρίως', 18),
    ('Πατάτες φούρνου', 'Ζεστή κουζίνα', 'Συνοδευτικά', 8),
    ('Λεμονάδα', 'Μπαρ', 'Ποτά', 3),
]
STAFF = {'manager':'owner', 'sala':'floor', 'chef':'kitchen', 'tameio':'cash', 'stock':'stock'}


def seed(password):
    """Call only with a fresh temporary database. All writes use the regular transactions."""
    if server.DB.exists():
        raise FileExistsError(server.DB)
    server.init()
    with sqlite3.connect(server.DB) as db:
        for name, role in STAFF.items():
            access.staff(db, name, role, password)
    tokens = {name:access.login(server.DB, name, password) for name in STAFF}
    revision = 0

    def submit(user, action, **fields):
        nonlocal revision
        state = server.transact(dict(action=action, revision=revision, key=secrets.token_hex(), **fields),
                                token=tokens[user])
        revision = state['revision']
        return state

    submit('manager','shop', title='Ντορέ · Προσομοίωση', tables=50, target=30, color='#14584d', minutes=12)
    for first, last, area, seats in ZONES:
        submit('manager','zone',first=first,last=last,area=area,seats=seats)
    for dish, station, category, prep in DISHES:
        price, recipe = server.MENU[dish]
        submit('manager','dish',name=dish,station=station,category=category,prep=prep,
               price=price,recipe=recipe,active=True)
    for item, (qty, value) in server.STOCK.items():
        submit('stock','receive',name=item,qty=qty*5,value=value*5)
    submit('stock','waste',name='Ντομάτα',qty=350,reason='Χτυπημένα τεμάχια στην παραλαβή')
    submit('tameio','open_shift',opening=15000)
    submit('sala','send',table=8,guests=2,items={'Λεμονάδα':2,'Ντάκος':1})
    for area in ('Μπαρ','Κρύα κουζίνα'):
        submit('chef','ready',id=1,station=area)
    submit('tameio','settle',table=8,cash=500)
    submit('sala','send',table=24,guests=4,items={'Χωριάτικη':1,'Ντάκος':2,'Λεμονάδα':4})
    submit('chef','ready',id=2,station='Μπαρ')
    submit('chef','start',id=2,station='Κρύα κουζίνα')
    submit('sala','send',table=24,items={'Κοτόπουλο σχάρας':4},hold=True,note='Μετά τα ορεκτικά')
    submit('sala','send',table=38,guests=5,items={'Κοτόπουλο σχάρας':5,'Πατάτες φούρνου':2})
    submit('chef','start',id=4,station='Σχάρα')
    submit('sala','send',table=48,guests=2,items={'Λεμονάδα':2})
    submit('chef','ready',id=5,station='Μπαρ')
    submit('sala','send',table=12,guests=3,items={'Φέτα λαδορίγανη':1,'Ντάκος':1,'Λεμονάδα':3})
    from datetime import date, timedelta
    today = date.today()
    def after(days):
        return (today+timedelta(days=days)).isoformat()

    submit('stock','vendor',name='Κρητικό Περιβόλι',code='SUP-01')
    submit('stock','vendor',name='Τυροκομείο Ψηλορείτη',code='SUP-02')
    def document(kind,ref,supplier=1,**fields):
        submit('stock','purchase',kind=kind,ref=ref,date=after(0),supplier=supplier,**fields)
    rows = [dict(name='Ντομάτα',qty=8000,net=1920,rate=13),
            dict(name='Πατάτα',qty=12000,net=1800,rate=13)]
    document('PO','ΠΑΡ-101',lines=rows)
    document('INV','ΤΙΜ-701',source=1,lines=[
        dict(rows[0],lot='Τ-01',expiry=after(3)),dict(rows[1],qty=10000,net=1500,lot='Π-01',expiry=after(15))])
    document('RETURN','ΕΠ-01',source=2,lines=[dict(name='Ντομάτα',qty=500)])
    document('CREDIT','ΠΙΣ-01',source=2,amount=150,reason='Έκπτωση τζίρου')
    document('PAY','ΠΛ-01',amount=2000,reason='Μερική εξόφληση • προσομοίωση')
    document('INV','ΤΙΜ-55',2,lines=[dict(name='Φέτα',qty=3000,net=2775,rate=13,lot='Φ-09',expiry=after(10))])
    submit('stock','transfer',name='Φέτα',qty=1000,**{'from':'Κουζίνα','to':'Ψυγείο'})
    sauce = 'Σάλτσα ντομάτας'
    submit('manager','ingredient',name=sauce,unit='g',minimum=200)
    submit('stock','formula',name=sauce,ingredients={'Ντομάτα':1500,'Ελαιόλαδο':60},yieldQty=1200)
    submit('stock','produce',name=sauce,qty=1150,lot='Σ-01',expiry=after(2))
    submit('manager','dish',name='Μπρουσκέτα',station='Κρύα κουζίνα',category='Ορεκτικά',
           prep=4,price=600,recipe={'Ψωμί':90,sauce:70,'Φέτα':30},active=True)
    for table,guests,hour,name in [(5,2,'19:30','Άννα'),(22,4,'20:00','Μάνος'),(5,2,'21:30','Νίκη')]:
        submit('tameio','book',table=table,guests=guests,start=after(0)+'T'+hour,minutes=105,name=name)
    return tokens


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=3210)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        server.DB = Path(directory) / 'training.db'
        password = secrets.token_urlsafe(10)
        seed(password)
        with ThreadingHTTPServer(('127.0.0.1',args.port), server.Handler) as http:
            print(f'http://127.0.0.1:{http.server_port} • Προσωρινή προσομοίωση')
            print('Χρήστες:', ', '.join(STAFF))
            print('Κωδικός για αυτή τη δοκιμή:',password,flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
