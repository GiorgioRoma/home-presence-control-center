import unittest
from custom_components.home_presence_control_center.manual import manual_options
from custom_components.home_presence_control_center.dashboard import build_view

class ManualTests(unittest.TestCase):
    def test_requires_manual(self):
        for mode in ('monitor', 'automatic', None):
            with self.assertRaises(ValueError):
                manual_options({'control_mode': mode}, {}, 'away')
    def test_options_override_data(self):
        with self.assertRaises(ValueError):
            manual_options({'control_mode': 'manual'}, {'control_mode': 'monitor'}, 'away')
    def test_preserves_options(self):
        original = {'control_mode': 'manual', 'targets': []}
        for profile in ('home', 'away', 'night', 'hold'):
            self.assertEqual(manual_options({}, original, profile), {**original, 'manual_profile': profile})
        self.assertNotIn('manual_profile', original)
    def test_invalid_profile(self):
        with self.assertRaises(ValueError):
            manual_options({'control_mode': 'manual'}, {}, 'automatic')
    def test_dashboard_control(self):
        view = build_view('sensor.example', 'it', 'select.example')
        self.assertEqual(view['cards'][1]['entities'], ['select.example'])
        self.assertFalse(view['cards'][1]['show_header_toggle'])
    def test_invalid_selector(self):
        with self.assertRaises(ValueError):
            build_view('sensor.example', 'it', 'switch.example')
