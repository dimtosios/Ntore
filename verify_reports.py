"""Cross-check report JS against committed transactions and two dated periods."""
import json,subprocess
from pathlib import Path
from unittest.mock import patch
from test_audit import Audit


def verify():
    t=Audit()
    t.setUp()
    try:
        a=t.act
        a('open_shift',opening=0)
        a('price_rule',rule='item',dish='Λεμονάδα',code='D',location='Κουζίνα',vat=24)
        for year in (2025,2026):
            with patch('service.now',return_value=f'{year}-05-01T10:00:00+00:00'):
                o=a('send',table=1,items={'Λεμονάδα':2})['orders'][-1]
                a('start',id=o['id'],station='Μπαρ')
                if year==2026:
                    a('discount',table=1,rate=10,reason='test')
            with patch('service.now',return_value=f'{year}-05-01T10:02:00+00:00'), patch('checks.now',return_value=f'{year}-05-01T10:02:00+00:00'):
                a('ready',id=o['id'],station='Μπαρ')
                if year==2026:
                    a('pay_item',id=o['id'],line=0,qty=1,method='cash')
                a('settle',table=1,cash=0)
        before=t.read()
        a('reverse',id=2,reason='test')
        after=t.read()
        code="""
const assert=require('node:assert/strict');
const [state,after]=JSON.parse(process.argv[2]);
const row=(x,y)=>x+' '+y, money=x=>x, join=(l,f)=>l.map(f).join(' '),esc=x=>x,unit=x=>'g';
""" + Path('suite.js').read_text() + Path('reports.js').read_text() + """
let f={dish:'Λεμονάδα',operator:'owner',channel:'hall',group:'dish'};
const prior=aggregate(f,'2025-01-01','2025-12-31');
const current=aggregate(f,'2026-01-01','2026-12-31');
assert.deepEqual([prior.sales,prior.netSales,current.sales,current.netSales],[800,645,720,580]);
assert.equal(deltaPct(current.sales,prior.sales),'-10.0%');
assert.equal(current.groups.get(f.dish).qty,2);
assert.equal(current.groups.get(f.dish).net-current.cost,580-state.orders[1].cost-state.orders[2].cost);
assert.match(productivity({}),/2 δελτία · 120/);
assert.equal(aggregate({}).sales,aggregate({}).cash+aggregate({}).card);
Object.assign(state,after);
const reversed=aggregate({operator:'owner',channel:'hall'},'2026-01-01','2026-12-31');
assert.deepEqual([reversed.sales,reversed.netSales,reversed.cash,reversed.card],[360,290,360,0]);
assert.equal(reversed.days.get('2026-05-01'),360);
assert.equal(reversed.cost,current.cost);
assert.equal(aggregate({}).cash+aggregate({}).card,state.shifts[0].cash+state.shifts[0].card);
assert.equal(aggregate({}).netSales,state.netSales);
console.log('Taxable sale, split, discount, station timing, reversal, margins, trend and payments OK');
"""
        subprocess.run(['node','-',json.dumps([before,after],ensure_ascii=False)],input=code,text=True,check=True)
    finally:
        t.doCleanups()


if __name__=='__main__':
    verify()
