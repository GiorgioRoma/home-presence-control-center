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

    def test_mobile_preview_and_unset_countdown(self):
        for lang in ('it', 'en'):
            view = build_view('sensor.example', lang, 'select.example')
            preview = next(c['content'] for c in view['cards'] if 'profile_preview' in c.get('content', ''))
            self.assertIn('item.entity_id', preview)
            self.assertIn('item.current', preview)
            self.assertIn('item.desired', preview)
            self.assertNotIn('to_json', preview)
            control = view['cards'][-1]['content']
            self.assertIn('departure_remaining_seconds', control)
            self.assertIn('remaining is none', control)
            self.assertIn('manual', control)
