"""Exercise the actual HA configuration dialogs with synthetic sources.

Run with Playwright, a local Chromium executable and the isolated HA 2026.12.4
Python environment. Only loopback traffic is allowed; each viewport starts a
new disposable HA instance with no preconfigured HPCC entry.
"""
import argparse
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


def exercise(base, password, chromium, width, height):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium, headless=True)
        try:
            page = browser.new_page(viewport={'width': width, 'height': height})
            page.set_default_timeout(12000)
            page.route('**/*', lambda r: r.continue_()
                       if r.request.url.startswith(base + '/') else r.abort())
            page.goto(base + '/')
            page.get_by_role('textbox', name='Username').fill('lab-user')
            page.locator('input[type=password]').fill(password)
            page.get_by_role('button', name='Log in').click()
            page.wait_for_url(base + '/', timeout=30000)
            page.goto(base + '/config/integrations/dashboard')
            confirm = page.get_by_role('button', name='Confirm', exact=True)
            try:
                confirm.wait_for(state='visible', timeout=5000)
            except PlaywrightTimeout:
                pass
            else:
                confirm.click()

            def button(name):
                page.get_by_role('button', name=name, exact=True).first.click()

            def submit():
                button('Submit')

            def save():
                submit()
                page.get_by_role('dialog', name='Success').wait_for()
                button('Finish')

            def options(name):
                button('Configure')
                button(name)

            def source(name, present, away):
                options('Manage resident and sources')
                submit()
                button('Add source')
                page.get_by_role('button', name='Entity Select an entity *').click()
                page.get_by_role('option', name=name, exact=True).wait_for()
                assert page.get_by_role('option', name='Home Presence Control Center Sensor').count() == 0
                page.get_by_role('option', name=name, exact=True).click()
                submit()
                page.get_by_role('textbox', name='Present states (comma-separated)*').fill(present)
                page.get_by_role('textbox', name='Away states (optional; comma-separated)').fill(away)
                assert page.evaluate('document.documentElement.scrollWidth') == width
                save()

            button('Add integration')
            page.get_by_placeholder('Search all brands and integrations').fill('Home Presence Control Center')
            button('Home Presence Control Center (Helper)')
            button('OK')
            page.get_by_role('spinbutton').fill('0')
            save()
            page.get_by_role('button', name='Configure').wait_for()
            options('Add resident')
            page.get_by_role('textbox', name='Resident name*').fill('Lab resident')
            save()
            source('Lab router device_tracker', 'home', 'not_home')
            source('Lab motion binary_sensor', 'on', '')
            page.wait_for_function("""() => {
                const s=document.querySelector('home-assistant').hass.states['sensor.home_presence_control_center'];
                return s?.state==='present' && s.attributes.mode==='monitor_only'
                  && s.attributes.sources['Lab resident']['binary_sensor.hpcc_lab_motion'].positive_only===true;
            }""")
            options('Device profiles')
            button('Add target')
            page.get_by_role('button', name='Entity Select an entity *').click()
            page.get_by_role('option', name='input_boolean.hpcc_lab_push Input boolean').wait_for()
            assert page.get_by_role('option', name='HPCC Manual Profile', exact=False).count() == 0
            print(f'PASS native config UI {width}x{height}: setup, resident, router, positive-only motion, monitor, internal source/target excluded', flush=True)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ha-python', required=True, type=Path)
    parser.add_argument('--chromium', required=True)
    args = parser.parse_args()
    for width, height in ((1400, 900), (390, 844)):
        password = secrets.token_urlsafe(24)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        with tempfile.TemporaryDirectory(prefix='hpcc-config-ui-') as name:
            log = Path(name) / 'server.log'
            with log.open('w') as stream:
                proc = subprocess.Popen([str(args.ha_python.absolute()),
                    str(Path(__file__).with_name('validate_ui_server.py')), '--port', str(port), '--blank'],
                    stdout=stream, stderr=subprocess.STDOUT,
                    env={**os.environ, 'HPCC_LAB_PASSWORD': password})
                try:
                    for _ in range(120):
                        if proc.poll() is not None:
                            raise RuntimeError('Lab stopped before startup')
                        if 'HPCC LAB READY' in log.read_text():
                            break
                        time.sleep(.5)
                    else:
                        raise RuntimeError('Lab did not start')
                    exercise(f'http://127.0.0.1:{port}', password, args.chromium, width, height)
                except Exception:
                    print(log.read_text())
                    raise
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


if __name__ == '__main__':
    main()
