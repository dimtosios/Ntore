"""Optional UI check with Playwright, isolated database and two independent devices."""
import shutil
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright
import server
import sqlite3
import secrets
import access


def exercise(browser, url, password):
    phone = browser.new_page(viewport={'width': 360, 'height': 740})
    bar = browser.new_page(viewport={'width': 1024, 'height': 768})
    errors = []
    for page in [phone, bar]:
        page.set_default_timeout(7000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(url)
        page.locator('[name=login]').fill('chef' if page == bar else 'admin')
        page.locator('[name=password]').fill(password)
        page.get_by_role('button', name='Είσοδος').click()
        page.locator('#account button').wait_for()

    def click(name, page=phone):
        page.get_by_role('button', name=name).first.click()
        if name=='Έξοδος':
            page.locator('[name=login]').wait_for()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    assert bar.get_by_role('button', name='Αποθήκη').count() == 0
    click('Βάρδια')
    click('Άνοιγμα βάρδιας')
    phone.get_by_text('Αναμενόμενα στο συρτάρι').wait_for()
    click('Ρυθμίσεις')
    phone.locator('[name=title]').fill('Ντορέ • Αυλή')
    phone.locator('[name=tables]').fill('8')
    click('Αποθήκευση')
    phone.locator('strong').get_by_text('Ντορέ • Αυλή').wait_for()
    click('Μενού')
    for key, value in {'name': 'Ψωμάκι', 'price': '2.50', 'qty0': '10', 'station': 'Πάσο'}.items():
        phone.locator('[name='+key+']').fill(value)
    click('Αποθήκευση')
    phone.locator('[name=name][readonly]').wait_for()
    click('Σάλα')
    assert phone.locator('.tile').count() == 8
    click('Τραπέζι 3')
    click('Ψωμάκι')
    click('Λεμονάδα')
    click('Αποστολή στην κουζίνα')
    phone.get_by_text('Στην κουζίνα', exact=True).wait_for()
    click('Κουζίνα', bar)
    click('Μπαρ', bar)
    bar.locator('article').get_by_text('1 × Λεμονάδα').wait_for()
    assert 'Ψωμάκι' not in bar.locator('main').inner_text()
    click('Έτοιμο', bar)
    bar.get_by_text('Δεν υπάρχουν εκκρεμή δελτία.').wait_for()
    click('Κουζίνα')
    phone.locator('article').get_by_text('1 × Λεμονάδα').wait_for(state='hidden')
    click('Έτοιμο')
    phone.get_by_text('Δεν υπάρχουν εκκρεμή δελτία.').wait_for()
    click('Ταμείο')
    phone.get_by_text('Κλείσιμο τραπεζιού', exact=True).click()
    phone.locator('[name=cash]').fill('2')
    click('Δοκιμαστικό κλείσιμο')
    click('Εκτύπωση')
    assert 'ΜΗ ΦΟΡΟΛΟΓΙΚΟ' in phone.locator('#paper').text_content()
    assert '6,50' in phone.locator('#paper').text_content()
    click('Αποθήκη')
    phone.locator('[name=qty]').fill('50')
    phone.locator('[name=reason]').fill('Δοκιμή')
    click('Καταχώριση')
    phone.get_by_text('Φύρα • Δοκιμή', exact=False).wait_for()
    click('Food cost')
    phone.get_by_text('Κόστος ανά μερίδα').wait_for()
    click('Βάρδια')
    phone.locator('[name=counted]').fill('2')
    click('Κλείσιμο βάρδιας')
    phone.get_by_text('Άνοιγμα βάρδιας').wait_for()
    assert '4,50' in phone.locator('main').inner_text()
    click('Έξοδος')
    phone.locator('[name=login]').wait_for()
    assert not errors, errors


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        server.DB = Path(tmp) / 'smoke.db'
        server.init()
        password = secrets.token_urlsafe(16)
        with sqlite3.connect(server.DB) as db:
            access.staff(db, 'admin', 'owner', password)
            access.staff(db, 'chef', 'kitchen', password)
        with server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler) as http:
            threading.Thread(target=http.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
            try:
                exercise(browser, f'http://127.0.0.1:{http.server_port}', password)
                print('PDA + station OK')
            finally:
                browser.close()
                http.shutdown()
