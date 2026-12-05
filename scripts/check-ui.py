"""Browser checks: uv run --no-project --with playwright --with pyyaml python scripts/check-ui.py

Uses an isolated temporary site and deterministic proxy fixtures; never scrapes or
changes the project's proxy data. Requires installed Chrome (or Playwright Chromium).
"""
from __future__ import annotations

import functools
import json
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import Config
from src.site import build_site


def fixtures():
    rows = []
    for i in range(63):
        protocol = ['http', 'socks4', 'socks5'][i % 3]
        rows.append({
            'ip': f'192.0.2.{i + 1}', 'port': 8000 + i,
            'address': f'192.0.2.{i + 1}:{8000 + i}', 'protocol': protocol,
            'country_code': ['US', 'DE', 'CN'][i % 3],
            'country': ['United States', 'Germany', 'China'][i % 3],
            'isp': 'Test ISP', 'asn': 'AS64500', 'sources': ['Test source'],
            'kind': 'residential' if i % 2 else 'datacenter',
            'speed_ms': 0 if i == 0 else i * 100,
            'speed_tier': 'unknown' if i == 0 else 'fast' if i < 10 else 'medium' if i < 30 else 'slow',
            'anonymity': 'elite' if i % 2 else 'anonymous',
            'https_capable': protocol == 'http', 'pool': i % 16,
        })
    return rows


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def check(page, base, rows, errors):
    page.goto(base + '/?lang=en&theme=light')
    expect(page.locator('#builder-count')).to_have_text('63')
    expect(page.locator('#proxy-rows tr')).to_have_count(20)
    assert page.locator('.addr').first.inner_text() == rows[1]['address']
    assert not errors, errors

    # HTTPS includes HTTP CONNECT proxies; search and export must agree.
    page.locator('[data-protocol="https"]').click()
    expect(page.locator('#builder-count')).to_have_text('21')
    page.select_option('#build-kind', 'residential')
    page.fill('#search', '192.0.2.1')
    expected = [r for r in rows if r['https_capable'] and r['kind'] == 'residential' and '192.0.2.1' in r['address']]
    expect(page.locator('#builder-count')).to_have_text(str(len(expected)))
    expect(page.locator('#api-strip')).to_be_hidden()
    with page.expect_download() as info:
        page.click('#download-txt')
    downloaded = Path(info.value.path()).read_text().splitlines()
    assert downloaded == [r['protocol'] + '://' + r['address'] for r in expected]
    page.click('#builder-copy')
    assert page.evaluate('window.copiedText').splitlines() == downloaded
    page.select_option('#export-format', 'address')
    page.click('#builder-copy')
    assert page.evaluate('window.copiedText').splitlines() == [r['address'] for r in expected]

    page.click('#share-filters')
    shared = page.evaluate('window.copiedText')
    assert 'q=192.0.2.1' in shared and 'kind=residential' in shared and 'protocol=https' in shared
    page.goto(shared)
    expect(page.locator('#builder-count')).to_have_text(str(len(expected)))
    page.click('#reset-filters')
    expect(page.locator('#builder-count')).to_have_text('63')
    expect(page.locator('#search')).to_have_value('')
    assert 'protocol=' not in page.url and 'q=' not in page.url

    # Selection spans pages and is cleared when the result set changes.
    page.locator('[data-select]').first.check()
    first_key = page.locator('[data-select]').first.get_attribute('data-select')
    page.click('#next-page')
    page.locator('[data-select]').first.check()
    expect(page.locator('#result-heading')).to_have_text('2 selected proxies')
    with page.expect_download() as info:
        page.click('#download-json')
    selected = json.loads(Path(info.value.path()).read_text())
    assert len(selected) == 2 and all('_search' not in r for r in selected)
    assert selected[0]['protocol'] + '://' + selected[0]['address'] == first_key
    page.click('#select-page')
    expect(page.locator('#result-heading')).to_have_text('21 selected proxies')
    page.click('#clear-selection')
    page.locator('[data-select]').first.check()
    page.fill('#search', 'no-such-proxy')
    expect(page.locator('#builder-count')).to_have_text('0')
    expect(page.locator('#download-txt')).to_be_disabled()
    expect(page.locator('#download-json')).to_be_disabled()
    expect(page.locator('#builder-copy')).to_be_disabled()
    expect(page.locator('#clear-selection')).to_be_hidden()
    page.click('[data-action="reset"]')
    expect(page.locator('#download-txt')).to_be_enabled()

    # Sorting works via keyboard, and unknown latency stays last.
    page.locator('th[data-sort="speed_ms"] button').focus()
    page.keyboard.press('Enter')
    assert page.locator('.addr').first.inner_text() == rows[-1]['address']
    page.select_option('#page-size', '100')
    expect(page.locator('#proxy-rows tr')).to_have_count(63)
    assert page.locator('.addr').last.inner_text() == rows[0]['address']
    page.locator('[data-preset="fast"]').click()
    expect(page.locator('#builder-count')).to_have_text('9')
    page.click('#advanced-toggle')
    page.select_option('#build-anonymity', 'elite')
    expect(page.locator('#builder-count')).to_have_text('5')
    page.click('#reset-filters')
    page.click('[data-country="DE"]')
    expect(page.locator('#build-country')).to_have_value('DE')
    expect(page.locator('#builder-count')).to_have_text('21')
    expect(page.locator('#builder-link')).to_have_text('api/v1/country/DE.txt')

    # Theme and language switches each take effect immediately and survive reload.
    page.click('[data-theme-toggle]')
    expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
    page.click('#lang-toggle')
    expect(page.locator('html')).to_have_attribute('lang', 'zh-CN')
    page.reload()
    expect(page.locator('#builder-count')).to_have_text('21')
    expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
    expect(page.locator('html')).to_have_attribute('lang', 'zh-CN')

    # Failure, retry, empty data, and stale action prevention.
    page.route('**/api/v1/all.json', lambda route: route.fulfill(status=503, body='unavailable'))
    page.click('#refresh-data')
    expect(page.locator('[data-action="retry"]')).to_be_visible()
    expect(page.locator('#download-txt')).to_be_disabled()
    page.click('#lang-toggle')
    expect(page.locator('[data-action="retry"]')).to_be_visible()
    page.unroute('**/api/v1/all.json')
    page.click('[data-action="retry"]')
    expect(page.locator('#builder-count')).to_have_text('21')
    page.route('**/api/v1/all.json', lambda route: route.fulfill(json={'proxies': []}))
    page.click('#refresh-data')
    expect(page.locator('#builder-count')).to_have_text('0')
    expect(page.locator('#proxy-rows')).to_contain_text('No proxies in this snapshot')
    page.unroute('**/api/v1/all.json')
    page.click('#refresh-data')
    expect(page.locator('#builder-count')).to_have_text('21')

    # All pages remain usable at narrow widths in both languages and themes.
    for path in ['index.html', 'pool.html?key=test-user', 'api.html']:
        for width in [1440, 768, 390, 320]:
            page.set_viewport_size({'width': width, 'height': 900})
            page.goto(base + '/' + path, wait_until='networkidle')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (path, width)
            expect(page.locator('.nav [aria-current="page"]')).to_have_count(1)
            expect(page.locator('.nav a[href="index.html"]')).to_be_visible()
            missing = page.evaluate("[...document.querySelectorAll('[data-i18n]')].filter(el => I18N.t(el.dataset.i18n) === el.dataset.i18n).map(el => el.dataset.i18n)")
            assert not missing, missing
            page.click('#lang-toggle')
            page.click('[data-theme-toggle]')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (path, width, 'toggled')

    # Pool key submission via Enter preserves the user's language and theme.
    page.set_viewport_size({'width': 1440, 'height': 1000})
    page.goto(base + '/pool.html?key=test-user&lang=zh&theme=light', wait_until='networkidle')
    page.fill('#pool-key-input', 'another-key')
    page.press('#pool-key-input', 'Enter')
    expect(page.locator('#pool-key-display')).to_have_text('another-key')
    assert 'lang=zh' in page.url and 'theme=light' in page.url
    page.evaluate('PSPM.copyText = async () => false')
    page.click('#copy-pool-list')
    expect(page.locator('#toast')).to_contain_text('复制失败')
    assert not errors, errors


