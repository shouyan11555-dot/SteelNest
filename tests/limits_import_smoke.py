"""Exercise equipment limits and local text imports with synthetic data only."""
import json
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

KEY = 'cutplan-independent-v01'
CFG = dict(stock='6000', mat='M', max=2, b=1, mode='mix', rem='500')
BASE = dict(job='TEST', units=1, kerf=3, trim=0, minrem=300, dstock='6000',
            parts=[dict(s='S', n='P', l=2000, q=6, a=0)], specs={'S': CFG})
ROW = dict(spec='□99', length=333, qty=2, material='A')


def run(page, url):
    errors, alerts, downloads = [], [], []

    def accept(dialog):
        if dialog.type == 'alert':
            alerts.append(dialog.message)
        dialog.accept()

    page.on('dialog', accept)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('download', lambda d: downloads.append(d))
    page.set_default_timeout(4000)
    page.goto(url)

    def seed(data):
        page.evaluate('([k,v])=>localStorage.setItem(k,JSON.stringify(v))', [KEY, data])
        page.reload()

    def state():
        return json.loads(page.evaluate('k=>localStorage.getItem(k)', KEY))

    def reject(button, zh):
        before = state()
        alerts.clear()
        page.click(button)
        assert len(alerts) == 1 and zh in alerts[0], alerts
        assert state() == before

    seed(BASE)
    for selector, bad in [('#sb0', '6'), ('#sb0', '0'), ('#sx0', '0'),
                          ('#sx0', '101'), ('#sb0', '101'), ('#sb0', '1.5'),
                          ('#sx0', '1.5'), ('#sb0', ''), ('#sx0', '')]:
        page.fill('#sb0', '1')
        page.fill('#sx0', '2')
        page.fill(selector, bad)
        for action in ['[data-opt]', '#optall']:
            page.click(action)
            assert page.input_value(selector) == bad
            assert '设备上限' in page.inner_text('#sum')
            assert not page.locator('#out .pat').count()
            assert all(page.is_disabled(b) for b in ('#cp', '#dlcsv', '#dlhtml', '#finish'))
    for n in [1, 2, 100]:
        page.fill('#sx0', str(n))
        page.fill('#sb0', str(n))
        assert page.is_enabled('#finish')
        page.click('#optall')
        assert 1 <= int(page.input_value('#sb0')) <= n
    seed(dict(BASE, specs={'S': dict(b=6, mat='M')}))
    assert page.input_value('#sx0') == '6' and page.is_enabled('#finish')
    print('PASS manual limits, optimizer, output gates, legacy defaults')

    for maximum, bundle in [(6, 6), (2, 6), (101, 1), (1.5, 1)]:
        snapshot = dict(BASE, specs={'S': dict(CFG, max=maximum, b=bundle)})
        seed(dict(BASE, history=[dict(snapshot=snapshot, report='TEST')]))
        reject('[data-load]', '设备上限')
        reject('[data-sheet]', '设备上限')
        assert not downloads
    snapshot = dict(BASE, specs={'S': dict(CFG, max=6, b=2)})
    seed(dict(BASE, history=[dict(snapshot=snapshot, report='TEST')]))
    page.click('[data-load]')
    assert state()['specs']['S']['max'] == 2
    print('PASS history reload and report limits')

    def field(key, i=0):
        return page.locator(f'#imp [data-k="{key}"][data-i="{i}"]')

    def ai(*rows):
        page.fill('#aiResult', json.dumps(rows))
        page.click('#aiImport')
        for i in range(len(rows)):
            field('use', i).check()

    seed(BASE)
    ai(ROW)
    assert field('material').input_value() == 'A'
    reject('#impapp', '核对')
    field('verified').check()
    field('material').fill('B')
    assert not field('verified').is_checked()
    reject('#impapp', '核对')
    field('verified').check()
    page.click('#impapp')
    page.reload()
    assert state()['specs']['□99']['mat'] == 'B' and state()['specs']['S'] == CFG
    assert page.input_value('#sa1') == 'B'
    print('PASS explicit material review and persistence')

    for bad in [dict(ROW, material=None), dict(ROW, qty=None), dict(ROW, qty=0.5),
                dict(spec='S', length=333)]:
        ai(bad)
        field('verified').check()
        reject('#impadd', '核对')
    ai(dict(ROW, spec='T'), dict(ROW, spec='T', material='B'))
    for i in range(2):
        field('verified', i).check()
    reject('#impapp', '不同项目')
    reject('#impadd', '不同项目')
    field('use', 1).uncheck()
    page.click('#impapp')
    assert state()['specs']['T']['mat'] == 'A'
    ai(dict(ROW, spec='S'))
    field('verified').check()
    reject('#impadd', '不同项目')
    reject('#impapp', '不同项目')
    field('material').fill('M')
    field('verified').check()
    page.click('#impapp')
    assert state()['specs']['S'] == CFG
    print('PASS missing data, conflicts, selected rows and existing settings')

    seed(BASE)
    page.fill('#ocrText', '1.5 □55-1200\nFB t3×30-900\n2 □55-1200')
    page.click('#parseOCR')
    assert [field('qty', i).input_value() for i in range(3)] == ['', '', '2']
    page.fill('#ocrText', '□55 1200')
    page.click('#parseOCR')
    assert not field('qty').input_value() and not field('material').input_value()
    field('use').check()
    field('verified').check()
    reject('#impapp', '核对')
    field('material').fill('TEST')
    field('qty').fill('3')
    reject('#impapp', '核对')
    field('verified').check()
    page.click('#impadd')
    assert state()['specs']['□55']['mat'] == 'TEST' and state()['parts'][0]['q'] == 3
    page.click('#add')
    page.fill('#ps1', '□77')
    assert not page.input_value('#sa1') and '候補' in page.get_attribute('#sa1', 'placeholder')
    old = dict(snapshot=dict(BASE, specs={'S': dict(CFG, mat='')}), report='OLD')
    inventory = [dict(spec='S', mat='M', id='old', len=900, qty=1)]
    seed(dict(BASE, inventory=inventory, history=[old]))
    reject('[data-sheet]', '材质')
    page.click('#add')
    page.fill('#ps1', '□77')
    page.fill('#pn1', 'TEST-P')
    page.fill('#pl1', '500')
    assert not page.input_value('#sa1')
    actions = ['#dlhtml', '#cp', '#dlcsv', '#finish']
    for mat in ['', '　 ', '不明', '材質未確認', '未知', '待确认', 'UNKNOWN', '？', 'N/A']:
        page.fill('#sa1', mat)
        warning = page.inner_text('#materialWarning')
        assert '□77' in warning and '概算' in warning and '材质' in warning
        assert page.locator('#out .pat').count() >= 2
        assert all(page.is_disabled(button) for button in actions)
        page.evaluate("document.getElementById('finish').onclick()")
        assert state()['inventory'] == inventory and state()['history'] == [old]
    page.reload()
    assert page.is_disabled('#finish')
    page.fill('#invMat', '不明')
    reject('#invAdd', '余料材质')
    page.fill('#sa1', 'TEST-M')
    assert all(page.is_enabled(button) for button in actions)
    assert page.is_hidden('#materialWarning')
    page.click('#finish')
    page.click('#remCommit')
    page.reload()
    saved = state()
    assert saved['history'][1:] == [old] and len(saved['history']) == 2
    assert any(r['spec'] == '□77' and r['mat'] == 'TEST-M' for r in saved['inventory'])
    assert all(r['mat'] in ('M', 'TEST-M') for r in saved['inventory'])
    print('PASS material hold, unchanged stock/history and recovery')
    assert not errors, errors
    print('PASS OCR missing fields, manual corrections and suggestion-only material')


if __name__ == '__main__':
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        run(browser.new_page(), f'http://127.0.0.1:{server.server_port}/')
        browser.close()
        server.shutdown()
