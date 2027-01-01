"""Offline install/update through actual HACS 2.0.5 or Marketplace writers.

Only remote repository metadata/archive transport is simulated. No live GitHub
credentials, releases, catalogs or Home Assistant installations are contacted.
Run in a disposable HA Python environment; --hacs-config selects legacy HACS.
"""
import argparse
import asyncio
import hashlib
import io
import json
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

from validate_runtime import DOMAIN, ROOT, start
from homeassistant import loader

REMOTE = f'custom_components/{DOMAIN}'


def fixture(ref):
    archive = subprocess.check_output(
        ['git', '-C', str(ROOT), 'archive', '--format=zip', '--prefix=fixture/', ref])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        metadata = json.loads(z.read('fixture/hacs.json'))
        manifest = json.loads(z.read(f'fixture/{REMOTE}/manifest.json'))
        files = {name.removeprefix(f'fixture/{REMOTE}/'): hashlib.sha256(z.read(name)).hexdigest()
                 for name in z.namelist() if name.startswith(f'fixture/{REMOTE}/') and not name.endswith('/')}
    return archive, metadata, manifest, files


def installed(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob('*') if p.is_file() and '__pycache__' not in p.parts}


async def check(args, folder):
    (folder / 'custom_components').mkdir()
    if args.hacs_config:
        shutil.copytree(args.hacs_config / 'custom_components/hacs', folder / 'custom_components/hacs')
    hass = await start(folder)
    try:
        # Keep the actual filesystem writer, backup, archive extraction, metadata
        # validation and post-install loader refresh. Stub remote metadata only.
        if args.hacs_config:
            sys.path.insert(0, str(folder))
            from custom_components.hacs.base import HacsBase
            from custom_components.hacs.repositories.base import HacsManifest
            from custom_components.hacs.repositories.integration import HacsIntegrationRepository
            from custom_components.hacs.utils.validate import HACS_MANIFEST_JSON_SCHEMA, INTEGRATION_MANIFEST_JSON_SCHEMA
            manager = HacsBase()
            manager.hass = hass
            manager.core.config_path = folder
            repo = HacsIntegrationRepository(manager, 'fixture/hpcc')
            def parse(metadata, manifest):
                INTEGRATION_MANIFEST_JSON_SCHEMA(manifest)
                return HacsManifest.from_dict(HACS_MANIFEST_JSON_SCHEMA(metadata))
            async def install(version):
                await repo.async_install(version=version)
        else:
            from homeassistant.components.marketplace.repositories.base import RepositoryManifest
            from homeassistant.components.marketplace.repositories.integration import IntegrationRepository
            from homeassistant.components.marketplace.base import MarketplaceManager
            manager = SimpleNamespace(hass=hass, core=SimpleNamespace(config_path=str(folder)),
                configuration=SimpleNamespace(plugin_path='www/community', theme_path='themes'),
                repositories=SimpleNamespace(list_installed=[]))
            manager.async_dispatch = MarketplaceManager.async_dispatch.__get__(manager)
            repo = IntegrationRepository(manager, 'fixture/hpcc')
            def parse(metadata, manifest):
                return RepositoryManifest.from_dict(metadata)
            async def install(version):
                await repo._async_install_via_github_api(version=version)

        target = folder / REMOTE
        data = None
        async def update(*_, **__):
            _, metadata, manifest, _ = data
            repo.repository_manifest = parse(metadata, manifest)
            repo.integration_manifest = manifest
            repo.data.domain = manifest['domain']
            repo.data.config_flow = manifest['config_flow']
            repo.data.manifest_name = manifest['name']
            repo.data.default_branch = 'main'
            repo.data.last_version = manifest['version']
            repo.content.path.remote = REMOTE
            repo.content.path.local = str(target)
        async def download(url, **kwargs):
            assert 'fixture/hpcc' in str(url), url
            return data[0]

        manager.async_download_file = download
        repo.update_repository = update
        for ref in args.refs:
            data = fixture(ref)
            version = data[2]['version']
            await install(version)
            assert repo.data.installed and repo.data.installed_version == version
            assert installed(target) == data[3]
            found = await loader.async_get_custom_components(hass)
            assert DOMAIN in found and found[DOMAIN].manifest['version'] == version
            print(f'PASS {version}: {len(data[3])} component files, SHA-256, loader discovery', flush=True)
        if not args.hacs_config:
            before = installed(target)
            with zipfile.ZipFile(io.BytesIO(data[0])) as original:
                output = io.BytesIO()
                with zipfile.ZipFile(output, 'w') as malformed:
                    for member in original.infolist():
                        malformed.writestr(member, b'{}' if member.filename == f'fixture/{REMOTE}/manifest.json' else original.read(member))
            data = (output.getvalue(), *data[1:])
            from homeassistant.components.marketplace.exceptions import MarketplaceError
            try:
                await install(data[2]['version'])
            except MarketplaceError:
                assert installed(target) == before
                print('PASS Marketplace invalid archive rollback, every previous byte restored', flush=True)
            else:
                raise AssertionError('Invalid update accepted')
    finally:
        await hass.async_stop(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hacs-config', type=Path)
    parser.add_argument('refs', nargs='+')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='hpcc-installer-') as name:
        # Legacy HACS uses a fixed backup folder under tempfile.gettempdir().
        # Confine even this path to our disposable test directory.
        with patch.object(tempfile, 'tempdir', name):
            asyncio.run(check(args, Path(name)))


if __name__ == '__main__':
    main()
