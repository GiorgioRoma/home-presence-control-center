"""Run actual HA Core integration checks with disposable, synthetic helpers only.

Install Home Assistant in an isolated Python environment before running.
No HTTP server, discovery, production configuration or credentials are loaded.
"""
import asyncio
import json
import logging
from pathlib import Path
import shutil
import tempfile

from homeassistant import bootstrap, config_entries, core, loader, setup
from homeassistant.const import __version__
from homeassistant.config_entries import SOURCE_USER

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'home_presence_control_center'
PRESENCE = 'input_boolean.hpcc_lab_presence'
PUSH = 'input_boolean.hpcc_lab_push'
SPOT = 'input_select.hpcc_lab_spotlight'
SENSOR = 'sensor.home_presence_control_center'
SELECT = 'select.hpcc_manual_profile'
CONF = {'input_boolean': {'hpcc_lab_presence': {'initial': True}, 'hpcc_lab_push': {}},
        'input_select': {'hpcc_lab_spotlight': {'options': ['off', 'smart', 'always']}}}

async def start(config_dir):
    hass = core.HomeAssistant(str(config_dir))
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, CONF)
    await loader.async_get_custom_components(hass)
    assert (await bootstrap.async_load_base_functionality(hass)) is not False
    for domain in ('input_boolean', 'input_select', 'homeassistant', 'persistent_notification'):
        assert await setup.async_setup_component(hass, domain, CONF), domain
    await hass.async_start()
    await hass.async_block_till_done()
    return hass

async def wait_state(hass, entity, expected, attr=None):
    async with asyncio.timeout(15):
        while True:
            state = hass.states.get(entity)
            if state is not None and (state.state if attr is None else state.attributes.get(attr)) == expected:
                return
            await asyncio.sleep(.05)

async def service(hass, entity, service_name, **values):
    await hass.services.async_call(entity.split('.')[0], service_name,
                                   {'entity_id': entity, **values}, blocking=True)
    await hass.async_block_till_done()

async def options(hass, entry, *steps, expect='create_entry'):
    manager = hass.config_entries.options
    result = await manager.async_init(entry.entry_id)
    for step in steps:
        result = await manager.async_configure(result['flow_id'], step)
    assert result['type'] == expect, (result['type'], result.get('errors'), result.get('step_id'))
    await hass.async_block_till_done()
    return result

def menu(step):
    return {'next_step_id': step}

async def mode(hass, entry, control_mode, manual_profile='hold', confirm=True):
    return await options(hass, entry, menu('control'), {'control_mode': control_mode,
                         'manual_profile': manual_profile, 'confirm_execution': confirm},
                         expect='create_entry' if confirm else 'form')

