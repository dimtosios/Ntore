"""Simulate a desktop manager and phone on two different network origins."""
import threading
import shutil
from playwright.sync_api import sync_playwright
from wifi_demo import training, detect


def check(browser, http):
    pc = browser.new_page(viewport={'width': 1280, 'height': 850})
    phone = browser.new_page(viewport={'width': 360, 'height': 780}, is_mobile=True, has_touch=True)
    for page in [pc,phone]:
        page.set_default_timeout(12000)
    pc.goto(f'http://{http.authority}/connect#{http.pair}')
    pc.locator('#qr svg').wait_for()
    with pc.expect_popup() as popup:
        pc.get_by_text('Διαχείριση στον υπολογιστή').click()
    office = popup.value
    office.set_default_timeout(12000)
    office.locator('.floor .tile').first.wait_for()
    office.get_by_role('button',name='Κουζίνα',exact=True).click()
    office.get_by_role('button',name='Μπαρ',exact=True).click()
    url = pc.locator('#address').inner_text()
    assert phone.request.get(url+'connect').status == 404
    assert phone.request.post(url+'login',data={'login':'manager','password':http.manager_password}).status == 401
    phone.goto(url+'#training='+pc.locator('#code').inner_text())
    phone.locator('.floor .tile').first.wait_for()
    assert phone.url == url
    assert phone.locator('nav button').count() == 1
    phone.locator('[data-number="1"]').tap()
    phone.get_by_text('Λεμονάδα',exact=True).tap()
    phone.get_by_role('button',name='Αποστολή στην κουζίνα').tap()
    table = phone.locator('[data-number="1"]')
    table.get_by_text('Στην κουζίνα',exact=True).wait_for()
    ticket = office.locator('article').filter(has_text='Τραπέζι 1 ·')
    ticket.get_by_role('button',name='Έτοιμο').click()
    table.get_by_text('Έτοιμο',exact=True).wait_for()
    office.get_by_role('button',name='Ταμείο',exact=True).click()
    bill = office.locator('article').filter(has_text='Τραπέζι 1 ·')
    bill.get_by_text('Κλείσιμο τραπεζιού',exact=True).click()
    bill.get_by_role('button',name='Δοκιμαστικό κλείσιμο').click()
    table.get_by_text('Ελεύθερο',exact=True).wait_for()


if __name__ == '__main__':
    with training(detect(),0) as http, sync_playwright() as pw:
        threading.Thread(target=http.serve_forever,daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-proxy-server'])
        try:
            check(browser,http)
            print('LAN: order, ready, closed, permissions OK')
        finally:
            browser.close()
            http.shutdown()
