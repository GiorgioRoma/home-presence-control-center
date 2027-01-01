# Home Presence Control Center (HPCC)

Experimental custom integration for Home Assistant. **Monitor by default**: device control is opt-in. Validated against isolated Home Assistant Core instances, native configuration and dashboard UI, and catalog installation writers. Live catalog authentication and production devices remain unverified.

## Purpose

Combine existing Home Assistant entities to infer whether a household is present, away or uncertain. Use GPS only if residents choose it; compatible router presence, Bluetooth or manual helpers can supply explicit states instead. The integration does not scan networks, identify individuals or collect location data itself.

## Configuration (prototype)

After installation, add the integration in Settings → Devices & services (Home Presence Control Center is classified as a Helper). Set an optional native alarm panel, indoor occupancy entities and departure confirmation delay. In Configure:

1. Add residents with a unique, locally chosen name and fusion rule.
2. Open Manage resident and sources, select a resident, then Add source.
3. Choose an entity and map its exact internal states. Repeat for each source.
4. Edit or remove individual sources, move a source to first priority, rename a resident, change rules or remove residents.

Example mappings (illustrative, not automatically discovered):

| Source | Present | Away |
| --- | --- | --- |
| Router device tracker | home | not_home |
| Manual presence helper | on | off (only if this explicitly means away) |
| Indoor motion | on | (empty) |

Leave away states empty for positive-only evidence. An inactive motion sensor never proves absence. A positive-only source cannot establish absence or participate in the absence quorum; its positive reading overrides other sources. Unknown positive-only readings do not block independently confirmed absence; use a household occupancy sensor instead if its unavailability must block away. Unrecognized states remain uncertain. Optional expiry should only be used for sources that periodically report. The initial alpha.1 resident configuration remains readable without migration.

### Rules

- **any:** positive wins; all absence-capable sources must confirm away.
- **all:** all absence-capable sources must agree; disagreement yields uncertain.
- **priority:** any positive wins; only the first absence-capable source may confirm away. Move that source to first priority in the resident menu.
- Household presence is confirmed by any resident or positive indoor occupancy. Away requires all configured residents away, no unavailable household occupancy sources, and continuous configurable delay (default 10 minutes). No residents means uncertain unless occupancy confirms presence.
- Alarm is optional context only; night/home arming does not imply absence. Away arming alone never proves absence. Conflicts or unavailable alarm states yield hold.
- Restart resets departure confirmation. Opted-in control is retained across restart; monitor mode never writes.

The sensor reports presence, candidate presence before delay, remaining departure confirmation time, individual classifications, source classification, recommended profile and reason. Names and entity identifiers are local configuration and attributes; they are not transmitted by the integration. Home Assistant's recorder may store these local attributes.

## Profiles and execution (alpha.5)

Choose **Device profiles** in Configure and select each target. Supported domains are
switch, select, input_boolean and input_select. Use exact Home Assistant option
values. Configure separate Home, Away and Night values; empty means no action.

For a spotlight/select that must return to its previous setting, enable dynamic
restoration and leave Home empty. Before the first action of an Away or Night
transition, HPCC stores all required original states in a private local Home
Assistant Store. Home restores these original values; repeated Away/Night changes
do not replace the originals. A confirmed restoration clears its journal entry.
For a push notification switch, a fixed Home=off and Away=on is an alternative.

Under **Control mode**, choose monitor (default), automatic (recommended profile),
or manual (explicit Home/Away/Night/Hold). Confirm enabling real commands.
The manual profile intentionally overrides presence recommendations, even when
presence is uncertain. Hold and monitor never apply changes; neither automatically
restores devices. Changing resident, household or target configuration returns
control to monitor. Control mode is persistent and may resume on restart; manual
selection persists too. Saving the control form can execute a profile immediately.

The executor serializes transitions, validates all targets before the first call,
writes restoration data before commands, and verifies reported states (20-second
bounded service/state wait). It does not retransmit commands or continually enforce
a profile. Unavailable targets, invalid options, source/target overlap and orphaned
snapshots block the transition. A failure stops subsequent actions; earlier successful
commands are not rolled back automatically. Pending restores remain for recovery.
A new profile transition or explicitly saving the control configuration can retry.
A presence change stops subsequent calls; an already dispatched command cannot be
recalled. To recover an orphaned snapshot, re-add the same target with dynamic
restoration enabled and explicitly select Home. Restore pending devices before
removing the integration. No generic alarm control is implemented.

The sensor reports the effective profile, preview, blockers, execution status and
pending restoration identifiers. All information remains local to Home Assistant.
Actual service/device behavior and native UI require a test installation before
use with real security devices.

## Development

```bash
python -m unittest discover -s tests -v
python -m compileall -q custom_components tests
```

HACS repository layout, manifest and original brand icons are included. Isolated Home Assistant runtime/UI and HACS/Marketplace installation writers have been validated; live catalog authentication and catalog UI installation remain release gates. See [HPCC-14 validation](docs/hpcc-14.md).

See [Italian documentation](docs/it.md).

## Dashboard (alpha.6)

The `dashboards/it.json` and `dashboards/en.json` examples are native Lovelace
configurations (JSON is also valid YAML). Create a separate dashboard manually,
open its raw configuration editor, and paste the chosen example. Replace every
`sensor.home_presence_control_center` reference with the actual monitor entity
ID if different. Do not overwrite an existing dashboard. The diagnostic cards are read-only. The optional selector can change an explicitly enabled manual profile. No dashboard is installed automatically. HPCC-12 validated the native templates and layout on an isolated HA 2026.12.4 instance.

## Dashboard controls (alpha.7)

The native manual profile selector is available only in explicitly enabled manual
mode. Select `hold`, `home`, `away` or `night`. A selection persists in entry
options and reloads the integration; it may execute real actions. `hold` stops
new profile actions, not a command already sent. Automatic mode and monitor mode
cannot be enabled or overridden through this selector. Replace both example
entity IDs with the actual IDs when importing the dashboard. Installation remains
manual; desktop/mobile native rendering and synthetic selector transitions passed in HPCC-12.

## Installation preparation (alpha.8)

Generate a dashboard locally with your actual entity IDs (omit `--manual-select`
for a read-only dashboard):

```bash
python scripts/generate_dashboard.py --sensor sensor.hpcc_example --manual-select select.hpcc_example --language it > hpcc-dashboard.json
```

Import into a new dashboard manually. This command never contacts Home Assistant.
Follow the [installation and runtime validation checklist](docs/validation.md)
before enabling real device control. Core runtime passed on HA 2025.1.0 and 2026.12.4; complete UI and authenticated catalog validation on the minimum version remain outstanding.

## Beta readiness

See the [release gate](docs/release-gate.md) for verified and outstanding checks. Alpha.10 is not a validated beta.

## Alpha.11 isolated validation

See [release gate](docs/release-gate.md) for exact Python, Home Assistant and HACS versions, reproduction commands and remaining beta blockers. Alpha.11 is an unreleased development candidate.