async def check_runtime(config_dir):
    hass = await start(config_dir)
    try:
        print(f'Home Assistant {__version__}', flush=True)
        flow = hass.config_entries.flow
        result = await flow.async_init(DOMAIN, context={'source': SOURCE_USER})
        assert result['type'] == 'form'
        result = await flow.async_configure(result['flow_id'], {'departure_delay': 0})
        assert result['type'] == 'create_entry'
        await hass.async_block_till_done()
        entry = hass.config_entries.async_entries(DOMAIN)[0]
        assert entry.state.value == 'loaded'
        await wait_state(hass, SENSOR, 'uncertain')
        await wait_state(hass, SELECT, 'unavailable')
        print('PASS initial config flow, load, monitor/select defaults', flush=True)

        await options(hass, entry, menu('resident'), {'name': 'Lab resident', 'rule': 'any'})
        await options(hass, entry, menu('manage'), {'name': 'Lab resident'}, menu('add_source'),
                      {'entity_id': PRESENCE}, {'present_states': 'on', 'away_states': 'off', 'max_age': 0})
        await wait_state(hass, SENSOR, 'present')
        for target, values in ((PUSH, {'home': 'off', 'away': 'on', 'night': 'on', 'restore_home': False}),
                               (SPOT, {'home': '', 'away': 'smart', 'night': 'smart', 'restore_home': True})):
            await options(hass, entry, menu('profiles'), menu('add_target'), {'entity_id': target},
                          {**values, 'capture_home': False})
        await service(hass, SPOT, 'select_option', option='always')
        await service(hass, PRESENCE, 'turn_off')
        await wait_state(hass, SENSOR, 'away')
        await wait_state(hass, PUSH, 'off')
        await wait_state(hass, SPOT, 'always')
        await wait_state(hass, SENSOR, 'monitor', 'execution_status')
        rejected = await mode(hass, entry, 'automatic', confirm=False)
        assert rejected.get('errors', {}).get('base') == 'confirm_execution'
        hass.config_entries.options.async_abort(rejected['flow_id'])
        print('PASS source and target forms, monitor has no side effects, opt-in required', flush=True)

        await mode(hass, entry, 'automatic')
        await wait_state(hass, PUSH, 'on')
        await wait_state(hass, SPOT, 'smart')
        await wait_state(hass, SENSOR, 'applied', 'execution_status')
        assert SPOT in hass.states.get(SENSOR).attributes['pending_restorations']
        journal = config_dir / '.storage' / f'{DOMAIN}.{entry.entry_id}.restoration'
        assert json.loads(journal.read_text())['data']['originals'][SPOT] == 'always'
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        await wait_state(hass, SENSOR, 'applied', 'execution_status')
        assert SPOT in hass.states.get(SENSOR).attributes['pending_restorations']
        await service(hass, PRESENCE, 'turn_on')
        await wait_state(hass, SENSOR, 'present')
        await wait_state(hass, PUSH, 'off')
        await wait_state(hass, SPOT, 'always')
        await wait_state(hass, SENSOR, [], 'pending_restorations')
        print('PASS automatic away/home, real helper services, persisted journal and reload/restore', flush=True)

        await mode(hass, entry, 'manual', 'hold')
        await wait_state(hass, SELECT, 'hold')
        for profile, push, spot in (('away', 'on', 'smart'), ('night', 'on', 'smart'), ('home', 'off', 'always'), ('hold', 'off', 'always')):
            await service(hass, SELECT, 'select_option', option=profile)
            await wait_state(hass, SELECT, profile)
            await wait_state(hass, PUSH, push)
            await wait_state(hass, SPOT, spot)
        await wait_state(hass, SENSOR, [], 'pending_restorations')
        print('PASS manual selector away/night/home/hold including entry reload', flush=True)

        await service(hass, SELECT, 'select_option', option='away')
        await wait_state(hass, SENSOR, 'applied', 'execution_status')
        assert SPOT in hass.states.get(SENSOR).attributes['pending_restorations']
        await hass.async_stop(force=True)
        hass = await start(config_dir)
        assert await setup.async_setup_component(hass, DOMAIN, CONF)
        await hass.async_block_till_done()
        entry = hass.config_entries.async_entries(DOMAIN)[0]
        assert entry.state.value == 'loaded'
        await wait_state(hass, SELECT, 'away')
        await wait_state(hass, SPOT, 'smart')
        assert SPOT in hass.states.get(SENSOR).attributes['pending_restorations']
        await service(hass, SELECT, 'select_option', option='home')
        await wait_state(hass, SPOT, 'always')
        await wait_state(hass, SENSOR, [], 'pending_restorations')
        print('PASS full Core stop/start and persisted manual restoration', flush=True)

        await mode(hass, entry, 'automatic')
        hass.states.async_set(PRESENCE, 'unavailable')
        await hass.async_block_till_done()
        await wait_state(hass, SENSOR, 'uncertain')
        await wait_state(hass, SENSOR, 'hold', 'selected_profile')
        await wait_state(hass, PUSH, 'off')
        await wait_state(hass, SPOT, 'always')
        print('PASS unavailable presence holds controls', flush=True)
        hass.states.async_set(SPOT, 'unavailable')
        await mode(hass, entry, 'manual', 'away')
        await wait_state(hass, SENSOR, 'blocked', 'execution_status')
        await wait_state(hass, PUSH, 'off')
        assert SPOT in hass.states.get(SENSOR).attributes['profile_blockers']
        # Restore the synthetic state and explicitly choose Home: the no-op
        # execution following a blocked one must settle, not remain running.
        hass.states.async_set(SPOT, 'always', {'options': ['off', 'smart', 'always']})
        await service(hass, SELECT, 'select_option', option='home')
        await wait_state(hass, SENSOR, 'applied', 'execution_status')
        print('PASS unavailable target blocks all writes and recovers on explicit transition', flush=True)
        # Router and motion are synthetic state publishers, not GPS trackers.
        router, motion, alarm = 'device_tracker.lab_router', 'binary_sensor.lab_motion', 'alarm_control_panel.lab_alarm'
        hass.states.async_set(router, 'home')
        hass.states.async_set(motion, 'off')
        hass.states.async_set(alarm, 'disarmed')
        source = lambda entity, present, away: {'entity_id': entity, 'present': present,
                                                 'away': away, 'max_age': None}
        people = [{'name': 'Lab resident', 'rule': 'any', 'sources': [
            source(router, ['home'], ['not_home']), source(motion, ['on'], [])]}]
        hass.config_entries.async_update_entry(entry, options={**entry.options, 'people': people,
                                                               'alarm': alarm})
        await hass.async_block_till_done()
        await mode(hass, entry, 'automatic')
        await wait_state(hass, SENSOR, 'present')
        hass.states.async_set(router, 'not_home')
        await wait_state(hass, SENSOR, 'away')
        await wait_state(hass, PUSH, 'on')
        hass.states.async_set(motion, 'on')
        await wait_state(hass, SENSOR, 'present')
        await wait_state(hass, PUSH, 'off')
        hass.states.async_set(router, 'unavailable')
        hass.states.async_set(motion, 'off')
        await wait_state(hass, SENSOR, 'uncertain')
        await wait_state(hass, SENSOR, 'hold', 'selected_profile')
        hass.states.async_set(router, 'home')
        hass.states.async_set(alarm, 'armed_night')
        await wait_state(hass, SENSOR, 'night', 'selected_profile')
        await wait_state(hass, SPOT, 'smart')
        hass.states.async_set(alarm, 'armed_away')
        await wait_state(hass, SENSOR, 'hold', 'selected_profile')
        hass.states.async_set(alarm, 'disarmed')
        await wait_state(hass, SPOT, 'always')
        await wait_state(hass, PUSH, 'off')
        print('PASS router + positive-only motion, unavailable hold, night/alarm conflict and restoration', flush=True)
        people[0]['sources'].append(source(SENSOR, ['present'], ['away']))
        hass.config_entries.async_update_entry(entry, options={**entry.options, 'people': people,
                                       'control_mode': 'manual', 'manual_profile': 'away'})
        await hass.async_block_till_done()
        await wait_state(hass, SENSOR, 'blocked', 'execution_status')
        assert SENSOR in hass.states.get(SENSOR).attributes['profile_blockers']
        await wait_state(hass, PUSH, 'off')
        await wait_state(hass, SPOT, 'always')
        print('PASS persisted self-reference blocks all control writes', flush=True)
        await mode(hass, entry, 'monitor')
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get(SENSOR) is None or hass.states.get(SENSOR).state == 'unavailable'
        await hass.config_entries.async_remove(entry.entry_id)
        assert not hass.config_entries.async_entries(DOMAIN)
        print('PASS unload and remove', flush=True)
    finally:
        await hass.async_stop(force=True)

async def main():
    with tempfile.TemporaryDirectory(prefix='hpcc-runtime-') as name:
        config_dir = Path(name)
        shutil.copytree(ROOT / 'custom_components' / DOMAIN, config_dir / 'custom_components' / DOMAIN,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        await check_runtime(config_dir)

if __name__ == '__main__':
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
