"""Render real HA Lovelace in Chromium and exercise synthetic manual controls.

Requires Playwright in the invoking Python environment and an isolated HA 2026.12.4
Python environment (--ha-python). No credentials or real devices are used.
"""
import argparse
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright


def check_browser(base, password, executable, screenshots):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable, headless=True)
        try:
            page = browser.new_page(viewport={'width': 1400, 'height': 900})
            # Stay strictly on the isolated HA server.
            page.route('**/*', lambda route: route.continue_()
                       if route.request.url.startswith(base + '/') else route.abort())
            page.goto(base + '/', wait_until='domcontentloaded')
            page.get_by_role('textbox', name='Username').fill('lab-user')
            page.locator('input[type=password]').fill(password)
            page.get_by_role('button', name='Log in').click()
            page.wait_for_url(base + '/', timeout=30000)
            page.goto(base + '/hpcc-it/hpcc')
            page.get_by_text('Stato e profili', exact=True).wait_for(timeout=30000)
            confirm = page.get_by_role('button', name='Confirm', exact=True)
            if confirm.is_visible(timeout=5000):
                confirm.click()
            page.wait_for_timeout(1000)

            def layout(width, height, label, title):
                page.set_viewport_size({'width': width, 'height': height})
                page.get_by_text(title, exact=True).wait_for(timeout=30000)
                page.wait_for_timeout(750)
                assert page.locator('ha-card').count() == 9
                assert page.evaluate('document.documentElement.scrollWidth') == width
                assert page.locator('hui-error-card').count() == 0
                if screenshots:
                    page.screenshot(path=screenshots / f'{label}.png', full_page=True)
                print(f'PASS {label}: {width} x {height}, 9 cards, no horizontal overflow', flush=True)

            def choose(profile, push, spot):
                selector = page.locator('hui-select-entity-row ha-select').first
                selector.scroll_into_view_if_needed()
                selector.click()
                page.get_by_text(profile, exact=True).last.click(timeout=10000)
                page.wait_for_function(
                    """([profile,push,spot]) => {
                    const s=document.querySelector('home-assistant').hass.states;
                    return s['select.hpcc_manual_profile'].state===profile &&
                        s['input_boolean.hpcc_lab_push'].state===push &&
                        s['input_select.hpcc_lab_spotlight'].state===spot;
                    }""", arg=[profile, push, spot], timeout=15000)
                print(f'PASS real UI {profile}, synthetic targets {push}/{spot}', flush=True)

            layout(1400, 900, 'it-desktop', 'Stato e profili')
            choose('away', 'on', 'smart')
            layout(390, 844, 'it-mobile', 'Stato e profili')
            choose('home', 'off', 'off')
            page.goto(base + '/hpcc-en/hpcc')
            layout(390, 844, 'en-mobile', 'Status and profiles')
            choose('night', 'on', 'smart')
            layout(1400, 900, 'en-desktop', 'Status and profiles')
            choose('home', 'off', 'off')
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ha-python', required=True, type=Path)
    parser.add_argument('--chromium')
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    password = secrets.token_urlsafe(24)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory(prefix='hpcc-ui-run-') as work:
        log = Path(work) / 'server.log'
        with log.open('w') as stream:
            process = subprocess.Popen(
                [str(args.ha_python.absolute()), str(Path(__file__).with_name('validate_ui_server.py')),
                 '--port', str(port)], stdout=stream, stderr=subprocess.STDOUT,
                env={**os.environ, 'HPCC_LAB_PASSWORD': password})
            try:
                for _ in range(120):
                    if process.poll() is not None:
                        raise RuntimeError('Lab exited before startup')
                    if 'HPCC LAB READY' in log.read_text():
                        with urllib.request.urlopen(base + '/', timeout=2) as response:
                            assert response.status == 200
                        break
                    time.sleep(.5)
                else:
                    raise RuntimeError('Lab did not start')
                check_browser(base, password, args.chromium, args.screenshots)
            except Exception:
                print(log.read_text())
                raise
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == '__main__':
    main()
