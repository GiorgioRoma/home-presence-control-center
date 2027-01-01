"""Local, dependency-free execution policy and durable restoration journal."""
from dataclasses import dataclass
from copy import deepcopy

from .profiles import PROFILES, plan, validate_target

MODES = ("monitor", "automatic", "manual")


def effective_profile(mode, recommended, manual="hold"):
    if mode == "manual" and manual in (*PROFILES, "hold"):
        return manual
    return recommended if mode in ("monitor", "automatic") else "hold"


def control_conflicts(config, internal=()):
    sources = {s["entity_id"] for p in config.get("people", []) for s in p["sources"]}
    sources.update(config.get("occupancy", []))
    if config.get("alarm"):
        sources.add(config["alarm"])
    targets = {t["entity_id"] for t in config.get("targets", [])}
    return sorted((sources & targets) | ((sources | targets) & set(internal)))


def validate_journal(data):
    if data is None:
        return {}
    if not isinstance(data, dict) or set(data) != {"originals"} or not isinstance(data["originals"], dict):
        raise ValueError("invalid_journal")
    for entity, state in data["originals"].items():
        validate_target(entity, {"home": state})
    return dict(data["originals"])


def prepare(profile, targets, readings, options, originals):
    """Expand dynamic home restoration and block orphaned snapshots."""
    if profile == "hold":
        return [], []
    configured = {t["entity_id"]: t for t in targets}
    orphaned = sorted(e for e in originals
                      if e not in configured or not configured[e].get("restore_home"))
    expanded = []
    for t in targets:
        values = dict(t["values"])
        validate_target(t["entity_id"], values, t.get("restore_home", False))
        if t.get("restore_home"):
            values.pop("home", None)
            if t["entity_id"] in originals:
                values["home"] = originals[t["entity_id"]]
        expanded.append({"entity_id": t["entity_id"], "values": values})
    changes, blockers = plan(profile, expanded, readings, options)
    # Restoration must be feasible at capture time. Never persist an invalid
    # or unselectable original state, even if the desired state is valid.
    for change in changes:
        entity = change.entity_id
        if profile != "home" and configured[entity].get("restore_home") and entity not in originals:
            try:
                validate_target(entity, {"home": change.current})
                if entity.startswith(("select.", "input_select.")) and change.current not in options.get(entity, ()):
                    raise ValueError("unselectable_original")
            except ValueError:
                blockers.append(entity)
    return changes, sorted(set(blockers + orphaned))


def service_command(entity, value):
    """Restrict service calls to supported domains and explicit destinations."""
    validate_target(entity, {"home": value})
    domain = entity.split(".", 1)[0]
    if domain in ("switch", "input_boolean"):
        return domain, "turn_on" if value == "on" else "turn_off", {"entity_id": entity}
    return domain, "select_option", {"entity_id": entity, "option": value}


@dataclass(frozen=True)
class Result:
    status: str
    applied: tuple = ()
    blockers: tuple = ()


class Executor:
    """One transaction at a time (caller serializes). Never retries a failed command.

    read() returns (state mapping, options mapping), save(data) must persist before
    returning, and apply(entity, value) must confirm the reported state or raise.
    """
    def __init__(self, targets, originals, read, save, apply, allowed, conflicts=()):
        self.targets = deepcopy(targets)
        self.originals = dict(originals)
        self.read, self.save, self.apply, self.allowed = read, save, apply, allowed
        self.conflicts = tuple(conflicts)

    async def _persist(self, originals):
        await self.save({"originals": dict(originals)})
        self.originals = originals

    async def run(self, profile):
        applied = []
        if profile == "hold" or not self.allowed(profile):
            return Result("held")
        if self.conflicts:
            return Result("blocked", blockers=self.conflicts)
        try:
            readings, options = self.read()
            changes, blockers = prepare(profile, self.targets, readings, options, self.originals)
            if blockers:
                return Result("blocked", blockers=tuple(blockers))
            restore = {t["entity_id"] for t in self.targets if t.get("restore_home")}
            # Persist all originals before the first device call so a storage
            # failure cannot partially apply an otherwise valid profile.
            if profile != "home":
                additions = {c.entity_id: c.current for c in changes
                             if c.entity_id in restore and c.entity_id not in self.originals}
                if additions:
                    await self._persist({**self.originals, **additions})
            for change in changes:
                if self.conflicts:
                    return Result("blocked", tuple(applied), self.conflicts)
                if not self.allowed(profile):
                    return Result("held", tuple(applied))
                readings, options = self.read()
                fresh, blockers = prepare(profile, self.targets, readings, options, self.originals)
                if blockers:
                    return Result("blocked", tuple(applied), tuple(blockers))
                current = next((c for c in fresh if c.entity_id == change.entity_id), None)
                if current is None:
                    continue
                if current != change:
                    return Result("state_changed", tuple(applied), (change.entity_id,))
                entity = change.entity_id
                if not self.allowed(profile):
                    return Result("held", tuple(applied))
                await self.apply(entity, change.desired)
                if self.read()[0].get(entity) != change.desired:
                    return Result("unconfirmed", tuple(applied), (entity,))
                applied.append(entity)
            if not self.allowed(profile):
                return Result("held", tuple(applied))
            if profile == "home":
                readings, _ = self.read()
                remaining = {e: v for e, v in self.originals.items() if readings.get(e) != v}
                if remaining != self.originals:
                    await self._persist(remaining)
                if remaining:
                    return Result("unconfirmed", tuple(applied), tuple(sorted(remaining)))
            return Result("applied", tuple(applied))
        except Exception:
            # Do not log device values or exception payloads; retain the durable
            # journal and stop remaining work until a new explicit transition.
            return Result("failed", tuple(applied))
