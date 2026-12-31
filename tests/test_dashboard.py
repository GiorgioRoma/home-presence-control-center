import json
import unittest
from custom_components.home_presence_control_center.dashboard import build_view


class DashboardTests(unittest.TestCase):
    def test_native_cards(self):
        view = build_view('sensor.example')
        self.assertEqual(len(view['cards']), 8)
        self.assertEqual(view['cards'][0]['entities'][0], 'sensor.example')
        self.assertFalse(view['cards'][0]['show_header_toggle'])
        self.assertNotIn('tap_action', json.dumps(view))

    def test_diagnostics(self):
        output = json.dumps(build_view('sensor.example', 'en'))
        for field in ('residents', 'sources', 'profile_preview', 'profile_blockers', 'pending_restorations', 'last_applied_entities', 'execution_status'):
            self.assertIn(field, output)
        self.assertIn('positive_only', output)

    def test_validation(self):
        for entity in ('switch.example', "sensor.x');bad", 'sensor.', 'sensor.X'):
            with self.assertRaises(ValueError):
                build_view(entity)
        with self.assertRaises(ValueError):
            build_view('sensor.example', 'xx')

    def test_language(self):
        self.assertEqual(build_view('sensor.example')['cards'][1]['title'], 'Residenti')
        self.assertEqual(build_view('sensor.example', 'en')['cards'][1]['title'], 'Residents')
