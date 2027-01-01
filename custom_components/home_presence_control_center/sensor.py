"""Presence monitor and opt-in, serialized local profile controller."""
import asyncio
from contextlib import suppress
from dataclasses import asdict
from datetime import timedelta
from time import monotonic

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import DOMAIN, internal_entities
from .execution import (Executor, Result, control_conflicts, effective_profile, prepare,
                        service_command, validate_journal)
from .presence import DepartureDelay, Reading, Source, classify, evaluate_details, household, recommend


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PresenceMonitor(entry)])


class PresenceMonitor(SensorEntity):
    _attr_should_poll = False
    _attr_name = "Home Presence Control Center"
    _attr_icon = "mdi:home-account"

    def __init__(self, entry):
        self._attr_unique_id = entry.entry_id + "_presence"
        self.entry_id = entry.entry_id
        self.config = {**entry.data, **entry.options}
        self.delay = DepartureDelay(self.config.get("departure_delay", 600))
        self.mode = self.config.get("control_mode", "monitor")
        if self.mode not in ("monitor", "automatic", "manual"):
            self.mode = "monitor"
        self.targets = self.config.get("targets", [])
        self.conflicts = control_conflicts(self.config)
        self._desired = "hold"
        self._generation = 0
        self._attempted = -1
        self._task = None
        self._stopping = False
        self._journal_error = False
        self._result = Result("monitor" if self.mode == "monitor" else "held")

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.store = Store(self.hass, 1, f"{DOMAIN}.{self.entry_id}.restoration", private=True)
        try:
            originals = validate_journal(await self.store.async_load())
        except Exception:
            originals = {}
            self._journal_error = True
        self.executor = Executor(self.targets, originals, self._read_targets,
                                 self.store.async_save, self._apply, lambda _: False, self.conflicts)
        entities = {s["entity_id"] for p in self.config.get("people", []) for s in p["sources"]}
        entities.update(self.config.get("occupancy", []))
        entities.update(t["entity_id"] for t in self.targets)
        if self.config.get("alarm"):
            entities.add(self.config["alarm"])
        entities -= internal_entities(self.hass, self.entry_id) | {self.entity_id}
        if entities:
            self.async_on_remove(async_track_state_change_event(self.hass, list(entities), self._update))
        self.async_on_remove(async_track_time_interval(self.hass, self._update, timedelta(seconds=15)))
        self._update()

    async def async_will_remove_from_hass(self):
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        await super().async_will_remove_from_hass()

    def _read_targets(self):
        states = {t["entity_id"]: self.hass.states.get(t["entity_id"]) for t in self.targets}
        return ({k: v.state for k, v in states.items() if v is not None},
                {k: v.attributes.get("options", []) for k, v in states.items() if v is not None})

    async def _apply(self, entity, value):
        domain, service, data = service_command(entity, value)
        # One request, no retransmission. Service completion alone is not
        # confirmation; allow a bounded time for the entity state to update.
        async with asyncio.timeout(20):
            await self.hass.services.async_call(domain, service, data, blocking=True)
            while self._read_targets()[0].get(entity) != value:
                await asyncio.sleep(0.25)

    async def _execute(self, profile, generation):
        self.executor.allowed = lambda p: (not self._stopping and not self._journal_error
                                            and self.mode != "monitor" and p == self._desired
                                            and generation == self._generation)
        try:
            self._result = await self.executor.run(profile)
        finally:
            self._task = None
            if not self._stopping:
                self._update()

    @callback
    def _update(self, _event=None):
        if self._stopping:
            return
        now = dt_util.utcnow()
        internal = internal_entities(self.hass, self.entry_id) | {self.entity_id}
        self.conflicts = control_conflicts(self.config, internal)
        self.executor.conflicts = tuple(self.conflicts)

        def read(entity):
            if entity in internal:
                return None
            state = self.hass.states.get(entity)
            if state is None:
                return None
            reported = getattr(state, "last_reported", state.last_updated)
            return Reading(state.state, max(0, (now - reported).total_seconds()))

        people = self.config.get("people", [])
        readings = {s["entity_id"]: read(s["entity_id"]) for p in people for s in p["sources"]}
        results, details = evaluate_details(people, readings)
        occupancy = [classify(Source(e, ("on",), ("off",)), read(e)) for e in self.config.get("occupancy", [])]
        candidate = household(results.values(), occupancy)
        tick = monotonic()
        presence = self.delay.update(candidate, tick)
        alarm = self.config.get("alarm")
        alarm_reading = read(alarm) if alarm else None
        decision = recommend(presence, alarm_reading.state if alarm_reading else "unavailable" if alarm else None)
        desired = effective_profile(self.mode, decision.profile, self.config.get("manual_profile", "hold"))
        if desired != self._desired:
            self._desired = desired
            self._generation += 1
        readings, options = self._read_targets()
        try:
            changes, blockers = prepare(desired, self.targets, readings, options, self.executor.originals)
            invalid = False
        except (ValueError, KeyError, TypeError):
            changes, blockers, invalid = [], [], True
        status = self._result.status
        if self._journal_error:
            status = "journal_error"
        elif invalid:
            status = "invalid_configuration"
        elif self.mode == "monitor":
            status = "monitor"
        elif desired == "hold":
            status = "held"
        elif self._task is not None:
            status = "running"
        elif self._attempted != self._generation:
            self._attempted = self._generation
            status = "running"
            # A no-op (or blocked) execution can finish without suspending.
            # Defer the task so _execute cannot clear _task before assignment.
            self._task = self.hass.async_create_task(
                self._execute(desired, self._generation), eager_start=False
            )
        self._attr_native_value = decision.presence.value
        self._attr_extra_state_attributes = {
            "mode": "monitor_only" if self.mode == "monitor" else self.mode,
            "recommended_profile": decision.profile, "selected_profile": desired,
            "reason": decision.reason, "residents": {k: v.value for k, v in results.items()},
            "profile_preview": [asdict(c) for c in changes],
            "profile_blockers": sorted(set(blockers) | set(self.conflicts) | set(self._result.blockers)),
            "execution_status": status, "last_applied_entities": list(self._result.applied),
            "pending_restorations": sorted(self.executor.originals),
            "sources": details, "candidate": candidate.value,
            "departure_remaining_seconds": self.delay.remaining(tick),
        }
        self.async_write_ha_state()
