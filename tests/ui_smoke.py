"""Use Playwright and system Chromium against an isolated local server."""
import csv
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
from threading import Thread

from playwright.sync_api import sync_playwright


def check(browser, url, width):
    context = browser.new_context(viewport={'width': width, 'height': 844})
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url)
    page.evaluate("""localStorage.setItem('cutplan-independent-v01', JSON.stringify({
        units:1, parts:[{s:'角管',n:'部件',l:2000.5,q:2,a:0}], specs:{},
        trim:0, kerf:3, minrem:300, job:'旧データ', history:[], inventory:[]
    }))""")
    page.reload()
    assert '切断 2回' in page.inner_text('#sum')
    actions = ['#dlhtml', '#cp', '#dlcsv', '#finish']
    assert all(page.is_disabled(button) for button in actions)
    assert page.is_visible('#materialWarning')
    page.fill('#sa0', 'TEST-M')
    assert all(page.is_enabled(button) for button in actions)
    assert page.is_hidden('#materialWarning')
    with page.expect_download() as download:
        page.click('#dlcsv')
    with download.value.path().open(encoding='utf-8-sig', newline='') as file:
        row = list(csv.reader(file))[1]
    assert row[6] == '2' and row[-1] == '1993' and '部件' in row[7]
    page.fill('#pl0', '5997.001')
    assert page.is_disabled('#dlhtml') and page.is_disabled('#finish')
    page.fill('#pl0', '2000.125')
    page.reload()
    assert '2000.125' in page.inner_text('#out')
    page.on('dialog', lambda dialog: dialog.accept())
    page.click('#finish')
    page.click('#remCommit')
    assert '1993.75' in page.inner_text('#inventory')
    assert not errors, errors
    context.close()
    print(f'PASS {width}px')


if __name__ == '__main__':
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        for width in (390, 1280):
            check(browser, f'http://127.0.0.1:{server.server_port}/', width)
        browser.close()
        server.shutdown()
