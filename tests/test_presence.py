import unittest
from custom_components.home_presence_control_center.presence import (
    Presence as P, Source, Reading, classify, resolve_person, household, recommend, DepartureDelay, evaluate_people
)


class PresenceTests(unittest.TestCase):
    def test_explicit_mappings(self):
        s = Source("binary_sensor.phone", ("on",), ("off",))
        self.assertEqual(classify(s, Reading("on")), P.PRESENT)
        self.assertEqual(classify(s, Reading("off")), P.AWAY)

    def test_unknown_unavailable_missing(self):
        s = Source("device_tracker.phone")
        for value in (None, Reading("unknown"), Reading("unavailable"), Reading("work")):
            self.assertEqual(classify(s, value), P.UNCERTAIN)

    def test_stale(self):
        self.assertEqual(classify(Source("sensor.phone", max_age=60), Reading("home", 61)), P.UNCERTAIN)

    def test_ambiguous_mapping(self):
        self.assertEqual(classify(Source("sensor.x", ("on",), ("on",)), Reading("on")), P.UNCERTAIN)

    def test_any_positive(self):
        self.assertEqual(resolve_person([P.PRESENT, P.AWAY]), P.PRESENT)

    def test_any_unknown(self):
        self.assertEqual(resolve_person([P.AWAY, P.UNCERTAIN]), P.UNCERTAIN)

    def test_all_requires_agreement(self):
        self.assertEqual(resolve_person([P.PRESENT, P.AWAY], "all"), P.UNCERTAIN)

    def test_priority(self):
        self.assertEqual(resolve_person([P.UNCERTAIN, P.PRESENT, P.AWAY], "priority"), P.PRESENT)

    def test_empty(self):
        self.assertEqual(resolve_person([]), P.UNCERTAIN)
        self.assertEqual(household([]), P.UNCERTAIN)

    def test_household_no_false_absence(self):
        self.assertEqual(household([P.AWAY, P.UNCERTAIN]), P.UNCERTAIN)

    def test_household_positive(self):
        self.assertEqual(household([P.AWAY, P.PRESENT]), P.PRESENT)
        self.assertEqual(household([P.AWAY], [P.PRESENT]), P.PRESENT)

    def test_occupancy_clear_not_proof(self):
        self.assertEqual(household([], [P.AWAY]), P.UNCERTAIN)
        self.assertEqual(household([P.AWAY], [P.UNCERTAIN]), P.UNCERTAIN)

    def test_all_away(self):
        self.assertEqual(household([P.AWAY, P.AWAY]), P.AWAY)

    def test_alarm_night(self):
        self.assertEqual(recommend(P.PRESENT, "armed_night").profile, "night")
        self.assertEqual(recommend(P.AWAY, "armed_night").profile, "hold")

    def test_alarm_away_conflict(self):
        self.assertEqual(recommend(P.PRESENT, "armed_away").profile, "hold")
        self.assertEqual(recommend(P.UNCERTAIN, "armed_away").profile, "hold")
        self.assertEqual(recommend(P.AWAY, "armed_away").profile, "away")

    def test_alarm_disarmed_not_presence(self):
        self.assertEqual(recommend(P.UNCERTAIN, "disarmed").profile, "hold")
        self.assertEqual(recommend(P.AWAY, "disarmed").profile, "away")

    def test_alarm_unavailable(self):
        self.assertEqual(recommend(P.AWAY, "unavailable").profile, "hold")
        self.assertEqual(recommend(P.PRESENT, "triggered").profile, "hold")

    def test_delay_reset(self):
        d = DepartureDelay(10)
        self.assertEqual(d.update(P.AWAY, 100), P.UNCERTAIN)
        self.assertEqual(d.update(P.AWAY, 109), P.UNCERTAIN)
        self.assertEqual(d.update(P.UNCERTAIN, 109), P.UNCERTAIN)
        self.assertEqual(d.update(P.AWAY, 110), P.UNCERTAIN)
        self.assertEqual(d.update(P.AWAY, 120), P.AWAY)
        self.assertEqual(d.update(P.PRESENT, 121), P.PRESENT)

    def test_readings(self):
        p = [{"name":"Example", "sources":[{"entity_id":"binary_sensor.test","present":["on"],"away":["off"]}]}]
        self.assertEqual(evaluate_people(p, {"binary_sensor.test":Reading("on")}), {"Example":P.PRESENT})


if __name__ == "__main__":
    unittest.main()
