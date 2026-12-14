"""Isolated Chromium tests. Storage failures are injected only in the test page."""
import csv
import json
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

KEY = 'cutplan-independent-v01'
OLD = dict(job='架空', units=1, kerf=3, trim=0, minrem=300, dstock='6000',
           parts=[dict(s='S', n='P', l=2000.5, q=1, a=0)],
           specs={'S': dict(stock='6000', mat='M', max=2, b=1, mode='mix')})
ROW = dict(spec='S', mat='M', id='r1', qty=1, len=2500)
DATA = dict(OLD, history=[], inventory=[ROW], aiEnabled=False, reuse=True, priority='work')


def run(page, url):
    errors, dialogs = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))

    cancel = False

    def accept(dialog):
        dialogs.append(dialog.type)
        if cancel and dialog.type == 'confirm':
            dialog.dismiss()
        else:
            dialog.accept()

    page.on('dialog', accept)
    page.set_default_timeout(5000)
    page.add_init_script("""
        const get = Storage.prototype.getItem, set = Storage.prototype.setItem;
        Storage.prototype.getItem = function(k){
          if(window.failRead || sessionStorage.failOnce){
            delete sessionStorage.failOnce;
            throw new DOMException('test','SecurityError');
          }
          return get.call(this,k);
        };
        window.writeAttempts = 0;
        Storage.prototype.setItem = function(k,v){
          if(this === localStorage) window.writeAttempts++;
          if(window.failWrite)throw new DOMException('test','QuotaExceededError');
          return set.call(this,k,v);
        };
        navigator.clipboard.writeText=async text=>{window.copied=text};
    """)
    page.goto(url)

    def seed(data, unreadable=False):
        raw = data if isinstance(data, str) else json.dumps(data)
        page.evaluate('([k,v])=>localStorage.setItem(k,v)', [KEY, raw])
        if unreadable:
            page.evaluate('sessionStorage.failOnce="1"')
        page.reload()
        return raw

    def raw():
        return page.evaluate('k=>localStorage.getItem(k)', KEY)

    def state():
        return json.loads(raw())

    def fail(flag):
        page.evaluate('v=>window.failWrite=v', flag)

    def warning():
        msg = page.inner_text('#storageMessage')
        assert page.is_visible('#storageAlert') and '保存' in msg and '失败' in msg
        assert not page.inner_text('#msg')

    for data in ['{', 'null', dict(DATA, parts=[None]), dict(DATA, history=[None]),
                 dict(DATA, inventory=[ROW, ROW]), DATA]:
        original = seed(data, unreadable=data is DATA)
        assert page.is_visible('#storageAlert')
        page.fill('#job', '変更')
        page.click('#reset')
        assert raw() == original
    page.reload()
    assert page.input_value('#job') == '架空'
    page.evaluate('k=>localStorage.setItem(k,"{")', KEY)
    page.fill('#job', '別画面で変更')
    assert raw() == '{' and page.is_visible('#storageAlert')
    print('PASS read protection and recovery')

    original = seed(OLD)
    fail(True)
    page.fill('#job', '未保存')
    warning()
    assert raw() == original
    fail(False)
    page.click('#retrySave')
    assert state()['job'] == '未保存' and page.is_hidden('#storageAlert')
    print('PASS legacy load and save retry')

    original = seed(DATA)
    for field, value in [('invSpec','S'), ('invMat','M'), ('invLen','900'), ('invQty','1')]:
        page.fill('#'+field, value)
    fail(True)
    page.click('#invAdd')
    warning()
    assert raw() == original and '900mm' not in page.inner_text('#inventory')
    fail(False)
    page.click('#invAdd')
    assert len(state()['inventory']) == 2
    fail(True)
    page.locator('[data-remove]').last.click()
    warning()
    assert len(state()['inventory']) == page.locator('[data-remove]').count() == 2
    fail(False)
    page.locator('[data-remove]').last.click()
    assert state()['inventory'] == [ROW]
    print('PASS inventory add/delete retry')

    original = raw()
    page.click('#finish')
    fail(True)
    for _ in range(2):
        page.click('#remCommit')
        warning()
        assert raw() == original and page.is_enabled('#finish')
        assert '2500mm' in page.inner_text('#inventory') and page.is_visible('#pl0')
        assert page.locator('[data-load]').count() == 0
    fail(False)
    page.click('#remCommit')
    page.reload()
    done = state()
    assert len(done['history']) == len(done['inventory']) == 1
    assert done['inventory'][0]['len'] == 496.5 and done['inventory'][0]['qty'] == 1
    assert not done['parts'] and page.is_disabled('#finish') and page.is_hidden('#storageAlert')
    print('PASS finish retry exactly once')

    fail(True)
    page.click('[data-load]')
    warning()
    assert state() == done and not page.locator('#pl0').count()
    fail(False)
    page.click('[data-load]')
    page.uncheck('#reuse')
    original = raw()
    before = state()

    def unchanged():
        assert raw() == original
        assert page.input_value('#job') == before['job']
        assert page.input_value('#pn0') == before['parts'][0]['n']
        assert float(page.input_value('#pl0')) == before['parts'][0]['l']

    dialogs.clear()
    writes = page.evaluate('window.writeAttempts')
    page.click('#reset')
    assert dialogs == ['alert'] and page.evaluate('window.writeAttempts') == writes
    unchanged()
    page.reload()
    unchanged()
    print('PASS empty sample warns without saving')

    # Inject only into the test response. The application ships without sample dimensions.
    def fixture(route):
        html = (Path(__file__).resolve().parents[1] / 'index.html').read_text()
        html = html.replace('const SAMPLE=[];', 'const SAMPLE=[["S","TEST",123.5,2,0]];')
        route.fulfill(content_type='text/html; charset=utf-8', body=html)

    page.route(url, fixture, times=2)
    page.reload()
    dialogs.clear()
    cancel = True
    page.click('#reset')
    cancel = False
    assert dialogs == ['confirm'] and page.evaluate('window.writeAttempts') == 0
    unchanged()
    page.reload()
    unchanged()
    print('PASS sample cancellation and reload')

    fail(True)
    page.click('#reset')
    warning()
    unchanged()
    fail(False)
    dialogs.clear()
    page.click('#reset')
    assert dialogs == ['confirm']
    expected = dict(before, job='450Dシートレッグ台車',
                    parts=[dict(s='S', n='TEST', l=123.5, q=2, a=0)])
    assert state() == expected
    page.reload()
    assert state() == expected and page.is_hidden('#storageAlert')
    assert page.input_value('#job') == expected['job']
    assert page.input_value('#pn0') == 'TEST' and page.input_value('#pl0') == '123.5'
    assert not page.is_checked('#aiToggle') and not page.is_checked('#reuse')
    assert page.input_value('#priority') == 'work'
    assert page.locator('[data-load]').count() == page.locator('[data-remove]').count() == 1
    print('PASS sample reset and reload')

    def restore(data):
        dialogs.clear()
        page.set_input_files('#restore', dict(name='test.json', mimeType='application/json',
                                              buffer=json.dumps(data).encode()))
        page.wait_for_function("document.querySelector('#restore').value===''")
        for _ in range(100):
            if dialogs:
                break
            page.wait_for_timeout(10)

    original = raw()
    for invalid in [dict(DATA, parts=[None]), dict(DATA, history=[None]),
                    dict(DATA, inventory=[ROW, ROW]), dict(DATA, specs={'S': None}),
                    dict(DATA, history=[dict(snapshot=dict(OLD, parts=[None]), report='')])]:
        restore(invalid)
        assert dialogs == ['alert'] and raw() == original
    fail(True)
    restore(OLD)
    warning()
    assert dialogs == ['confirm'] and raw() == original
    fail(False)
    with page.expect_navigation():
        restore(OLD)
    assert state() == OLD and page.is_visible('#pl0')
    print('PASS invalid backup rejection and legacy restore')

    seed(dict(OLD, parts=[dict(s='S', n='P', l=4000, q=53, a=0)]))
    labels = page.locator('#out .tag').all_text_contents()
    page.click('#cp')
    copied = page.evaluate('window.copied')
    with page.expect_download() as html:
        page.click('#dlhtml')
    report = html.value.path().read_text()
    with page.expect_download() as dl:
        page.click('#dlcsv')
    with dl.value.path().open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.reader(file))[1:]
    for i, label in [(0,'A'), (25,'Z'), (26,'AA'), (27,'AB'), (51,'AZ'), (52,'BA')]:
        assert labels[i] == 'パターン'+label and rows[i][2] == label
        assert 'パターン'+label+'</b>' in report and '  '+label+'：' in copied
    page.click('#finish')
    page.click('#remCommit')
    assert 'パターンBA</b>' in state()['history'][0]['report']
    assert not errors, errors
    print('PASS UI, clipboard, HTML, CSV labels A/Z/AA/AB/AZ/BA')


if __name__ == '__main__':
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        run(browser.new_page(), f'http://127.0.0.1:{server.server_port}/')
        browser.close()
        server.shutdown()