def main():
    with tempfile.TemporaryDirectory(prefix='pspm-ui-test-') as directory:
        output = Path(directory)
        build_site(Config(root=ROOT, docs_dir=str(output)), '2026-12-05T08:00:00Z')
        api = output / 'api/v1'
        api.mkdir(parents=True)
        rows = fixtures()
        pools = [{'id': n, 'pad': f'{n:02}', 'total': len([r for r in rows if r['pool'] == n]), 'countries': {'US': 1}, 'residential': 2} for n in range(16)]
        data = {'all.json': {'proxies': rows}, 'meta.json': {'total': len(rows), 'generated_at': '2026-12-05T08:00:00Z', 'sources': {'ok': 2, 'total': 3}, 'pools': pools}, 'pools.json': {'pools': pools}}
        for n in range(16):
            data[f'pools/{n:02}.json'] = {'proxies': [r for r in rows if r['pool'] == n]}
            folder = api / f'pools/{n:02}'
            folder.mkdir(parents=True)
            (folder / 'all.txt').write_text('\n'.join(r['protocol'] + '://' + r['address'] for r in rows if r['pool'] == n))
        for name, value in data.items():
            (api / name).write_text(json.dumps(value), encoding='utf-8')
        server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=directory))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(channel='chrome', headless=True)
                except Exception:
                    browser = p.chromium.launch(headless=True)
                context = browser.new_context(viewport={'width': 1440, 'height': 1000}, locale='en-US')
                context.add_init_script("Object.defineProperty(navigator, 'clipboard', {value:{writeText: async text => {window.copiedText = text;}}}); localStorage.setItem('pspm_key', 'test-user');")
                page = context.new_page()
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                check(page, f'http://127.0.0.1:{server.server_port}', rows, errors)
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
    print('PASS: filters, HTTPS, copy, TXT/JSON exports, selection, sharing, sorting, pagination, empty/error/retry, theme, language, pool controls and responsive navigation.')


if __name__ == '__main__':
    main()
