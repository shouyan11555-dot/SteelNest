"""Synthetic cut plans only. Verify individual remnants in isolated Chromium contexts."""
import json
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

KEY = 'cutplan-independent-v01'
OLD = dict(job='old', date='TEST', report='old report', snapshot=dict(parts=[], specs={}))
DATA = dict(job='test', units=1, kerf=3, trim=1, minrem=300.001, dstock='6000',
            parts=[dict(s='A', n='P', l=5000.5, q=5, a=0),
                   dict(s='B', n='Q', l=1000, q=1, a=0)],
            specs={'A': dict(stock='6000', mat='M', b=5, mode='mix', max=5),
                   'B': dict(stock='6000', mat='N', b=1, mode='mix', max=1)},
            inventory=[dict(spec='B', mat='N', len=1800, qty=2, id='original'),
                       dict(spec='B', mat='other', len=1200, qty=1, id='other')],
            history=[OLD])


def run(browser, url, width):
    context = browser.new_context(viewport={'width': width, 'height': 780},
                                  has_touch=width < 500, is_mobile=width < 500)
    page = context.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script("""
        const write = Storage.prototype.setItem;
        window.attempts=0;
        Storage.prototype.setItem=function(k,v){
            window.attempts++;
            if(window.fail)throw new DOMException('test','QuotaExceededError');
            write.call(this,k,v);
        };
    """)
    page.goto(url)

    def seed(data):
        page.evaluate('([k,v])=>localStorage.setItem(k,JSON.stringify(v))', [KEY, data])
        page.reload()

    def state():
        return json.loads(page.evaluate('k=>localStorage.getItem(k)', KEY))

    seed(DATA)
    fields = page.locator('#remRows input')
    page.click('#finish')
    assert fields.count() == 6
    assert 'A / M' in page.inner_text('#remRows') and 'B / N' in page.inner_text('#remRows')
    assert '5本' in page.inner_text('#remRows')
    assert [x.input_value() for x in fields.all()] == ['995.5']*5 + ['796']
    assert page.locator('#remReview').evaluate('d=>d.scrollWidth<=d.clientWidth')
    assert page.locator('#remBody').evaluate('d=>d.scrollWidth<=d.clientWidth')
    fields.first.fill('123')
    page.click('#remCancel')
    assert state() == DATA and page.evaluate('window.attempts') == 0
    page.click('#finish')
    assert fields.first.input_value() == '995.5'
    page.keyboard.press('Escape')
    assert page.is_hidden('#remReview') and state() == DATA

    page.click('#finish')
    for bad in ['', '-1', 'NaN', 'invalid', '1e2', '1.0001', '995.501', '6001']:
        fields.first.fill(bad)
        page.click('#remCommit')
        assert page.is_visible('#remReview') and '请输入' in page.inner_text('#remError')
        assert state() == DATA and page.evaluate('window.attempts') == 0
    for i, value in enumerate(['0', '300', '300.001', '789.123']):
        fields.nth(i).fill(value)
    fields.last.fill('796.001')
    page.click('#remCommit')
    assert state() == DATA and page.evaluate('window.attempts') == 0
    fields.last.fill('500.125')
    page.evaluate('window.fail=true')
    page.click('#remCommit')
    assert '保存失败' in page.inner_text('#remError')
    assert state() == DATA and fields.last.input_value() == '500.125'
    page.evaluate('window.fail=false')
    page.click('#remCommit')
    assert page.is_hidden('#remReview') and page.is_disabled('#finish')
    page.evaluate("document.getElementById('remCommit').onclick()")
    assert page.evaluate('window.attempts') == 2
    page.reload()
    result = state()
    assert not result['parts'] and result['history'][1:] == [OLD]
    assert sorted((r['mat'], r['len'], r['qty']) for r in result['inventory']) == [
        ('M', 300.001, 1), ('M', 789.123, 1), ('M', 995.5, 1),
        ('N', 500.125, 1), ('N', 1800, 1), ('other', 1200, 1)]
    a, b = result['history'][0]['remnants']
    assert a['planned'] == 995.5 and a['measured'] == [0, 300, 300.001, 789.123, None]
    assert b['planned'] == 796 and b['measured'] == [500.125]
    page.click('#history summary')
    history = page.inner_text('#history')
    for phrase in ['995.5', '789.123', '計画どおり', '入库', '报废', '500.125']:
        assert phrase in history
    print(f'PASS {width}px individual readings, limits, cancellation, retry, history')

    messages = []

    def accept(dialog):
        messages.append(dialog.type)
        dialog.accept()

    page.on('dialog', accept)
    with page.expect_download() as backup:
        page.click('#backup')
    backup_path = backup.value.path()
    seed(DATA)
    broken = json.loads(backup_path.read_text())
    broken['history'][0]['remnants'][0]['measured'][0] = 995.501
    with page.expect_event('dialog'):
        page.set_input_files('#restore', dict(name='test.json', mimeType='application/json',
                                             buffer=json.dumps(broken).encode()))
    assert messages == ['alert'] and state() == DATA
    with page.expect_navigation():
        page.set_input_files('#restore', backup_path)
    assert state() == result and page.is_visible('#history summary')
    print(f'PASS {width}px mixed legacy and measured backup round trip')

    seed(dict(DATA, minrem=0))
    page.click('#finish')
    fields.last.fill('0')
    page.click('#remCommit')
    assert [(r['len'], r['qty']) for r in state()['inventory']] == [
        (1800, 1), (1200, 1), (995.5, 5)]
    seed(dict(DATA, minrem=0, parts=[dict(s='A', n='X', l=5996, q=5, a=0)]))
    assert '端材 0（保管）' not in page.inner_text('#out')
    page.click('#finish')
    assert fields.first.input_value() == '0'
    fields.first.fill('0.001')
    page.click('#remCommit')
    assert page.is_visible('#remReview') and state()['inventory'] == DATA['inventory']
    fields.first.fill('0')
    page.click('#remCommit')
    assert state()['inventory'] == DATA['inventory']
    assert state()['history'][0]['remnants'][0]['planned'] == 0
    assert not errors, errors
    context.close()
    print(f'PASS {width}px grouped planned lengths and zero discard at minimum zero')


if __name__ == '__main__':
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        for width in (1280, 390):
            run(browser, f'http://127.0.0.1:{server.server_port}/', width)
        browser.close()
        server.shutdown()
