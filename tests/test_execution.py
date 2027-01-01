import asyncio
import unittest
from copy import deepcopy

from custom_components.home_presence_control_center.execution import (
    Executor, control_conflicts, effective_profile, prepare, service_command, validate_journal,
)
from custom_components.home_presence_control_center.profiles import validate_target


class FakeDevices:
    def __init__(self):
        self.states = {"switch.push": "off", "select.spot": "schedule"}
        self.options = {"select.spot": ["off", "schedule", "smart"]}
        self.targets = [
            validate_target("switch.push", {"home": "off", "away": "on"}),
            validate_target("select.spot", {"away": "smart", "night": "off"}, True),
        ]
        self.events = []
        self.saved = None
        self.allowed = True
        self.fail_save = False
        self.fail_apply = None
        self.confirm = True

    def read(self):
        return dict(self.states), deepcopy(self.options)

    async def save(self, data):
        if self.fail_save:
            raise OSError("disk")
        self.saved = deepcopy(data)
        self.events.append(("save", self.saved))

    async def apply(self, entity, value):
        self.events.append(("apply", entity, value))
        if self.fail_apply == entity:
            raise RuntimeError("service failed")
        if self.confirm:
            self.states[entity] = value

    def executor(self, conflicts=()):
        return Executor(self.targets, validate_journal(self.saved), self.read, self.save,
                        self.apply, lambda _: self.allowed, conflicts)


class ExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = FakeDevices()

    async def test_roundtrip_restart(self):
        f = self.f
        runner = f.executor()
        self.assertEqual((await runner.run("away")).status, "applied")
        self.assertEqual(f.states, {"switch.push": "on", "select.spot": "smart"})
        self.assertEqual(f.saved, {"originals": {"select.spot": "schedule"}})
        self.assertLess(f.events.index(("save", f.saved)), f.events.index(("apply", "select.spot", "smart")))
        runner = f.executor()  # new instance simulates restart
        self.assertEqual((await runner.run("night")).status, "applied")
        self.assertEqual(f.states["select.spot"], "off")
        self.assertEqual(f.saved["originals"]["select.spot"], "schedule")
        runner = f.executor()
        self.assertEqual((await runner.run("home")).status, "applied")
        self.assertEqual(f.states, {"switch.push": "off", "select.spot": "schedule"})
        self.assertEqual(f.saved, {"originals": {}})

    async def test_hold_and_disabled_never_write(self):
        f = self.f
        self.assertEqual((await f.executor().run("hold")).status, "held")
        f.allowed = False
        self.assertEqual((await f.executor().run("away")).status, "held")
        self.assertFalse(f.events)

    async def test_blocker_prevents_all_changes(self):
        f = self.f
        f.states["select.spot"] = "unavailable"
        result = await f.executor().run("away")
        self.assertEqual(result.status, "blocked")
        self.assertFalse(f.events)

    async def test_sensor_target_conflict(self):
        f = self.f
        result = await f.executor(("switch.push",)).run("away")
        self.assertEqual(result.status, "blocked")
        self.assertFalse(f.events)

    async def test_failed_save_prevents_target_call(self):
        f = self.f
        f.fail_save = True
        result = await f.executor().run("away")
        self.assertEqual(result.status, "failed")
        self.assertEqual(f.events, [])
        self.assertEqual(f.states["switch.push"], "off")
        self.assertEqual(f.states["select.spot"], "schedule")

    async def test_failed_service_keeps_snapshot_and_stops(self):
        f = self.f
        f.targets.reverse()
        f.fail_apply = "select.spot"
        result = await f.executor().run("away")
        self.assertEqual(result.status, "failed")
        self.assertEqual(f.saved["originals"], {"select.spot": "schedule"})
        self.assertEqual(f.states["switch.push"], "off")

    async def test_unconfirmed_stops_remaining(self):
        f = self.f
        f.targets.reverse()
        f.confirm = False
        result = await f.executor().run("away")
        self.assertEqual(result.status, "unconfirmed")
        self.assertEqual(f.saved["originals"], {"select.spot": "schedule"})
        self.assertEqual(f.states["switch.push"], "off")

    async def test_presence_change_after_snapshot_stops_call(self):
        f = self.f
        f.targets.reverse()
        runner = f.executor()
        async def save_then_hold(data):
            await f.save(data)
            f.allowed = False
        runner.save = save_then_hold
        result = await runner.run("away")
        self.assertEqual(result.status, "held")
        self.assertFalse(any(event[0] == "apply" for event in f.events))

    async def test_manual_change_between_calls_stops(self):
        f = self.f
        runner = f.executor()
        async def apply_then_change(entity, value):
            await f.apply(entity, value)
            f.states["select.spot"] = "off"
        runner.apply = apply_then_change
        result = await runner.run("away")
        self.assertEqual(result.status, "state_changed")
        self.assertEqual(f.states["select.spot"], "off")

    async def test_orphan_snapshot_blocks(self):
        f = self.f
        await f.executor().run("away")
        f.targets.pop()
        f.events.clear()
        result = await f.executor().run("home")
        self.assertEqual(result.status, "blocked")
        self.assertFalse(f.events)

    async def test_removed_option_blocks_restore_and_preserves_journal(self):
        f = self.f
        await f.executor().run("away")
        f.options["select.spot"].remove("schedule")
        f.events.clear()
        result = await f.executor().run("home")
        self.assertEqual(result.status, "blocked")
        self.assertEqual(f.saved["originals"]["select.spot"], "schedule")
        self.assertFalse(f.events)

    async def test_noop_does_not_snapshot(self):
        f = self.f
        f.states["select.spot"] = "smart"
        await f.executor().run("away")
        self.assertIsNone(f.saved)

    async def test_cancel_during_apply_retains_journal(self):
        f = self.f
        f.targets.reverse()
        runner = f.executor()
        async def cancel_apply(entity, value):
            raise asyncio.CancelledError
        runner.apply = cancel_apply
        with self.assertRaises(asyncio.CancelledError):
            await runner.run("away")
        self.assertEqual(f.saved["originals"], {"select.spot": "schedule"})

    async def test_invalid_original_blocks_before_any_action(self):
        f = self.f
        f.states["select.spot"] = "unsupported"
        result = await f.executor().run("away")
        self.assertEqual(result.status, "blocked")
        self.assertFalse(f.events)

    async def test_restore_failure_preserves_pending(self):
        f = self.f
        await f.executor().run("away")
        f.fail_apply = "select.spot"
        result = await f.executor().run("home")
        self.assertEqual(result.status, "failed")
        self.assertEqual(f.saved["originals"], {"select.spot": "schedule"})

    async def test_invalid_switch_state_blocks_all(self):
        f = self.f
        f.states["switch.push"] = "unexpected"
        self.assertEqual((await f.executor().run("away")).status, "blocked")
        self.assertFalse(f.events)

    async def test_hold_after_last_restore_retains_journal(self):
        f = self.f
        await f.executor().run("away")
        runner = f.executor()
        async def apply_then_hold(entity, value):
            await f.apply(entity, value)
            if entity == "select.spot":
                f.allowed = False
        runner.apply = apply_then_hold
        self.assertEqual((await runner.run("home")).status, "held")
        self.assertEqual(f.saved["originals"], {"select.spot": "schedule"})

    async def test_malformed_target_blocks_execution(self):
        f = self.f
        f.targets.append({"entity_id": "switch.bad.name", "values": {"away": "on"}})
        self.assertEqual((await f.executor().run("away")).status, "failed")
        self.assertFalse(f.events)


