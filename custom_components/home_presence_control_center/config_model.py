"""Pure validation and editing helpers for the native configuration flow."""
from copy import deepcopy
from math import isfinite

RULES = ("any", "all", "priority")
RESERVED = {"unknown", "unavailable"}
DOMAINS = ("person", "device_tracker", "binary_sensor", "input_boolean", "sensor", "switch")


def states(value):
    return list(dict.fromkeys(s.strip() for s in value.split(",") if s.strip()))


def make_source(entity_id, present_states, away_states="", max_age=0):
    present, away = states(present_states), states(away_states)
    if (entity_id.partition(".")[0] not in DOMAINS or not entity_id.partition(".")[2]
            or not present or set(present) & set(away)
            or (set(present) | set(away)) & RESERVED
            or not isfinite(max_age) or not 0 <= max_age <= 86400):
        raise ValueError("invalid_source")
    return {"entity_id": entity_id, "present": present, "away": away, "max_age": max_age or None}


def defaults(entity_id):
    return ("home", "not_home") if entity_id.startswith(("person.", "device_tracker.")) else ("on", "")


def save_resident(people, name, rule, original=None):
    """Preserve previous sources and order when renaming or changing a rule."""
    name = name.strip()
    result = deepcopy(people)
    if not name or rule not in RULES:
        raise ValueError("invalid_resident")
    if any(p["name"] == name and p["name"] != original for p in result):
        raise ValueError("duplicate_resident")
    if original is None:
        result.append({"name": name, "rule": rule, "sources": []})
    else:
        person = next(p for p in result if p["name"] == original)
        person.update(name=name, rule=rule)
    return result


def save_source(people, name, source, original=None, first=False):
    result = deepcopy(people)
    sources = next(p["sources"] for p in result if p["name"] == name)
    entity = source["entity_id"]
    if any(s["entity_id"] == entity and s["entity_id"] != original for s in sources):
        raise ValueError("duplicate_source")
    index = next((i for i, s in enumerate(sources) if s["entity_id"] == original), len(sources))
    if original is not None:
        sources.pop(index)
    sources.insert(0 if first else index, deepcopy(source))
    return result


def remove_source(people, name, entity_id):
    result = deepcopy(people)
    person = next(p for p in result if p["name"] == name)
    person["sources"] = [s for s in person["sources"] if s["entity_id"] != entity_id]
    return result
