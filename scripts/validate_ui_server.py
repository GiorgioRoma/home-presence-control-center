"""Disposable local HA UI fixture, started by validate_ui.py, never production."""
import argparse
import asyncio
import logging
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

import ifaddr
from homeassistant import bootstrap, config_entries, core, loader, setup
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core_config import async_process_ha_core_config

from validate_runtime import (
    DOMAIN, PRESENCE, PUSH, ROOT, SELECT, SPOT, menu, mode, options, wait_state,
)


async def main(port, blank=False):
    with tempfile.TemporaryDirectory(prefix='hpcc-ui-') as name:
        path = Path(name)
        shutil.copytree(ROOT / 'custom_components', path / 'custom_components',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        dashboards = {}
        for lang in ('it', 'en'):
            filename = f'hpcc-{lang}.yaml'
            shutil.copyfile(ROOT / 'dashboards' / f'{lang}.json', path / filename)
            dashboards[f'hpcc-{lang}'] = {
                'mode': 'yaml', 'filename': filename, 'title': f'HPCC {lang.upper()}',
                'show_in_sidebar': True,
            }
        conf = {
            'homeassistant': {'name': 'HPCC Lab', 'latitude': 0, 'longitude': 0,
                              'elevation': 0, 'unit_system': 'metric', 'time_zone': 'UTC'},
            'http': {'server_host': '127.0.0.1', 'server_port': port},
            'frontend': {}, 'lovelace': {'dashboards': dashboards},
            'input_boolean': {'hpcc_lab_presence': {'initial': True}, 'hpcc_lab_push': {}},
            'input_select': {'hpcc_lab_spotlight': {'options': ['off', 'smart', 'always']}},
        }
        hass = core.HomeAssistant(name)
        loader.async_setup(hass)
        try:
            # Synthetic loopback adapter; no discovery integrations or devices.
            with patch('ifaddr.get_adapters', return_value=[
                ifaddr.Adapter('lo', 'lo', [ifaddr.IP('127.0.0.1', 8, 'lo')], 1)
            ]):
                hass.config_entries = config_entries.ConfigEntries(hass, conf)
                await loader.async_get_custom_components(hass)
                assert (await bootstrap.async_load_base_functionality(hass)) is not False
                for domain in ('homeassistant', 'persistent_notification'):
                    assert await setup.async_setup_component(hass, domain, conf)
                await async_process_ha_core_config(hass, conf['homeassistant'])
                for domain in ('input_boolean', 'input_select', 'http', 'frontend'):
                    assert await setup.async_setup_component(hass, domain, conf), domain
                await hass.async_start()
            provider = next(p for p in hass.auth.auth_providers if p.type == 'homeassistant')
            await provider.async_initialize()
            await provider.async_add_auth('lab-user', os.environ['HPCC_LAB_PASSWORD'])
            user = await hass.auth.async_create_user('Lab User', group_ids=[GROUP_ID_ADMIN])
            credentials = await provider.async_get_or_create_credentials({'username': 'lab-user'})
            await hass.auth.async_link_user(user, credentials)
            # Seed completion of onboarding only for this synthetic lab account.
            hass.data['onboarding'].onboarded = True
            hass.data['onboarding'].steps['done'] = ['user', 'core_config', 'analytics', 'integration']
            if blank:
                hass.states.async_set('device_tracker.hpcc_lab_router', 'home', {'friendly_name': 'Lab router', 'source_type': 'router'})
                hass.states.async_set('binary_sensor.hpcc_lab_motion', 'off', {'friendly_name': 'Lab motion', 'device_class': 'motion'})
            else:
                flow = hass.config_entries.flow
                result = await flow.async_init(DOMAIN, context={'source': SOURCE_USER})
                result = await flow.async_configure(result['flow_id'], {'departure_delay': 0})
                assert result['type'] == 'create_entry'
                await hass.async_block_till_done()
                entry = hass.config_entries.async_entries(DOMAIN)[0]
                await options(hass, entry, menu('resident'), {'name': 'Lab resident', 'rule': 'any'})
                await options(hass, entry, menu('manage'), {'name': 'Lab resident'}, menu('add_source'),
                              {'entity_id': PRESENCE}, {'present_states': 'on', 'away_states': 'off', 'max_age': 0})
                for target, values in (
                    (PUSH, {'home': 'off', 'away': 'on', 'night': 'on', 'restore_home': False}),
                    (SPOT, {'home': '', 'away': 'smart', 'night': 'smart', 'restore_home': True}),
                ):
                    await options(hass, entry, menu('profiles'), menu('add_target'),
                                  {'entity_id': target}, {**values, 'capture_home': False})
                await mode(hass, entry, 'manual', 'hold')
                await wait_state(hass, SELECT, 'hold')
            print('HPCC LAB READY', flush=True)
            await asyncio.Event().wait()
        finally:
            await hass.async_stop(force=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--blank', action='store_true', help='Start without preconfigured HPCC')
    logging.basicConfig(level=logging.WARNING)
    args = parser.parse_args()
    asyncio.run(main(args.port, args.blank))
