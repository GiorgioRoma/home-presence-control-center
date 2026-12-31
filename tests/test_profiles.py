import unittest
from custom_components.home_presence_control_center.profiles import plan, validate_target

class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.targets = [validate_target('switch.example', {'home':'off','away':'on'}), validate_target('select.example', {'home':'off','away':'auto'})]
        self.readings = {'switch.example':'off','select.example':'off'}
        self.options = {'select.example':['off','auto']}
    def test_away(self):
        changes, blockers = plan('away', self.targets, self.readings, self.options)
        self.assertEqual([c.desired for c in changes], ['on','auto'])
        self.assertFalse(blockers)
    def test_hold(self):
        self.assertEqual(plan('hold', self.targets, {}), ([], []))
    def test_home_noop(self):
        self.assertEqual(plan('home', self.targets, self.readings, self.options), ([], []))
    def test_missing(self):
        self.assertEqual(len(plan('away', self.targets, {})[1]), 2)
    def test_invalid_option(self):
        self.assertIn('select.example', plan('away', self.targets, self.readings)[1])
    def test_night_unconfigured(self):
        self.assertEqual(plan('night', self.targets, {}), ([], []))
    def test_invalid_target(self):
        for entity, values in [('lock.example', {'away':'on'}), ('switch.example', {'away':'auto'}), ('select.example', {'away':'unknown'})]:
            with self.assertRaises(ValueError): validate_target(entity, values)
    def test_duplicate(self):
        with self.assertRaises(ValueError): plan('away', self.targets * 2, self.readings, self.options)

    def test_save_target(self):
        from custom_components.home_presence_control_center.profiles import save_target
        result = save_target(self.targets, 'switch.example', {'home':'on'})
        self.assertEqual(len(result), 2)
        self.assertEqual(result[-1]['values'], {'home':'on'})
        self.assertEqual(self.targets[0]['values']['home'], 'off')

    def test_remove_target(self):
        from custom_components.home_presence_control_center.profiles import remove_target
        self.assertEqual(remove_target(self.targets, 'switch.example'), self.targets[1:])
