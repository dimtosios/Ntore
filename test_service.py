import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import access
import server


class ServiceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        server.DB = Path(directory.name) / 'service.db'
        server.init()
        self.tokens = {}
        with sqlite3.connect(server.DB) as db:
            for role in access.ROLES:
                token = secrets.token_urlsafe()
                self.tokens[role] = token
                db.execute('insert into staff values(?,?,null,null,1)', (role,role))
                db.execute('insert into sessions values(?,?,?)', (access.token_id(token),role,4000000000))

    def run_as(self, operator, action, **args):
        token = self.tokens[operator]
        revision = server.transact(token=token)['revision']
        return server.transact(dict(action=action, revision=revision, key=secrets.token_hex(), **args), token=token)

    def send(self):
        self.run_as('cash','open_shift',opening=1000)
        return self.run_as('floor','send',table=1,items={'Ντάκος':1})

    def test_rights(self):
        with self.assertRaises(PermissionError):
            server.transact(token='')
        with self.assertRaises(ValueError):
            self.run_as('floor','send',table=1,items={'Ντάκος':1})
        self.send()
        for role, action in [('floor','settle'), ('kitchen','closed'), ('cash','cancel'), ('stock','staff')]:
            with self.assertRaisesRegex(ValueError,'δικαίωμα'):
                self.run_as(role,action,id=1,table=1)
        chef = server.transact(token=self.tokens['kitchen'])
        self.assertNotIn('stock',chef)
        self.assertNotIn('price',chef['menu']['Ντάκος'])
        self.assertNotIn('total',chef['orders'][0])
        self.assertNotIn('orders', {k:v for k,v in server.transact(token=self.tokens['stock']).items() if v})

    def test_move_restore(self):
        initial = server.transact()
        self.send()
        self.run_as('floor','move',table=1,target=3)
        final = self.run_as('owner','cancel',id=1,mode='restore',reason='Λάθος')
        self.assertEqual(initial['stock'], final['stock'])
        self.assertFalse(final['bills'])
        self.assertEqual(final['orders'][0]['table'],3)
        with self.assertRaises(ValueError):
            self.run_as('owner','cancel',id=1,mode='restore',reason='Διπλό')

    def test_waste_after_preparation(self):
        self.send()
        self.run_as('kitchen','ready',id=1,station='Κουζίνα')
        before = server.transact()
        with self.assertRaises(ValueError):
            self.run_as('owner','cancel',id=1,mode='restore',reason='Λάθος')
        final = self.run_as('owner','cancel',id=1,mode='waste',reason='Έτοιμο')
        self.assertEqual(final['stock'],before['stock'])
        self.assertEqual(final['waste'],before['orders'][0]['cost'])
        self.assertEqual(final['sales'],0)

    def test_same_bill_two_tills(self):
        self.send()
        with self.assertRaises(ValueError):
            self.run_as('cash','close_shift',counted=1000)
        state = self.run_as('kitchen','ready',id=1,station='Κουζίνα')
        def settle(key):
            try:
                server.transact(dict(action='settle',table=1,revision=state['revision'],key=key,cash=250),
                                token=self.tokens['cash'])
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(settle,['a','b'])),1)
        result = self.run_as('cash','close_shift',counted=1240,reason='Έλλειμμα')
        shift = result['shifts'][0]
        self.assertEqual((shift['cash'],shift['card'],shift['difference']),(250,500,-10))

    def test_count(self):
        state = self.run_as('stock','count',name='Ψωμί',quantity=2000,reason='Ζύγιση')
        self.assertEqual(state['stock']['Ψωμί'],[2000,600])
        self.assertEqual(state['waste'],0)

    def test_session_revocation(self):
        password = secrets.token_urlsafe()
        self.run_as('owner','staff',login='pda',role='floor',enabled=True,password=password)
        token = access.login(server.DB,'pda',password)
        self.assertEqual(server.transact(token=token)['me']['login'],'pda')
        state = self.run_as('owner','staff',login='pda',role='floor',enabled=False)
        self.assertNotIn(password,str(state))
        with self.assertRaises(PermissionError):
            server.transact(token=token)

    def test_two_waiters(self):
        state = self.run_as('cash','open_shift',opening=0)
        def submit(table):
            return server.transact(dict(action='send', table=table, items={'Ντάκος':1},
                                        revision=state['revision'], key=secrets.token_hex()),
                                   token=self.tokens['floor'])
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(submit, [1,2]))
        with self.assertRaises(ValueError):
            submit(1)
        self.assertEqual(server.transact()['stock']['Ψωμί'], [2780,834])

    def test_backup_restore(self):
        from backup import backup
        self.send()
        expected = server.transact()
        restored = server.DB.with_name('restore.db')
        backup(server.DB, restored)
        with self.assertRaises(FileExistsError):
            backup(server.DB, restored)
        server.DB = restored
        server.init()
        self.assertEqual(expected, server.transact())
        with self.assertRaises(PermissionError):
            server.transact(token=self.tokens['owner'])
