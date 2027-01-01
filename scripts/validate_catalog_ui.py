"""Drive real isolated catalog UIs against local, historical Git archives.

No external account or catalog is contacted. Run from the original bundle
history (not the sanitized remote history, which lacks the historic refs).
Requires Playwright, a local Chromium executable and the matching HA runtime.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time
import zipfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'custom_components/home_presence_control_center/'


def reference(ref):
    archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', '--format=zip', ref])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        version = json.loads(z.read(PREFIX + 'manifest.json'))['version']
        files = {n.removeprefix(PREFIX): hashlib.sha256(z.read(n)).hexdigest()
                 for n in z.namelist() if n.startswith(PREFIX) and not n.endswith('/')}
    return version, files


def verify(status, expected):
    for _ in range(150):
        if status.exists():
            current = json.loads(status.read_text())
            if (current['version'], current['files']) == expected:
                print(f'PASS GUI {expected[0]}: {len(expected[1])} SHA-256 files', flush=True)
                return
        time.sleep(.2)
    raise AssertionError(f'Catalog did not install the verified bytes for {expected[0]}')


def navigate(page, path):
    page.evaluate("""dest => {
        history.pushState(null, '', dest);
        window.dispatchEvent(new CustomEvent('location-changed', {detail: {replace: false}}));
    }""", path)


def marketplace_flow(page, stage, status, old, new):
    page.get_by_text('Home Presence Control Center', exact=True).first.click(timeout=30000)
    page.get_by_role('button', name='Install', exact=True).first.click()
    page.get_by_role('button', name='Install', exact=True).nth(1).click(timeout=15000)
    page.get_by_text(f'Version {old[0]} installed', exact=False).wait_for(timeout=30000)
    verify(status, old)
    # First installation launches optional config flow. Dismiss, no live devices.
    for _ in range(2):
        close = page.get_by_role('button', name='Close', exact=True).last
        if close.count() and close.is_visible():
            close.click(timeout=5000)
            time.sleep(.5)
    stage.write_text(new[0])
    page.get_by_text(new[0], exact=False).first.wait_for(timeout=20000)
    page.get_by_role('button', name='Update', exact=True).first.click()
    page.locator('dialog-marketplace-install').get_by_role('button', name='Update', exact=True).click(timeout=15000)
    verify(status, new)
    page.get_by_role('button', name='Menu', exact=True).click()
    page.get_by_role('menuitem', name='Install another version').click()
    page.get_by_role('button', name=f'Version {new[0]}').click(timeout=15000)
    page.get_by_text(old[0], exact=True).last.click(timeout=15000)
    page.locator('dialog-marketplace-install').get_by_role('button', name='Update', exact=True).click(timeout=15000)
    verify(status, old)


def hacs_flow(page, stage, status, old, new):
    # The legacy catalog list can remain on its loading screen in this minimal
    # lab. Open the genuine repository-detail route after the panel has loaded.
    time.sleep(8)
    page.locator('body').aria_snapshot()
    if len(page.frames) < 2:
        raise AssertionError('HACS embedded panel did not open')
    surface = page.frames[-1]
    time.sleep(8)
    surface.locator('body').aria_snapshot()
    navigate(page, '/hacs/repository/123')
    time.sleep(3)
    surface.get_by_text('Home Presence Control Center', exact=True).first.click(timeout=30000)
    surface.get_by_role('button', name='Download', exact=True).first.click()
    surface.locator('hacs-download-dialog').get_by_role('button', name='Download', exact=True).click(timeout=15000)
    verify(status, old)
    stage.write_text(new[0])
    # Wait until the isolated catalog sees the newly available revision.
    for _ in range(100):
        if json.loads(status.read_text())['available'] == new[0]:
            break
        time.sleep(.2)
    else:
        raise AssertionError('New version was not advertised')
    def select_version(version):
        surface.get_by_role('button', name='Download', exact=True).first.click(timeout=15000)
        surface.get_by_role('button', name='Need a different version?').click(timeout=15000)
        surface.get_by_role('combobox', name='Release').click(timeout=30000)
        surface.get_by_role('option', name=version, exact=False).click(timeout=15000)
        surface.locator('hacs-download-dialog').get_by_role('button', name='Download', exact=True).click(timeout=15000)
    select_version(new[0])
    verify(status, new)
    select_version(old[0])
    verify(status, old)


def exercise(args, base, password, stage, status, old, new):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, headless=True)
        try:
            page = browser.new_page(viewport={'width':1400, 'height':900})
            page.route('**/*', lambda r: r.continue_()
                       if r.request.url.startswith(base + '/') else r.abort())
            page.goto(base + '/')
            page.get_by_role('textbox', name='Username').fill('lab-user')
            page.locator('input[type=password]').fill(password)
            page.get_by_role('button', name='Log in').click()
            page.wait_for_function("() => !!document.querySelector('home-assistant')?.hass?.user", timeout=30000)
            if args.hacs_config:
                navigate(page, '/hacs')
                hacs_flow(page, stage, status, old, new)
            else:
                page.goto(base + '/config/integrations/dashboard')
                page.get_by_role('button', name='Add integration').first.wait_for(timeout=30000)
                navigate(page, '/marketplace')
                marketplace_flow(page, stage, status, old, new)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ha-python', required=True, type=Path)
    parser.add_argument('--chromium', required=True)
    parser.add_argument('--hacs-config', type=Path)
    parser.add_argument('old_ref')
    parser.add_argument('new_ref')
    args = parser.parse_args()
    old, new = reference(args.old_ref), reference(args.new_ref)
    assert old[0] != new[0], 'Choose different historical component versions'
    password = secrets.token_urlsafe(24)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix='hpcc-catalog-driver-') as name:
        d = Path(name)
        stage, status, log = d / 'stage', d / 'status', d / 'server.log'
        stage.write_text(old[0])
        command = [str(args.ha_python.absolute()), str(Path(__file__).with_name('validate_catalog_ui_server.py')),
                   '--port', str(port), '--stage', str(stage), '--status', str(status)]
        if args.hacs_config:
            command += ['--hacs-config', str(args.hacs_config.absolute())]
        command += [args.old_ref, args.new_ref]
        # Only the disposable lab secret is explicitly passed to the child.
        with log.open('w') as stream:
            proc = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                    env={**os.environ, 'HPCC_LAB_PASSWORD': password})
            try:
                for _ in range(120):
                    if status.exists():
                        break
                    if proc.poll() is not None:
                        raise RuntimeError('Catalog lab exited')
                    time.sleep(.5)
                else:
                    raise RuntimeError('Catalog lab did not start')
                exercise(args, f'http://127.0.0.1:{port}', password, stage, status, old, new)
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