class PolicyTests(unittest.TestCase):
    def test_control_modes(self):
        self.assertEqual(effective_profile("monitor", "away"), "away")
        self.assertEqual(effective_profile("automatic", "hold"), "hold")
        self.assertEqual(effective_profile("manual", "hold", "night"), "night")
        self.assertEqual(effective_profile("invalid", "away"), "hold")
        self.assertEqual(effective_profile("manual", "away", "invalid"), "hold")

    def test_allowed_service_commands(self):
        self.assertEqual(service_command("switch.push", "on"),
                         ("switch", "turn_on", {"entity_id": "switch.push"}))
        self.assertEqual(service_command("select.spot", "smart"),
                         ("select", "select_option", {"entity_id": "select.spot", "option": "smart"}))
        for entity, state in [("alarm_control_panel.alarm", "off"), ("switch.push", "toggle")]:
            with self.assertRaises(ValueError):
                service_command(entity, state)

    def test_invalid_journal_rejected(self):
        for bad in [{}, {"originals": []}, {"originals": {"switch.push": "unknown"}},
                    {"originals": {"lock.door": "locked"}}]:
            with self.assertRaises(ValueError):
                validate_journal(bad)

    def test_exclusive_fixed_and_dynamic_home(self):
        with self.assertRaises(ValueError):
            validate_target("switch.push", {"home": "off", "away": "on"}, True)

    def test_conflicts(self):
        self.assertEqual(control_conflicts({"people": [{"sources": [{"entity_id": "switch.push"}]}],
                                            "targets": [{"entity_id": "switch.push"}]}), ["switch.push"])

    def test_internal_entity_conflicts(self):
        config = {"people": [{"sources": [{"entity_id": "sensor.renamed_hpcc"}]}],
                  "targets": [{"entity_id": "select.renamed_hpcc"}]}
        self.assertEqual(control_conflicts(config, {"sensor.renamed_hpcc", "select.renamed_hpcc"}),
                         ["select.renamed_hpcc", "sensor.renamed_hpcc"])
        self.assertEqual(control_conflicts(config), [])

    def test_preview_dynamic_home(self):
        f = FakeDevices()
        f.states["select.spot"] = "smart"
        changes, blockers = prepare("home", f.targets, f.states, f.options, {"select.spot": "schedule"})
        self.assertEqual([(c.entity_id, c.desired) for c in changes], [("select.spot", "schedule")])
        self.assertFalse(blockers)
