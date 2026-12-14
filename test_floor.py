import secrets
import tempfile
import unittest
from pathlib import Path

import demo
import server


class FloorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        old_db = server.DB
        self.addCleanup(setattr, server, 'DB', old_db)
        server.DB = Path(directory.name)/'training.db'
        self.tokens = demo.seed(secrets.token_urlsafe())
        self.state = server.transact()

    def submit(self,user,action,**fields):
        request = dict(action=action,key=secrets.token_hex(),revision=self.state['revision'],**fields)
        server.transact(request,token=self.tokens[user])
        self.state = server.transact()

    def test_training_shift(self):
        self.assertEqual(len(self.state['floor']),50)
        self.assertEqual(sum(t['seats'] for t in self.state['floor'].values()),190)
        self.assertEqual(set(self.state['bills']),{12,24,38,48})
        self.assertEqual(self.state['shifts'][0]['card'],1050)
        with self.assertRaises(FileExistsError):
            demo.seed('unused')
        with self.assertRaises(ValueError):
            self.submit('chef','ready',id=3,station='Σχάρα')
        with self.assertRaises(ValueError):
            self.submit('manager','cancel',id=2,mode='restore',reason='Παρασκευή')
        before = self.state['stock']
        self.submit('sala','fire',id=3)
        self.assertEqual(before,self.state['stock'])
        with self.assertRaises(ValueError):
            self.submit('sala','fire',id=3)
        for ticket in self.state['orders']:
            for station in ticket['pending']:
                self.submit('chef','ready',id=ticket['id'],station=station)
        for table in list(self.state['bills']):
            self.submit('tameio','settle',table=table,cash=0)
        self.submit('tameio','close_shift',counted=15500)
        shift = self.state['shifts'][0]
        self.assertEqual(shift['difference'],0)
        self.assertEqual(self.state['sales'],shift['cash']+shift['card'])
        self.assertEqual(before,self.state['stock'])

    def test_capacity_and_station_protection(self):
        with self.assertRaises(ValueError):
            self.submit('sala','move',table=38,target=1)
        with self.assertRaises(ValueError):
            self.submit('sala','send',table=1,guests=3,items={'Ντάκος':1})
        with self.assertRaises(ValueError):
            self.submit('manager','zone',area='Κήπος',first=1,last=40,seats=4)
        with self.assertRaises(ValueError):
            self.submit('manager','cancel',id=4,mode='restore',reason='Λάθος τραπέζι')
        self.submit('sala','move',table=38,target=40)
        self.assertEqual(self.state['orders'][3]['table'],40)
        self.assertEqual(self.state['orders'][3]['prep'],[18,8])

    def test_all_tables_with_open_orders(self):
        menus = [{'Λεμονάδα':2,'Ντάκος':1}, {'Κοτόπουλο σχάρας':2,'Χωριάτικη':1},
                 {'Πατάτες φούρνου':1,'Φέτα λαδορίγανη':1,'Λεμονάδα':1}]
        for number in range(1,51):
            if number not in self.state['bills']:
                self.submit('sala','send',table=number,guests=2,items=menus[number%3])
        self.assertEqual(len(self.state['bills']),50)
        self.assertTrue(all(q>=0 and value>=0 for q,value in self.state['stock'].values()))

    def test_lemon_shortage_and_retry(self):
        before = self.state['stock']
        with self.assertRaisesRegex(ValueError, 'Λεμόνι'):
            self.submit('sala','send',table=11,items={'Ντάκος':1,'Λεμονάδα':92})
        self.assertEqual(server.transact()['stock'],before)
        self.submit('stock','receive',name='Λεμόνι',qty=1500,value=450)
        self.submit('sala','send',table=11,items={'Ντάκος':1,'Λεμονάδα':92})
        self.assertIn(11,self.state['bills'])

    def test_split_rounding(self):
        self.submit('sala','send',table=22,guests=3,items={'Λεμονάδα':1})
        order_id = self.state['orders'][-1]['id']
        self.submit('chef','ready',id=order_id,station='Μπαρ')
        self.assertEqual(self.state['splits'][22],[134,133,133])
        with self.assertRaises(ValueError):
            self.submit('tameio','settle',table=22,methods=['cash'])
        self.submit('tameio','settle',table=22,methods=['card','cash','cash'])
        self.assertEqual(self.state['orders'][-1]['cash'],266)
        self.assertEqual(self.state['orders'][-1]['card'],134)

    def test_booking_lifecycle_and_permissions(self):
        first=self.state['bookings'][0]
        with self.assertRaisesRegex(ValueError,'ίδια ώρα'):
            self.submit('tameio','book',table=5,guests=2,name='Τεστ',start=first['start'],minutes=60)
        with self.assertRaises(ValueError):
            self.submit('sala','booking',id=1,status='seated')
        self.submit('tameio','booking',id=1,status='seated')
        with self.assertRaises(ValueError):
            self.submit('manager','zone',first=5,last=5,seats=1,area='Μπαρ')
        self.submit('sala','send',table=5,items={'Μπρουσκέτα':2})
        self.assertEqual(self.state['stock']['Σάλτσα ντομάτας'][0],1010)
        self.assertEqual(self.state['splits'][5],[600,600])
        with self.assertRaises(ValueError):
            self.submit('sala','move',table=5,target=22)
        self.submit('sala','move',table=5,target=6)
        self.submit('manager','discount',table=6,rate=10,reason='Προσφορά')
        self.submit('chef','ready',id=7,station='Κρύα κουζίνα')
        self.submit('tameio','settle',table=6,methods=['cash','card'])
        self.assertEqual(self.state['orders'][-1]['cash'],540)
        self.assertEqual(self.state['bookings'][0]['status'],'completed')
        for role in ('sala','chef','stock','tameio'):
            data=server.transact(token=self.tokens[role])
            self.assertEqual('documents' in data,role=='stock')
            self.assertEqual('bookings' in data,role=='tameio')
            self.assertEqual('lots' in data,role=='stock')

    def test_partial_invoice_atomicity_and_retry(self):
        args=dict(kind='INV',ref='TEST',supplier=1,source=1,date=self.state['documents'][0]['date'])
        line=dict(name='Πατάτα',qty=2000,net=301,rate=13)
        with self.assertRaises(ValueError):
            self.submit('stock','purchase',**args,lines=[line,dict(line,name='Ντομάτα')])
        self.assertEqual(server.transact(),self.state)
        request=dict(action='purchase',revision=self.state['revision'],key=secrets.token_hex(),**args,lines=[line])
        for _ in range(2):
            server.transact(request,token=self.tokens['stock'])
        old=self.state
        self.state=server.transact()
        self.assertEqual(self.state['stock']['Πατάτα'][0],old['stock']['Πατάτα'][0]+2000)
        self.assertEqual(self.state['suppliers'][0]['balance'],1579+340)
        with self.assertRaisesRegex(ValueError,'ήδη'):
            self.submit('manager','purchase',**args,lines=[line])
        args.update(kind='RETURN',source=7)
        for i,q in enumerate([1,1000,999]):
            args['ref']='R'+str(i)
            self.submit('stock','purchase',**args,lines=[dict(name='Πατάτα',qty=q)])
        self.assertEqual(self.state['suppliers'][0]['balance'],1579)
        self.assertEqual(self.state['documents'][6]['credited'],340)
        with self.assertRaises(ValueError):
            self.submit('stock','purchase',kind='CREDIT',source=7,ref='CR',supplier=1,
                        amount=1,date=args['date'],reason='extra')

    def test_lot_restore_and_expiry(self):
        def lots():
            return sum(x['qty'] for x in self.state['lots'] if x['lot']=='Σ-01')
        self.submit('sala','send',table=1,items={'Μπρουσκέτα':1})
        self.assertEqual(lots(),1080)
        self.submit('manager','cancel',id=7,mode='restore',reason='Διόρθωση')
        self.assertEqual(lots(),1150)
        self.submit('stock','purchase',kind='INV',date='2020-01-01',ref='OLD',supplier=1,
                    lines=[dict(name='Σάλτσα ντομάτας',qty=10000,net=500,rate=13,expiry='2020-01-02')])
        self.assertEqual(self.state['menu']['Μπρουσκέτα']['available'],16)
        with self.assertRaises(ValueError):
            self.submit('sala','send',table=1,items={'Μπρουσκέτα':17})
        self.submit('stock','waste',name='Σάλτσα ντομάτας',qty=10000,reason='Έληξε')
        self.assertEqual(lots(),1150)

    def test_transfer_waste_count(self):
        self.submit('stock','waste',name='Φέτα',warehouse='Ψυγείο',qty=50,reason='Φύρα')
        self.submit('stock','count',name='Φέτα',warehouse='Ψυγείο',quantity=945,reason='Ζύγιση')
        self.submit('stock','transfer',name='Φέτα',qty=800,**{'from':'Ψυγείο','to':'Κουζίνα'})
        self.assertEqual(self.state['stores']['Ψυγείο']['Φέτα'][0],145)
        self.assertEqual(sum(l['qty'] for l in self.state['lots'] if l['location']=='Ψυγείο'),145)
        with self.assertRaises(ValueError):
            self.submit('stock','transfer',name='Φέτα',qty=146,**{'from':'Ψυγείο','to':'Κουζίνα'})

    def test_full_rehearsal(self):
        import simulation
        snapshot=simulation.simulate()
        self.assertEqual(snapshot['sales'],121270)
        self.assertEqual(snapshot['used'],19741)
        self.assertEqual(snapshot['shifts'][0]['counted'],74118)
        self.assertEqual(self.state, server.transact())
