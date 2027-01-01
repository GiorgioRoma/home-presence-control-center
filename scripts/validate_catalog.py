"""Validate HPCC packaging against actual Marketplace or HACS schemas offline.

For HACS 2.0.5 use --hacs-config with a disposable config directory containing
custom_components/hacs from its official release ZIP. Do not supply tokens.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'home_presence_control_center'
COMPONENT = ROOT / 'custom_components' / DOMAIN


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hacs-config', type=Path)
    args = parser.parse_args()
    hacs = json.loads((ROOT / 'hacs.json').read_text())
    manifest = json.loads((COMPONENT / 'manifest.json').read_text())
    if args.hacs_config:
        sys.path.insert(0, str(args.hacs_config.resolve()))
        from custom_components.hacs.repositories.base import HacsManifest
        from custom_components.hacs.utils.validate import HACS_MANIFEST_JSON_SCHEMA, INTEGRATION_MANIFEST_JSON_SCHEMA
        parsed = HacsManifest.from_dict(HACS_MANIFEST_JSON_SCHEMA(hacs))
        INTEGRATION_MANIFEST_JSON_SCHEMA(manifest)
        assert parsed.name == manifest['name']
        assert not parsed.content_in_root and not parsed.zip_release
        version = json.loads((args.hacs_config / 'custom_components/hacs/manifest.json').read_text())['version']
        print(f'PASS HACS {version} actual manifest schemas')
    else:
        from homeassistant.components.marketplace.repositories.base import RepositoryManifest
        from homeassistant.components.marketplace.repositories.integration import _check_loadable_manifest
        from homeassistant.const import __version__
        parsed = RepositoryManifest.from_dict(hacs)
        assert parsed.name == manifest['name']
        assert parsed.homeassistant == hacs['homeassistant']
        assert not parsed.content_in_root and not parsed.zip_release
        _check_loadable_manifest(COMPONENT, DOMAIN)
        print(f'PASS HA {__version__} Marketplace actual manifest validation')
    assert manifest['domain'] == DOMAIN
    assert manifest['config_flow'] is True
    assert (COMPONENT / 'brand/icon.png').is_file()
    assert (COMPONENT / 'brand/icon@2x.png').is_file()

if __name__ == '__main__':
    main()
