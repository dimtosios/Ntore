"""Independent Ntore audit. OBS tests pin current limitations, not desired behavior."""
import sys, tempfile, sqlite3, secrets, unittest, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timedelta
sys.dont_write_bytecode=True
import backup
import server, access

class Audit(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server.DB=Path(tmp.name)/'audit.db'
        server.init()
        self.tokens={}
        for role in access.ROLES:
            password=secrets.token_urlsafe()
            with sqlite3.connect(server.DB) as db:
                access.staff(db,role,role,password)
            self.tokens[role]=access.login(server.DB,role,password)
        self.password=password
        self.send=dict(table=1,items={'Χωριάτικη':1})
        self.book=dict(table=1,start=datetime.now().isoformat(timespec='minutes'),guests=3,minutes=60,name='Test')
    def read(self,role='owner'):
        return server.transact(token=self.tokens[role])
    def act(self,action,role='owner',**args):
        args.setdefault('revision',self.read()['revision'])
        args.setdefault('key',secrets.token_hex())
        server.transact(dict(action=action,**args),token=self.tokens[role])
        return self.read(role)
    def reject(self,*args,**kwargs):
        before=self.read()
        with self.assertRaises(ValueError):
            self.act(*args,**kwargs)
        self.assertEqual(self.read(),before)
    def race(self,requests):
        barrier=threading.Barrier(len(requests))
        rev=self.read()['revision']
        def worker(p):
            barrier.wait(timeout=10)
            try:
                self.act('send','floor',revision=rev,**p)
                return 'ok'
            except ValueError as e:
                return str(e)
        with ThreadPoolExecutor(len(requests)) as pool:
            return list(pool.map(worker,requests))
    def test_concurrent(self):
        self.act('open_shift','cash',opening=0)
        self.assertEqual(self.race([dict(self.send,table=i) for i in range(1,13)]),['ok']*12)
        self.assertEqual(self.race([self.send]*4).count('ok'),1)
        self.assertEqual(self.race([dict(self.send,key='retry')]*4).count('ok'),4)
        self.assertEqual(len(self.read()['orders']),14)
        self.reject('send','floor',table=2,key='retry',items={'Ντάκος':1})
    def test_last(self):
        self.act('open_shift',opening=0)
        self.act('count',name='Φέτα',quantity=90,reason='test')
        results=self.race([self.send,dict(self.send,table=2)])
        self.assertEqual(results.count('ok'),1)
        self.assertIn('Ανεπαρκές',str(results))
        self.assertEqual(self.read()['stock']['Ντομάτα'][0],4780)
    def test_shift(self):
        self.reject('send','floor',**self.send)
        self.act('open_shift','cash',opening=10000)
        self.act('book','cash',**self.book)
        self.reject('book','cash',**self.book)
        self.reject('book','cash',**dict(self.book,table=2,guests=5))
        self.act('booking','cash',id=1,status='seated')
        self.assertNotIn('bookings',self.read('floor'))
        self.act('send','floor',table=1,items={'Χωριάτικη':1,'Λεμονάδα':1},hold=True)
        self.reject('ready','kitchen',id=1,station='Μπαρ')
        self.act('fire','floor',id=1)
        self.act('start','kitchen',id=1,station='Μπαρ')
        self.reject('cancel',id=1,mode='restore',reason='test')
        rev=self.read()['revision']
        self.act('ready','kitchen',id=1,station='Μπαρ')
        self.reject('settle','cash',table=1)
        self.act('ready','kitchen',id=1,station='Κουζίνα',revision=rev)
        self.reject('close_shift','cash',counted=10000)
        self.reject('discount','floor',table=1,rate=100,reason='test')
        self.act('move','floor',table=1,target=2)
        self.reject('settle','cash',table=2,cash=1301)
        self.act('settle','cash',table=2,methods=['cash','card','card'])
        self.reject('settle','cash',table=2)
        self.reject('close_shift','cash',counted=10433,reason='')
        s=self.act('close_shift','cash',counted=10433,reason='test')
        self.assertNotIn('sales',s)
        s=self.read()
        self.assertEqual(s['bookings'][0]['status'],'completed')
        sh=s['shifts'][0]
        self.assertEqual((s['sales'],s['used'],sh['cash'],sh['card'],sh['difference']),(1300,221,434,866,-1))
    def test_OBS_booking(self):
        self.act('open_shift',opening=0)
        self.act('book',**self.book)
        self.reject('send',**self.send)
        self.act('booking',id=1,status='absent')
        self.act('send',**self.send)
    def test_OBS_discount(self):
        self.act('open_shift',opening=0)
        self.act('send',**self.send)
        self.act('discount',table=1,rate=10,reason='test')
        self.assertEqual(self.act('send',**self.send)['bills'][1]['total'],1710)
    def test_cancel(self):
        self.act('open_shift',opening=0)
        start=self.read()
        self.act('send',**self.send)
        s=self.act('cancel',id=1,mode='restore',reason='test')
        self.assertEqual(start['stock'],s['stock'])
        self.act('send',**self.send)
        self.act('ready',id=2)
        s=self.act('cancel',id=2,mode='waste',reason='test')
        self.assertEqual((s['waste'],s['sales']),(156,0))
    def doc(self,kind,ref,**fields):
        return self.act('purchase','stock',kind=kind,ref=ref,date='2020-01-01',supplier=1,**fields)
    def test_OBS_return(self):
        self.act('vendor',code='T',name='test')
        line=dict(name='Φέτα',qty=2000,net=3850,rate=13)
        self.doc('PO','PO',lines=[line])
        self.doc('INV','I',source=1,lines=[line])
        self.assertEqual(self.read()['suppliers'][0]['balance'],4351)
        with self.assertRaises(ValueError):
            self.doc('INV','I2',source=1,lines=[line])
        for i in range(2):
            s=self.doc('RETURN',str(i),source=2,lines=[dict(line,qty=1000)])
        self.assertEqual(s['suppliers'][0]['balance'],0)
        self.assertEqual(s['stock']['Φέτα'],[2000,2850])
        self.assertEqual([x['variance'] for x in s['documents'][-2:]],[500,500])
    def test_OBS_lot(self):
        self.act('ingredient',name='X',unit='g',minimum=0)
        self.act('vendor',code='T',name='test')
        for ref,expiry in [('A','2020-01-02'),('B','2099-01-01')]:
            self.doc('INV',ref,lines=[dict(name='X',qty=100,net=300,rate=13,expiry=expiry)])
        self.act('formula',name='Ψωμί',ingredients={'X':100},yieldQty=80)
        t={'from':'Κουζίνα','to':'Μπαρ','qty':100,'name':'X'}
        s=self.act('transfer',**t)
        self.assertEqual(s['stores']['Μπαρ']['X'],[100,300])
        self.assertEqual(s['lots'][-1]['lot'],'B')
        prod=dict(name='Ψωμί',lot='Z',qty=80,expiry='2099-01-02')
        self.reject('produce',**prod)
        self.reject('count',name='X',quantity=200,reason='test')
        self.act('count',name='X',quantity=200,reason='test',lot='Δ',expiry='2098-01-01')
        s=self.act('produce',**prod)
        self.assertEqual(s['moves'][-2]['parts'][0]['expiry'],'2098-01-01')
        self.act('transfer',**dict(t,**{'from':'Μπαρ','to':'Κουζίνα'}))
        self.reject('produce',**prod)

    def test_tables(self):
        self.act('open_shift',opening=0)
        self.act('zone',first=1,last=2,seats=6,area='Αυλή')
        s=self.act('assign',table=1,waiter='floor')
        self.assertEqual(self.read('floor')['assignments']['1'],'floor')
        for n in ('Α','Β'):
            self.act('wait',name=n,guests=2)
        self.reject('call',id=2,status='called')
        self.act('call',id=1,status='cancelled')
        self.assertIn('end',self.act('call',id=2,status='called')['queue'][1])
        self.act('send',table=1,guests=2,items={'Λεμονάδα':3,'Χωριάτικη':1},meta={'Λεμονάδα':dict(seat=2,instruction='Χωρίς πάγο')})
        self.assertEqual(self.read('kitchen')['orders'][0]['meta'][0]['seat'],2)
        self.act('ready',id=1,station='Μπαρ')
        self.act('discount',table=1,reason='VIP',scope='visit',rate=10)
        before=self.read()
        s=self.act('split_move',id=1,line=0,qty=1,target=2)
        self.assertEqual(s['bills'][2]['total'],360)
        self.assertEqual(s['bills'][1]['total'],1530)
        self.assertEqual(s['stock'],before['stock'])
        self.assertEqual(sum(o['cost'] for o in s['orders']),before['orders'][0]['cost'])
        self.act('pay_item','cash',id=1,line=0,qty=1,method='card')
        self.act('send',table=1,items={'Λεμονάδα':1})
        self.assertEqual(self.read()['bills'][1]['total'],1530)
        self.act('ready',id=1,station='Κουζίνα')
        self.act('ready',id=4,station='Μπαρ')
        self.act('settle',table=1,cash=1000)
        self.act('settle',table=2)
        self.assertEqual(self.read()['sales'],2250)
        self.act('reverse',id=1,reason='Επιστροφή')
        self.reject('reverse',id=1,reason='Διπλό')
        self.act('drawer',amount=500,kind='in',reason='Ρέστα')
        self.act('drawer',amount=200,kind='out',reason='Έξοδα')
        s=self.act('close_shift',counted=660)
        self.assertEqual((s['sales'],s['shifts'][0]['difference']),(720,0))

    def test_correction(self):
        self.act('open_shift',opening=0)
        o=self.act('send',table=2,items={'Χωριάτικη':1,'Λεμονάδα':2},due='2030-01-01T20:00')['orders'][0]
        self.act('start',id=1,station='Κουζίνα')
        self.act('priority',id=1,priority=8)
        self.assertEqual(self.read('kitchen')['orders'][0]['priority'],8)
        self.reject('cancel_item',id=1,line=0,qty=1,mode='restore',reason='Τεστ')
        self.act('cancel_item',id=1,line=1,qty=1,mode='restore',reason='Τεστ')
        s=self.act('cancel_item',id=1,line=1,qty=1,mode='waste',reason='Ζημιά')
        self.assertEqual(s['orders'][0]['pending'],['Κουζίνα'])
        self.assertEqual(s['stock']['Σόδα'][0],5750)
        self.assertEqual(s['waste']+s['orders'][0]['cost']+s['corrections'][0]['cost'],o['cost'])
        self.assertEqual(s['audit'][-1]['after'],900)

    def test_catalog(self):
        from unittest.mock import patch
        self.act('open_shift',opening=0)
        d='Χωριάτικη'
        dish=dict(name=d,price=930,station='Κουζίνα',recipe={d0:220 for d0 in ['Ντομάτα']},active=False,category='Σαλάτες')
        self.act('send',**self.send)
        rev=self.read()['revision']
        self.act('dish',**dish)
        self.assertFalse(self.read('floor')['menu'][d]['active'])
        self.reject('send','floor',**self.send)
        self.act('dish',**dict(dish,active=True))
        self.reject('send','floor',revision=rev,**self.send)
        self.assertEqual(self.read()['orders'][0]['total'],900)
        for rule,key,value in [('area','Σάλα',850),('channel','pickup',750),('customer','VIP',650)]:
            self.act('price_rule',dish=d,rule=rule,keyValue=key,price=value,recipe={'Ντομάτα':100})
        def send(stamp,expected,customer=''):
            with patch('menu_rules.local',return_value=stamp):
                s=self.act('send',**self.send,customer=customer)
                self.assertEqual(s['orders'][-1]['total'],expected)
                self.assertEqual(s['orders'][-1]['usage'][0][0]['qty'],100)
        send('2026-01-05T17:00',850)
        send('2026-01-05T17:00',650,'VIP')
        self.act('price_rule',dish=d,rule='happy',weekday=0,start='17:00',end='19:00',price=500)
        self.act('price_rule',dish=d,rule='event',weekday=0,start='2026-01-05T18:00',end='2026-01-05T18:30',price=400)
        for t,v in [('16:59',850),('17:00',500),('18:05',400),('19:00',850)]:
            send('2026-01-05T'+t,v)
        send('2026-01-06T17:00',850)

    def test_menu_and_warehouse(self):
        self.act('open_shift',opening=0)
        for name,qty in [('Σόδα',500),('Λεμόνι',180)]:
            self.act('transfer',name=name,qty=qty,**{'from':'Κουζίνα','to':'Μπαρ'})
        self.act('price_rule',dish='Λεμονάδα',rule='item',code='D',location='Μπαρ',vat=24)
        self.act('price_rule',dish='Χωριάτικη',rule='item',code='S',location='Κουζίνα',vat=13)
        self.act('price_rule',dish='Χωριάτικη',rule='combo',second='Λεμονάδα',price=1150)
        before=self.read()
        s=self.act('send',table=1,items={'Χωριάτικη':1,'Λεμονάδα':1})
        self.assertEqual(s['orders'][0]['total'],1150)
        self.assertEqual(s['orders'][0]['pending'],['Κουζίνα','Μπαρ'])
        self.assertEqual(s['stores']['Μπαρ']['Σόδα'][0],250)
        self.assertEqual(s['stock']['Ντομάτα'][0],4780)
        s=self.act('cancel',id=1,mode='restore',reason='Δοκιμή')
        for k in ['stock','stores']:
            self.assertEqual(before[k],s[k])
        self.act('dish',name='Ζυγιστό',station='Πάσο',price=1250,active=True,category='Τυρί',recipe={'Φέτα':1000})
        self.act('price_rule',rule='item',dish='Ζυγιστό',code='W',weight=True,location='Κουζίνα',vat=13)
        s=self.act('send',table=2,items={'Ζυγιστό':375})
        self.assertEqual((s['stock']['Φέτα'][0],s['orders'][-1]['total']),(1625,469))

    def test_sites(self):
        self.act('open_shift',opening=500)
        self.act('send',**self.send)
        self.act('branch',title='Νότια',company='Ντορέ')
        self.act('branch',title='Βόρεια',company='Άλλη')
        self.reject('switch','floor',dest='2')
        self.reject('send','floor',site='2',**self.send)
        self.assertEqual(list(self.read('floor')['locations']),['1'])
        self.act('grant',login='supervisor',sites=['2','3'])
        with self.assertRaises(PermissionError):
            self.read('supervisor')
        with sqlite3.connect(server.DB) as db:
            db.execute('insert into sessions values(?,?,?)',(access.token_id(self.tokens['supervisor']),'supervisor',4000000000))
        self.assertEqual(list(self.read('supervisor')['network']),['2','3'])
        self.reject('switch','supervisor',dest='1')
        self.act('price_rule',rule='item',dish='Ντάκος',code='L',vat=13,location='Κουζίνα',local=True)
        self.act('bulk',dish='Ντάκος',sites=['1','2'],price=1000,active=True)
        self.assertEqual(self.read()['menu']['Ντάκος']['price'],750)
        self.act('ship',name='Ψωμί',qty=1000,dest='2')
        self.assertEqual(self.read()['stock']['Ψωμί'],[2000,600])
        s=self.act('switch',dest='2')
        self.assertEqual(s['menu']['Ντάκος']['price'],1000)
        self.assertEqual(s['stock']['Ψωμί'],[1000,300])
        self.assertFalse(s['shiftOpen'] or s['bills'])
        self.act('open_shift',opening=0)
        self.assertEqual(self.read()['shifts'][0]['opening'],0)
        self.act('switch',dest='3')
        self.assertEqual(self.read()['menu']['Ντάκος']['price'],750)
        self.assertEqual(self.read()['network']['3']['company'],'Άλλη')
        self.act('switch',dest='1')
        self.assertIn(1,self.read()['bills'])

    def test_recall(self):
        self.act('ingredient',name='Βάση',unit='g',minimum=10,perishable=True)
        self.reject('receive',name='Βάση',qty=100,value=200)
        self.act('receive',name='Βάση',qty=200,value=400,lot='L',expiry='2099-01-01')
        uid=self.read()['lots'][-1]['uid']
        self.act('count',uid=uid,name='Βάση',quantity=190,reason='Ζύγιση')
        self.act('formula',name='Ψωμί',ingredients={'Βάση':100},yieldQty=200)
        self.act('produce',name='Ψωμί',qty=150,expiry='2099-01-02',lot='Μ')
        self.act('open_shift',opening=0)
        self.act('send',table=1,items={'Ντάκος':1})
        s=self.act('recall',uid=uid,reason='Ανάκληση')
        prod=s['registry'][s['production'][0]['uid']]
        self.assertTrue(prod['blocked'])
        self.assertEqual(prod['tickets'],[1])
        self.reject('produce',name='Ψωμί',qty=150,expiry='2099-01-02',lot='Μ')
        self.assertEqual(s['menu']['Ντάκος']['available'],min(3000//110,4850//150,1940//60,2985//15))

    def test_delivery(self):
        self.act('open_shift',opening=0)
        args=dict(customer='Έλενα',phone='123',address='Οδός 1',zone='Κέντρο',x=20,y=70,promise='2030-01-01T18:00',items={'Λεμονάδα':1})
        self.act('price_rule',dish='Λεμονάδα',rule='channel',keyValue='pickup',price=375)
        self.act('price_rule',dish='Λεμονάδα',rule='customer',keyValue='Έλενα',price=350)
        for i,k in enumerate(['pickup','delivery'],1):
            o=self.act('send',channel=k,**args)['orders'][-1]
            self.assertEqual(o['total'],350)
            self.assertNotIn('dispatch',self.read('kitchen')['orders'][-1])
            self.act('ready',id=i,station='Μπαρ')
            if k=='delivery':
                self.reject('settle',table=o['table'])
                self.act('courier',id=i,courier='Δ')
                self.act('depart',id=i)
            self.act('settle',table=o['table'])
            self.assertEqual(self.read()['orders'][-1]['dispatch']['stage'],'delivered')
        self.assertEqual(self.read()['network']['1']['sales'],700)

    def test_restore(self):
        self.act('open_shift',opening=1234)
        self.act('send',**self.send)
        before=self.read()
        target=server.DB.with_name('recovered.db')
        backup.backup(server.DB,target)
        server.DB=target
        with self.assertRaises(PermissionError):
            self.read()
        with sqlite3.connect(target) as db:
            db.execute('insert into sessions values(?,?,?)',(access.token_id(self.tokens['owner']),'owner',4000000000))
        after=self.read()
        for k in ('orders','stock','lots','registry','bills','shifts'):
            self.assertEqual(before[k],after[k])
        self.act('ready',id=1,station='Κουζίνα')
        self.act('settle',table=1)
        self.assertEqual(self.read()['shifts'][0]['expected'],2134)
    def test_return_after_consumption(self):
        self.act('open_shift',opening=0)
        for n,v in [(1,3850),(2,2500)]:
            self.act('vendor',code=str(n),name='V'+str(n))
            for kind in ('PO','INV'):
                self.act('purchase',kind=kind,supplier=n,date='2020-01-01',ref=kind+str(n),
                         lines=[dict(name='Φέτα',qty=2000,net=v,rate=13)])
        self.act('send',**self.send)
        self.act('ready',id=1)
        self.act('settle',table=1,cash=410)
        before=self.read()['stock']['Φέτα'][1]
        s=self.doc('RETURN','RET',source=2,lines=[dict(name='Φέτα',qty=1000)])
        r=s['documents'][-1]
        self.assertEqual(r['net'],before-s['stock']['Φέτα'][1]+r['variance'])
        self.assertNotIn('network',s)
        s=self.read()
        self.assertEqual(s['network']['1']['returns'],1925)
        self.assertEqual(s['network']['1']['purchases'],6350)
        self.assertEqual(s['audit'][-1]['before']-s['audit'][-1]['after'],r['total'])

    def test_cross_site_recall(self):
        self.act('branch',title='Νότια',company='Ντορέ')
        self.act('switch',dest='2')
        s=self.act('receive',name='Λεμόνι',qty=250,value=350,lot='NEW',expiry='2098-01-01')
        uid=s['lots'][-1]['uid']
        self.act('ship',name='Λεμόνι',qty=100,dest='1')
        self.act('ship',name='Λεμόνι',qty=100,dest='1',site='2')
        self.act('recall',uid=uid,reason='test')
        s=self.act('switch',dest='1')
        for x in s['lots'][-2:]:
            r=s['registry'][x['uid']]
            self.assertTrue(r['blocked'])
            self.assertEqual(r['origin'],['2',uid])
        self.assertEqual(s['menu']['Λεμονάδα']['available'],1500//90)

    def test_sales_vat(self):
        self.act('open_shift',opening=0)
        for d,c,r in [('Λεμονάδα','D',24),('Χωριάτικη','S',13)]:
            self.act('price_rule',dish=d,rule='item',code=c,location='Κουζίνα',vat=r)
        self.act('send',table=1,items={'Λεμονάδα':2,'Χωριάτικη':1})
        self.act('start',id=1,station='Μπαρ')
        self.act('ready',id=1,station='Μπαρ')
        self.act('pay_item',id=1,line=0,qty=1,method='cash')
        self.act('ready',id=1,station='Κουζίνα')
        s=self.act('settle',table=1)
        self.assertEqual(s['netSales'],323+323+796)
        self.assertEqual(s['sales'],s['netSales']+sum(l['tax'] for o in s['orders'] for l in o['breakdown']))
        self.assertEqual(s['shifts'][0]['cash'],1700)
        s=self.act('reverse',id=1,reason='Διόρθωση')
        self.assertEqual((s['sales'],s['netSales']),(400,323))

    def test_reward(self):
        self.act('open_shift',opening=0)
        self.act('reward',zone='Λιμάνι',dish='Λεμονάδα',price=320)
        args=dict(customer='Μ',phone='123',address='Ακτή',zone='Λιμάνι',x=20,y=70,
                  channel='delivery',promise='2030-01-01T18:00',items={'Λεμονάδα':1})
        s=self.act('send',**args)
        self.assertEqual(s['orders'][0]['total'],320)
        self.act('ready',id=1,station='Μπαρ')
        self.act('courier',id=1,courier='Δ')
        self.act('depart',id=1)
        s=self.act('settle',table=100001,cash=200)
        self.assertEqual(s['network']['1']['zones'],{'Λιμάνι':320})
        self.assertEqual(self.act('send',**dict(args,zone='Χώρα'))['orders'][1]['total'],400)

    def test_quote_reprice(self):
        self.act('open_shift',opening=0)
        before=self.read()
        p=dict(action='send',site='1',**self.send)
        v=server.transact(p,token=self.tokens['owner'],quote=True)
        self.assertEqual(before,self.read())
        self.act('price_rule',dish='Χωριάτικη',rule='area',keyValue='Σάλα',price=820)
        self.reject('send',**self.send,expected=v['total'],expectedLines=v['lines'])

    def test_document(self):
        self.act('open_shift',opening=0)
        for k,key,price in [('area','Σάλα',850),('document','Τιμολόγιο',800),('customer','VIP',750)]:
            self.act('price_rule',dish='Χωριάτικη',rule=k,keyValue=key,price=price)
        self.act('send',document='Τιμολόγιο',**self.send)
        self.reject('send',document='Λιανική',**self.send)
        self.act('send',**self.send)
        self.act('send',customer='VIP',**self.send)
        s=self.act('send',table=2,items=self.send['items'])
        self.assertEqual([o['total'] for o in s['orders']],[800,800,750,850])

    def test_long_chain_recall(self):
        self.act('branch',title='Νότια',company='Ντορέ')
        first=self.act('receive',name='Λεμόνι',qty=90,value=100,lot='NEW',expiry='2098-01-01')['lots'][-1]['uid']
        for target in ['2','1']*5:
            self.act('ship',name='Λεμόνι',qty=90,dest=target)
            s=self.act('switch',dest=target)
            self.assertEqual(s['lots'][-1]['lot'],'NEW')
        last=s['lots'][-1]['uid']
        self.act('formula',name='Ψωμί',ingredients={'Λεμόνι':10},yieldQty=50)
        produced=self.act('produce',name='Ψωμί',qty=50,expiry='2099-01-01',lot='X')['production'][-1]['uid']
        s=self.act('recall',uid=first,reason='test')
        for uid in (last,produced):
            self.assertTrue(s['registry'][uid]['blocked'])
        self.act('open_shift',opening=0)
        s=self.act('send',table=1,items={'Λεμονάδα':1,'Ντάκος':1})
        for row in s['orders'][-1]['usage']:
            for m in row:
                for part in m['parts']:
                    self.assertFalse(s['registry'][part['uid']]['blocked'])
