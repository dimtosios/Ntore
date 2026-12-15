"""Full demo data on a narrow phone, independent of the user's database."""
import secrets
import shutil
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright
import demo
import server


def exercise(browser, url, password):
    page = browser.new_page(viewport={'width': 360, 'height': 740})
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    page.locator('[name=login]').fill('manager')
    page.locator('[name=password]').fill(password)

    def click(text):
        page.get_by_role('button', name=text, exact=True).click()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    click('Είσοδος')
    page.locator('.floor').wait_for()
    click('Αγορές')
    page.get_by_text('Καταχώριση',exact=True).click()
    page.locator('[name=ref]').fill('Τ-990')
    page.locator('fieldset [name=item]').select_option('Φέτα')
    page.locator('fieldset [name=qty]').fill('1200')
    page.locator('fieldset [name=net]').fill('12.00')
    click('+ Γραμμή')
    page.locator('fieldset [name=qty]').last.fill('1000')
    page.locator('fieldset [name=net]').last.fill('2.00')
    click('Καταχώριση παραστατικού')
    page.locator('summary').filter(has_text='Τ-990').click()
    click('Εκτύπωση')
    assert '15,82' in page.locator('#paper').inner_text()
    assert 'ΜΗ ΦΟΡΟΛΟΓΙΚΟ' in page.locator('#paper').inner_text()
    click('Παραγωγή')
    page.get_by_text('Νέα παραγωγή',exact=True).click()
    page.locator('[name=lot]').fill('DEMO-2')
    page.locator('form:visible [name=qty]').fill('1150')
    page.locator('[name=expiry]').fill('2099-12-31')
    click('Παραγωγή παρτίδας')
    page.get_by_text('Σάλτσα ντομάτας · DEMO-2',exact=False).last.wait_for()
    click('Κρατήσεις')
    page.get_by_text('Στοιχεία παρέας',exact=True).click()
    page.locator('form:visible [name=name]').fill('Δοκιμή')
    click('Κράτηση τραπεζιού')
    party=page.locator('section').filter(has_text='Δοκιμή · Τ1')
    party.get_by_role('button',name='Άφιξη').click()
    click('Τραπέζι 1')
    page.get_by_text('Κράτηση',exact=True).wait_for()
    assert not errors,errors
if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        server.DB = Path(tmp)/'demo.db'
        password = secrets.token_urlsafe()
        demo.seed(password)
        with server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler) as http:
            threading.Thread(target=http.serve_forever,daemon=True).start()
            browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
            try:
                exercise(browser,f'http://127.0.0.1:{http.server_port}',password)
                print('Invoice + print + production + reservation OK')
            finally:
                browser.close()
                http.shutdown()
