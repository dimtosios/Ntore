"""Isolated browser acceptance. Each mutation is verified from a new DB read."""
import tempfile,threading,shutil,secrets
from pathlib import Path
from playwright.sync_api import sync_playwright
import demo,server


def check(browser,url,password):
    phone=browser.new_page(viewport={'width':360,'height':800})
    errors=[]
    phone.on('pageerror',lambda e: errors.append(str(e)))
    phone.set_default_timeout(5000)
    phone.goto(url)
    phone.locator('[name=login]').fill('manager')
    phone.locator('[name=password]').fill(password)
    def click(text,exact=True):
        phone.get_by_role('button',name=text,exact=exact).first.click()
        assert not errors,errors
    def tab(text):
        click(text)
        assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth'),text
    def fill(name,v):
        phone.locator(f'[name={name}]:visible').first.fill(str(v))
    def submit(name):
        revision=server.transact()['revision']
        click(name)
        phone.wait_for_function('rev=>state.revision>rev && !busy',arg=revision)
        return server.transact()
    click('Είσοδος')
    phone.locator('.floor').wait_for()
    tab('Τιμολόγηση')
    for n,code,vat in [('Χωριάτικη','S',13),('Λεμονάδα','D',24)]:
        phone.locator('[name=dish]:visible').first.select_option(n)
        fill('code',code)
        fill('vat',vat)
        submit('Εφαρμογή ρυθμίσεων')
    tab('Σάλα')
    phone.locator('[data-number="1"]').click()
    phone.get_by_text('Κωδικός ή βάρος').click()
    fill('sku','S')
    click('Προσθήκη με κωδικό')
    click('Λεμονάδα',False)
    phone.get_by_text('Θέση και οδηγία').first.click()
    fill('instruction','Χωρίς κρεμμύδι')
    fill('seat',1)
    def disconnect(route):
        assert route.fetch().ok
        route.abort()
    phone.route('**/action',disconnect,times=1)
    click('Αποστολή στην κουζίνα')
    phone.get_by_role('button',name='Επανάληψη').click()
    phone.locator('.floor').wait_for()
    phone.wait_for_function('!sessionStorage.pending && !busy')
    assert len(server.transact()['orders'])==7
    phone.locator('[data-number="1"]').click()
    click('Λεμονάδα',False)
    assert len(submit('Αποστολή στην κουζίνα')['orders'])==8
    print('A B J: mobile + two rounds + code + response loss OK')
    tab('Κουζίνα')
    assert 'Χωρίς κρεμμύδι' in phone.locator('main').inner_text()
    for _ in range(3):
        ticket=phone.locator('article').filter(has_text='Τραπέζι 1 ·').first
        old=server.transact()['revision']
        ticket.get_by_role('button',name='Έτοιμο').click()
        phone.wait_for_function('r=>state.revision>r && !busy',arg=old)
    tab('Ταμείο')
    t=phone.locator('article').filter(has_text='Τραπέζι 1 · #7')
    t.get_by_text('Κλείσιμο τραπεζιού',exact=True).click()
    assert submit('Δοκιμαστικό κλείσιμο')['sales']==3250
    phone.locator('main .row').filter(has_text='Τραπέζι 1 · #7').last.get_by_role('button',name='Εκτύπωση • Μη φορολογικό').click()
    paper=phone.locator('#paper').inner_text()
    assert all(v in paper for v in ['ΦΠΑ 13%','ΦΠΑ 24%','17,00','ΜΗ ΦΟΡΟΛΟΓΙΚΟ']),paper
    print('C D: station completion + print OK')
    tab('Αγορές')
    assert 'Κρητικό Περιβόλι' in phone.locator('main').inner_text()
    phone.locator('summary').filter(has_text='ΕΠ-01').click()
    assert 'διαφορά τιμής' in phone.locator('main').inner_text()
    tab('Παραγωγή')
    assert 'Ιχνηλασιμότητα' in phone.locator('main').inner_text()
    phone.get_by_text('Νέα παραγωγή',exact=True).click()
    fill('lot','TEST-7')
    fill('qty',1100)
    fill('expiry','2099-12-31')
    assert submit('Παραγωγή παρτίδας')['production'][-1]['qty']==1100
    print('E F: documents + yield OK')
    tab('Διανομή')
    phone.locator('[name=channel]').select_option('delivery')
    for k,v in [('customer','Μαρία'),('phone','123'),('address','Ακτή 12'),('zone','Λιμάνι'),('d0',1)]:
        fill(k,v)
    x=submit('Αποστολή για παρασκευή')['orders'][-1]
    fill('id',x['id'])
    fill('courier','Διανομέας')
    assert submit('Ανάθεση')['orders'][-1]['dispatch']['courier']=='Διανομέας'
    phone.get_by_role('button',name='Εκτύπωση διαδρομής').click()
    assert 'Ακτή 12' in phone.locator('#paper').inner_text()
    tab('Δίκτυο')
    fill('company','Β')
    fill('title','Δεύτερο')
    assert submit('Δημιουργία')['network']['2']['sales']==0
    submit('Επιλογή')
    assert phone.evaluate("state.site==='2' && !state.shiftOpen")
    submit('Επιλογή')
    print('G H: delivery + separate store OK')
    tab('Αναφορές')
    phone.locator('[name=dish]').select_option('Λεμονάδα')
    fill('previous','2000-01-01')
    fill('until','2000-12-31')
    click('Εφαρμογή φίλτρων')
    click('Αποθήκευση προβολής')
    assert phone.evaluate("aggregate(filtersReport).sales===1600")
    assert 'μηδενική βάση' in phone.locator('#report').inner_text()
    phone.locator('[name=dish]').select_option('')
    click('Εφαρμογή φίλτρων')
    click('Ανάκληση προβολής')
    assert phone.locator('[name=dish]').input_value()=='Λεμονάδα'
    click('Εκτύπωση')
    assert '16,00' in phone.locator('#paper').inner_text()
    with phone.expect_download() as save:
        click('CSV πωλήσεων')
    assert save.value.path().read_text(encoding='utf-8-sig').count('Λεμονάδα')==3
    assert not errors,errors
    print('I: reports + saved view + CSV OK')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        server.DB=Path(tmp)/'temporary.db'
        password=secrets.token_urlsafe()
        demo.seed(password)
        with server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler) as http:
            threading.Thread(target=http.serve_forever,daemon=True).start()
            browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
            try:
                check(browser,f'http://127.0.0.1:{http.server_port}',password)
            finally:
                browser.close()
                http.shutdown()
