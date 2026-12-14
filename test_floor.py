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
