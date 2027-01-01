"""Isolated install/update/restore through actual HACS 2.0.5 or Marketplace writers.

Remote metadata and transport are simulated. Optionally supply authenticated
GitHub ZIP downloads as archive bytes; verify against the corresponding Git ref.
No credentials, live catalog APIs or domestic HA installations are contacted.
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


def archive_contents(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        names = [name for name in z.namelist() if not name.endswith('/')]
        prefixes = {name.split('/', 1)[0] for name in names}
        if len(prefixes) != 1 or any('/' not in name for name in names):
            raise ValueError('Expected one repository archive root')
        prefix = prefixes.pop() + '/'
        paths = {name.removeprefix(prefix): z.read(name) for name in names}
        if len(paths) != len(names):
            raise ValueError('Duplicate archive members')
    return paths


def fixture(ref, archive_path=None):
    original = subprocess.check_output(
        ['git', '-C', str(ROOT), 'archive', '--format=zip', '--prefix=fixture/', ref])
    expected = archive_contents(original)
    archive = archive_path.read_bytes() if archive_path else original
    paths = archive_contents(archive)
    if paths != expected:
        raise ValueError(f'Archive does not match Git reference {ref}')
    metadata = json.loads(paths['hacs.json'])
    manifest = json.loads(paths[f'{REMOTE}/manifest.json'])
    files = {name.removeprefix(f'{REMOTE}/'): hashlib.sha256(content).hexdigest()
             for name, content in paths.items() if name.startswith(f'{REMOTE}/')}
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
            data = fixture(ref, args.archives.get(ref))
            version = data[2]['version']
            await install(version)
            assert repo.data.installed and repo.data.installed_version == version
            assert installed(target) == data[3]
            found = await loader.async_get_custom_components(hass)
            assert DOMAIN in found and found[DOMAIN].manifest['version'] == version
            print(f'PASS {version}: {len(data[3])} component files, SHA-256, loader discovery', flush=True)
        if args.hacs_config:
            # Exercise the actual HACS fallback writer and rollback path: the ZIP
            # and one fallback file fail to download. No live network is used.
            from custom_components.hacs.exceptions import HacsException
            from custom_components.hacs.repositories.base import FileInformation
            before = installed(target)
            previous_version = repo.data.installed_version
            async def missing(*_, **__):
                return None
            manager.async_download_file = missing
            with patch.object(repo, 'gather_files_to_download',
                              return_value=[FileInformation(
                                  'https://example.invalid/fixture/hpcc/manifest.json',
                                  f'{REMOTE}/manifest.json', 'manifest.json')]):
                try:
                    await install(data[2]['version'])
                except HacsException:
                    assert repo.validate.errors, 'Expected fallback download error'
                    assert installed(target) == before
                    assert repo.data.installed_version == previous_version
                    print('PASS HACS failed archive/file download rollback, every previous byte restored', flush=True)
                else:
                    raise AssertionError('Failed download accepted')
        else:
            before = installed(target)
            with zipfile.ZipFile(io.BytesIO(data[0])) as original:
                output = io.BytesIO()
                with zipfile.ZipFile(output, 'w') as malformed:
                    for member in original.infolist():
                        malformed.writestr(member, b'{}' if member.filename.endswith(f'/{REMOTE}/manifest.json') else original.read(member))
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
    parser.add_argument('--archive', action='append', default=[], metavar='REF=ZIP')
    parser.add_argument('refs', nargs='+')
    args = parser.parse_args()
    args.archives = {}
    for value in args.archive:
        ref, sep, path = value.partition('=')
        if not sep or ref not in args.refs or ref in args.archives:
            parser.error('Each --archive needs a unique listed REF=ZIP')
        args.archives[ref] = Path(path)
    with tempfile.TemporaryDirectory(prefix='hpcc-installer-') as name:
        # Legacy HACS uses a fixed backup folder under tempfile.gettempdir().
        # Confine even this path to our disposable test directory.
        with patch.object(tempfile, 'tempdir', name):
            asyncio.run(check(args, Path(name)))


if __name__ == '__main__':
    main()
