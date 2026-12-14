import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import server


class Restaurant(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        server.DB = Path(directory.name) / 'test.db'
        server.init()
        self.send = dict(action='send', key='abc', revision=0, table=3, items={'Ντάκος': 2})

    def test_retry_and_close(self):
        with ThreadPoolExecutor(2) as pool:
            states = list(pool.map(server.transact, [self.send, self.send]))
        self.assertEqual(states[0], states[1])
        self.assertEqual(states[0]['stock']['Ψωμί'], [2780, 834])
        self.assertEqual(states[0]['orders'][0]['total'], 1500)
        with self.assertRaises(ValueError):
            server.transact(dict(action='closed', id=1, key='b', revision=1))
        server.transact(dict(action='ready', id=1, key='c', revision=1))
        s = server.transact(dict(action='closed', id=1, key='d', revision=2))
        self.assertEqual(s['stock'], states[0]['stock'])

    def test_rollback(self):
        self.send['items']['Χωριάτικη'] = 100
        with self.assertRaises(ValueError):
            server.transact(self.send)
        self.assertEqual(server.transact()['stock'], server.STOCK)

    def test_waste_and_receipt(self):
        server.transact(dict(action='receive', key='a', revision=0, name='Ψωμί', qty=1000, value=500))
        s = server.transact(dict(action='waste', key='b', revision=1, name='Ψωμί', qty=1000, reason='Λήξη'))
        self.assertEqual(s['waste'], 350)
        self.assertEqual(s['stock']['Ψωμί'], [3000, 1050])
        with self.assertRaises(ValueError):
            server.transact(self.send)

    def test_key_conflict(self):
        server.transact(self.send)
        with self.assertRaises(ValueError):
            server.transact(dict(self.send, table=4))

    def test_two_stations_and_table_bill(self):
        order = server.transact(dict(self.send, items={'Ντάκος': 1, 'Λεμονάδα': 1}))
        self.assertEqual(order['orders'][0]['pending'], ['Κουζίνα', 'Μπαρ'])
        server.transact(dict(action='ready', station='Μπαρ', id=1, key='b', revision=1))
        with self.assertRaises(ValueError):
            server.transact(dict(action='settle', table=3, key='c', revision=2))
        server.transact(dict(action='ready', station='Κουζίνα', id=1, key='d', revision=2))
        server.transact(dict(self.send, key='e', revision=3))
        state = server.transact(dict(action='ready', id=2, key='f', revision=4))
        self.assertEqual(state['bills'][3], dict(total=2650, ready=True))
        closed = server.transact(dict(action='settle', table=3, key='g', revision=5))
        self.assertEqual(closed['sales'], 2650)
        self.assertEqual(closed['orders'][1]['bill_total'], 2650)
        self.assertEqual(closed['stock'], state['stock'])
        self.assertFalse(closed['bills'])

    def test_recipe_change_and_open_table(self):
        old = server.transact(self.send)
        shop = dict(old['shop'], action='shop', key='b', revision=1, tables=2)
        with self.assertRaises(ValueError):
            server.transact(shop)
        server.transact(dict(shop, tables=5, target=25))
        dish = dict(action='dish', name='Ντάκος', recipe={'Ψωμί': 100}, category='Ορεκτικά',
                    station='Κρύα', price=1000, active=True, key='c', revision=2)
        current = server.transact(dish)
        self.assertEqual(current['orders'][0], old['orders'][0])
        self.assertEqual(current['menu']['Ντάκος']['suggested'], 120)
        self.assertEqual(current['menu']['Ντάκος']['available'], 27)
        server.transact(dict(dish, key='d', revision=3, active=False))
        with self.assertRaises(ValueError):
            server.transact(dict(self.send, key='e', revision=4))

    def test_new_ingredient(self):
        p = dict(action='ingredient', name='Αυγό', unit='τεμ.', minimum=4, key='1', revision=0)
        s = server.transact(p)
        self.assertEqual(s['stock']['Αυγό'], [0, 0])
        with self.assertRaises(ValueError):
            server.transact(dict(p, key='2', revision=1, unit='g'))

    def test_station_race(self):
        server.transact(dict(self.send, items={'Ντάκος': 1, 'Λεμονάδα': 1}))
        requests = [dict(action='ready', station=station, key=station, id=1, revision=1)
                    for station in ('Μπαρ', 'Κουζίνα')]
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(server.transact, requests))
        self.assertEqual(server.transact()['orders'][0]['status'], 'ready')
        with self.assertRaises(ValueError):
            server.transact(dict(requests[0], key='retry-other'))
