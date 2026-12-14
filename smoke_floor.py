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
    assert page.locator('.tile').count() == 50
    page.get_by_label('Αριθμός τραπεζιού').fill('24')
    assert page.locator('.floor .tile:visible').count() == 1
    page.get_by_label('Αριθμός τραπεζιού').fill('')
    page.get_by_label('Κατάσταση', exact=True).select_option('occupied')
    assert page.locator('.floor .tile:visible').count() == 4
    click('Λίστα')
    assert page.locator('.floor.compact .tile:visible').count() == 4
    click('Σκούρα εμφάνιση')
    page.reload()
    page.locator('.floor.compact').wait_for()
    assert page.locator('html').get_attribute('data-theme') == 'dark'
    click('Φωτεινή εμφάνιση')
    click('Πλέγμα')
    click('Βεράντα')
    assert page.locator('.tile').count() == 15
    page.get_by_text('Τραπέζι 24', exact=True).click()
    click('Ξεκίνα τώρα')
    page.locator('.floor').wait_for()
    click('Κουζίνα')
    click('Σχάρα')
    ticket = page.locator('article').filter(has_text='Τραπέζι 24')
    ticket.get_by_role('button',name='Έναρξη').click()
    ticket.get_by_text('Σε παρασκευή').wait_for()
    ticket.get_by_role('button',name='Έτοιμο').click()
    ticket.wait_for(state='detached')
    click('Ταμείο')
    bill = page.locator('article').filter(has_text='Τραπέζι 48')
    bill.get_by_text('Ισόποσα ανά άτομο',exact=False).click()
    bill.locator('[name=method]').last.select_option('card')
    bill.get_by_role('button',name='Κλείσιμο με διαχωρισμό').click()
    bill.wait_for(state='detached')
    page.get_by_role('button',name='Εκτύπωση • Μη φορολογικό').first.click()
    assert 'Άτομο 2 · Κάρτα' in page.locator('#paper').text_content()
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
                print('50 tables + held course + station + split OK')
            finally:
                browser.close()
                http.shutdown()
