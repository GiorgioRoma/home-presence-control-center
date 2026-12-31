#!/usr/bin/env python3
"""Generate a separate native dashboard locally; never connect to HA."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from custom_components.home_presence_control_center.dashboard import build_view


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sensor', required=True)
    parser.add_argument('--manual-select')
    parser.add_argument('--language', choices=['it', 'en'], default='it')
    args = parser.parse_args()
    try:
        view = build_view(args.sensor, args.language, args.manual_select)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({'views': [view]}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
