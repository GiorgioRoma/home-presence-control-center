"""Loopback-only real catalog frontend/backend with synthetic GitHub transport."""
import argparse
import asyncio
from datetime import datetime, UTC
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import ifaddr
from awesomeversion import AwesomeVersion
from homeassistant import bootstrap, config_entries, core, loader, setup
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.const import __version__
from homeassistant.core_config import async_process_ha_core_config

from validate_install import fixture, installed, REMOTE


async def run(args, path):
    (path / 'custom_components').mkdir()
    legacy = bool(args.hacs_config)
    if legacy:
        shutil.copytree(args.hacs_config / 'custom_components/hacs', path / 'custom_components/hacs')
        sys.path.insert(0, str(path))
    hass = core.HomeAssistant(str(path))
    loader.async_setup(hass)
    conf = {'homeassistant': {'name': 'HPCC Lab', 'latitude': 0, 'longitude': 0,
            'elevation': 0, 'unit_system': 'metric', 'time_zone': 'UTC'},
            'http': {'server_host': '127.0.0.1', 'server_port': args.port},
            'frontend': {}, 'lovelace': {}}
    with patch('ifaddr.get_adapters', return_value=[
            ifaddr.Adapter('lo', 'lo', [ifaddr.IP('127.0.0.1', 8, 'lo')], 1)]):
        hass.config_entries = config_entries.ConfigEntries(hass, conf)
        await loader.async_get_custom_components(hass)
        assert (await bootstrap.async_load_base_functionality(hass)) is not False
        for domain in ('homeassistant', 'persistent_notification'):
            assert await setup.async_setup_component(hass, domain, conf)
        await async_process_ha_core_config(hass, conf['homeassistant'])
        for domain in ('http', 'frontend', 'lovelace'):
            assert await setup.async_setup_component(hass, domain, conf), domain
        await hass.async_start()
    provider = next(p for p in hass.auth.auth_providers if p.type == 'homeassistant')
    await provider.async_initialize()
    await provider.async_add_auth('lab-user', os.environ['HPCC_LAB_PASSWORD'])
    user = await hass.auth.async_create_user('Lab User', group_ids=[GROUP_ID_ADMIN])
    credentials = await provider.async_get_or_create_credentials({'username': 'lab-user'})
    await hass.auth.async_link_user(user, credentials)
    hass.data['onboarding'].onboarded = True
    hass.data['onboarding'].steps['done'] = ['user', 'core_config', 'analytics', 'integration']
    if not legacy:
        from homeassistant.components.http.config import DATA_STORE
        if hass.data[DATA_STORE].pending:
            await hass.data[DATA_STORE].async_promote_pending()

    archives = {item[2]['version']: item for item in (fixture(ref) for ref in args.refs)}
    versions = list(archives)
    latest = versions[0]
    target = path / REMOTE
    session = None

    async def nothing(*_, **__):
        pass

    if legacy:
        from custom_components.hacs.base import HacsBase
        from custom_components.hacs.enums import HacsCategory, HacsStage, LovelaceMode, HacsDispatchEvent
        from custom_components.hacs.frontend import async_register_frontend
        from custom_components.hacs.repositories.base import HacsManifest
        from custom_components.hacs.repositories.integration import HacsIntegrationRepository
        from custom_components.hacs.utils.data import HacsData
        from custom_components.hacs.utils.queue_manager import QueueManager
        from custom_components.hacs.websocket import async_register_websocket_commands
        m = HacsBase()
        m.hass = hass
        m.integration = SimpleNamespace(file_path=path / 'custom_components/hacs')
        m.core.config_path = path
        m.core.ha_version = AwesomeVersion(__version__)
        m.core.lovelace_mode = LovelaceMode('storage')
        m.version = AwesomeVersion('2.0.5')
        m.stage = HacsStage.RUNNING
        category = HacsCategory.INTEGRATION
        m.queue = QueueManager(hass)
        m.data = HacsData(m)
        m.async_recreate_entities = nothing
        hass.data['hacs'] = m
        r = HacsIntegrationRepository(m, 'fixture/hpcc')
        parse = HacsManifest.from_dict
        await async_register_frontend(hass, m)
        async_register_websocket_commands(hass)
        def notify():
            m.async_dispatch(HacsDispatchEvent.REPOSITORY, {})
    else:
        from aiohttp import ClientSession
        from homeassistant.components import marketplace
        from homeassistant.components.marketplace.base import MarketplaceManager
        from homeassistant.components.marketplace.coordinator import MarketplaceUpdateCoordinator
        from homeassistant.components.marketplace.enums import MarketplaceStage, RepositoryCategory
        from homeassistant.components.marketplace.repositories.base import RepositoryManifest
        from homeassistant.components.marketplace.repositories.integration import IntegrationRepository
        entry = config_entries.ConfigEntry(data={'token':'fixture-only-not-real'},
            discovery_keys={}, domain='marketplace', minor_version=1, options={},
            source='user', state=config_entries.ConfigEntryState.LOADED, subentries_data=(),
            title='Marketplace Lab', unique_id='lab', version=1)
        hass.config_entries._entries[entry.entry_id] = entry
        session = ClientSession()
        async def no_remote(*_, **__):
            raise AssertionError('Network disabled for catalog fixture')
        session._request = no_remote
        with patch('homeassistant.components.marketplace.base.async_get_clientsession', return_value=session):
            m = MarketplaceManager(hass, entry)
        entry.runtime_data = m
        m.stage = MarketplaceStage.RUNNING
        category = RepositoryCategory.INTEGRATION
        m.coordinators[category] = MarketplaceUpdateCoordinator()
        r = IntegrationRepository(m, 'fixture/hpcc')
        parse = RepositoryManifest.from_dict
        await marketplace.async_setup(hass, {})
        hass.config.components.add('marketplace')
        m.async_accept_warning(user.id)
        def notify():
            r.async_dispatch_changed('update')
    m.status.startup = False
    m.common.categories.add(category)
    r.data.id = '123'
    r.data.category = category
    r.data.description = 'Disposable HPCC catalog fixture'
    r.data.last_fetched = datetime.now(UTC)
    r.data.last_updated = datetime.now(UTC).isoformat()
    r.data.last_commit = 'fixture'
    r.data.default_branch = 'main'
    r.data.releases = True
    r.data.new = False
    r.content.path.remote = REMOTE
    r.content.path.local = str(target)
    async def update(*_, **__):
        _, metadata, manifest, _ = archives[latest]
        r.repository_manifest = parse(metadata)
        r.integration_manifest = manifest
        r.data.domain = manifest['domain']
        r.data.config_flow = manifest['config_flow']
        r.data.manifest_name = manifest['name']
        r.data.last_version = latest
        r.data.published_tags = list(reversed(versions[:versions.index(latest)+1]))
        r.additional_info = 'Disposable test repository'
        r.updated_info = True
    async def get_manifest(*_, version=None, **__):
        return parse(archives[version or latest][1])
    async def download(url, **_):
        assert 'fixture/hpcc' in str(url), url
        selected = next((v for v in versions if v in str(url)), latest)
        if str(url).endswith('hacs.json'):
            return json.dumps(archives[selected][1]).encode()
        return archives[selected][0]
    async def releases(*_, **__):
        return [SimpleNamespace(name=v, tag_name=v, published_at=datetime.now(UTC).isoformat(),
                                prerelease=False) for v in reversed(versions[:versions.index(latest)+1])]
    r.async_get_releases = releases
    m.async_download_file = download
    r.update_repository = update
    if legacy:
        r.get_hacs_json = get_manifest
    else:
        r.get_repository_manifest = get_manifest
    await update()
    m.repositories.register(r)
    print('HPCC CATALOG READY', flush=True)
    try:
        while True:
            requested = args.stage.read_text().strip()
            if requested in archives and requested != latest:
                latest = requested
                await update()
                notify()
            state = {'version': r.data.installed_version, 'files': installed(target),
                     'available': latest}
            tmp = args.status.with_suffix('.tmp')
            tmp.write_text(json.dumps(state))
            tmp.replace(args.status)
            await asyncio.sleep(.2)
    finally:
        if session:
            await session.close()
        await hass.async_stop(force=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--hacs-config', type=Path)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--status', type=Path, required=True)
    parser.add_argument('refs', nargs=2)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='hpcc-catalog-ui-') as name:
        with patch.object(tempfile, 'tempdir', name):
            asyncio.run(run(args, Path(name)))
