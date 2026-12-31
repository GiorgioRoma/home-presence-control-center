"""Offline distribution checks; not a substitute for HA runtime tests."""
import json
from pathlib import Path
import unittest
from custom_components.home_presence_control_center.dashboard import build_view

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components' / 'home_presence_control_center'

class PackagingTests(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((COMPONENT / 'manifest.json').read_text())
        self.assertEqual(manifest['domain'], COMPONENT.name)
        self.assertTrue(manifest['config_flow'])
        self.assertRegex(manifest['version'], r'^\d+\.\d+\.\d+-alpha\.\d+$')
        self.assertEqual(manifest['requirements'], [])
        for name in ('__init__', 'config_flow', 'sensor', 'select'):
            self.assertTrue((COMPONENT / (name + '.py')).is_file())

    def test_hacs(self):
        hacs = json.loads((ROOT / 'hacs.json').read_text())
        self.assertEqual(hacs['name'], json.loads((COMPONENT / 'manifest.json').read_text())['name'])
        self.assertRegex(hacs['homeassistant'], r'^\d{4}\.\d+\.\d+$')
        for name in ('README.md', 'LICENSE', 'CHANGELOG.md'):
            self.assertTrue((ROOT / name).is_file())

    def test_translation_keys(self):
        def shape(obj):
            return {k: shape(v) for k,v in obj.items()} if isinstance(obj, dict) else None
        strings = shape(json.loads((COMPONENT / 'strings.json').read_text()))
        for lang in ('it', 'en'):
            self.assertEqual(strings, shape(json.loads((COMPONENT / 'translations' / (lang + '.json')).read_text())))

    def test_dashboard_examples(self):
        for lang in ('it', 'en'):
            data = json.loads((ROOT / 'dashboards' / (lang + '.json')).read_text())
            self.assertEqual(data['views'], [build_view('sensor.home_presence_control_center', lang, 'select.hpcc_manual_profile')])
