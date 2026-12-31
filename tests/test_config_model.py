import unittest
from custom_components.home_presence_control_center.config_model import (
    defaults, make_source, save_resident, save_source, remove_source,
)
from custom_components.home_presence_control_center.presence import (
    Presence as P, Reading, evaluate_details, resolve_person, DepartureDelay,
)


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.people = save_resident([], "Resident", "any")
        self.tracker = make_source("device_tracker.phone", "home", "not_home")
        self.motion = make_source("binary_sensor.motion", "on", "")
        self.people = save_source(self.people, "Resident", self.tracker)
        self.people = save_source(self.people, "Resident", self.motion)

    def test_source_mapping(self):
        self.assertEqual(self.motion["away"], [])
        self.assertEqual(defaults("device_tracker.phone"), ("home", "not_home"))
        self.assertEqual(defaults("binary_sensor.motion"), ("on", ""))
        self.assertEqual(make_source("sensor.x", "yes, yes", "no", 60)["present"], ["yes"])

    def test_invalid_mapping(self):
        for args in [("sensor.x", "", "off"), ("sensor.x", "on", "on"),
                     ("sensor.x", "unknown", ""), ("sensor.x", "on", "unavailable"),
                     ("light.x", "on", ""), ("sensor.x", "on", "", -1)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                make_source(*args)

    def test_duplicate_sources_and_residents(self):
        with self.assertRaisesRegex(ValueError, "duplicate_resident"):
            save_resident(self.people, "Resident", "any")
        with self.assertRaisesRegex(ValueError, "duplicate_source"):
            save_source(self.people, "Resident", self.tracker)

    def test_edit_preserves_sources(self):
        people = save_resident(self.people, "Renamed", "priority", "Resident")
        self.assertEqual(people[0]["sources"], self.people[0]["sources"])
        self.assertEqual(self.people[0]["name"], "Resident")
        updated = make_source("device_tracker.phone", "home", "work,not_home", 120)
        people = save_source(people, "Renamed", updated, "device_tracker.phone")
        self.assertEqual(people[0]["sources"][0], updated)
        people = save_source(people, "Renamed", self.motion, "binary_sensor.motion", first=True)
        self.assertEqual(people[0]["sources"][0], self.motion)
        self.assertEqual(remove_source(people, "Renamed", "binary_sensor.motion")[0]["sources"], [updated])

    def test_positive_only(self):
        readings = {"device_tracker.phone": Reading("not_home"), "binary_sensor.motion": Reading("off")}
        result, details = evaluate_details(self.people, readings)
        self.assertEqual(result["Resident"], P.AWAY)
        self.assertTrue(details["Resident"]["binary_sensor.motion"]["positive_only"])
        readings["binary_sensor.motion"] = Reading("on")
        self.assertEqual(evaluate_details(self.people, readings)[0]["Resident"], P.PRESENT)
        readings.pop("device_tracker.phone")
        self.assertEqual(evaluate_details(self.people, readings)[0]["Resident"], P.PRESENT)
        readings["binary_sensor.motion"] = Reading("off")
        self.assertEqual(evaluate_details(self.people, readings)[0]["Resident"], P.UNCERTAIN)

    def test_only_positive_source_or_no_sources_never_away(self):
        people = remove_source(self.people, "Resident", "device_tracker.phone")
        self.assertEqual(evaluate_details(people, {"binary_sensor.motion": Reading("off")})[0]["Resident"], P.UNCERTAIN)
        people = remove_source(people, "Resident", "binary_sensor.motion")
        self.assertEqual(evaluate_details(people, {})[0]["Resident"], P.UNCERTAIN)

    def test_priority_does_not_ignore_positive_or_promote_unknown(self):
        self.assertEqual(resolve_person([P.AWAY, P.PRESENT], "priority"), P.PRESENT)
        self.assertEqual(resolve_person([P.UNCERTAIN, P.AWAY], "priority"), P.UNCERTAIN)
        self.assertEqual(resolve_person([P.AWAY, P.UNCERTAIN], "priority"), P.AWAY)

    def test_delay_diagnostics(self):
        delay = DepartureDelay(10)
        self.assertIsNone(delay.remaining(100))
        delay.update(P.AWAY, 100)
        self.assertEqual(delay.remaining(105), 5)
        delay.update(P.PRESENT, 106)
        self.assertIsNone(delay.remaining(106))
