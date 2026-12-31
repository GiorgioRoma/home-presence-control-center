"""Pure profile planning; never calls Home Assistant services."""
from dataclasses import dataclass
import re

PROFILES = ('home', 'away', 'night')
DOMAINS = ('switch', 'select', 'input_boolean', 'input_select')


def validate_target(entity_id, values, restore_home=False):
    if not isinstance(entity_id, str) or not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9_]+', entity_id):
        raise ValueError('invalid_target')
    domain, _, name = entity_id.partition('.')
    if domain not in DOMAINS or not name or not isinstance(values, dict):
        raise ValueError('invalid_target')
    if not values or set(values) - set(PROFILES):
        raise ValueError('invalid_profile')
    for value in values.values():
        if not isinstance(value, str) or not value.strip() or value in ('unknown', 'unavailable'):
            raise ValueError('invalid_value')
        if domain in ('switch', 'input_boolean') and value not in ('on', 'off'):
            raise ValueError('invalid_value')
    if type(restore_home) is not bool or (restore_home and ('home' in values or not (set(values) & {'away', 'night'}))):
        raise ValueError('invalid_restore')
    result = {'entity_id': entity_id, 'values': dict(values)}
    if restore_home:
        result['restore_home'] = True
    return result


@dataclass(frozen=True)
class PlannedChange:
    entity_id: str
    current: str
    desired: str


def plan(profile, targets, readings, options=None):
    """Return preview changes and blockers. Hold never generates changes."""
    if profile == 'hold':
        return [], []
    if profile not in PROFILES:
        raise ValueError('invalid_profile')
    changes, blockers, seen = [], [], set()
    for target in targets:
        target = validate_target(target['entity_id'], target['values'])
        entity = target['entity_id']
        if entity in seen:
            raise ValueError('duplicate_target')
        seen.add(entity)
        desired = target['values'].get(profile)
        if desired is None:
            continue
        current = readings.get(entity)
        if current in (None, '', 'unknown', 'unavailable'):
            blockers.append(entity)
            continue
        if entity.startswith(('switch.', 'input_boolean.')) and current not in ('on', 'off'):
            blockers.append(entity)
            continue
        if entity.startswith(('select.', 'input_select.')) and desired not in (options or {}).get(entity, ()):
            blockers.append(entity)
            continue
        if current != desired:
            changes.append(PlannedChange(entity, current, desired))
    return changes, blockers


def save_target(targets, entity_id, values, restore_home=False):
    target = validate_target(entity_id, values, restore_home)
    return [t for t in targets if t['entity_id'] != entity_id] + [target]


def remove_target(targets, entity_id):
    return [t for t in targets if t['entity_id'] != entity_id]
