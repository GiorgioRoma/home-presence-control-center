## 0.1.0-alpha.12 (development; not released)

- Clarify inactive departure countdown, planned changes and manual-control warning in both native dashboards.
- Add reproducible real Home Assistant frontend tests at desktop and mobile widths, plus offline install/update tests using the actual HACS and Marketplace writers.
- Beta remains blocked pending authenticated remote catalog validation and privacy clearance.

## 0.1.0-alpha.11 (development; not released)

- Fix eager task completion leaving the controller stuck in running after an unchanged or blocked profile.
- Add isolated Home Assistant Core flow, execution, reload, restart, restoration and removal regression checks.
- Add offline checks using actual HACS 2.0.5 and Home Assistant Marketplace validators.
- Keep beta blocked pending authenticated catalog installation/update and frontend checks.

## 0.1.0-alpha.10 (development)

- Document explicit beta release gates and outstanding runtime checks.
- Keep alpha status until Home Assistant and HACS validation succeeds.

## 0.1.0-alpha.9 (development)

- Reject malformed target identifiers and unexpected switch states before service calls.
- Preserve restoration journal if permission changes during the final command.
- Add three regression tests; actual HA runtime validation remains pending.

## 0.1.0-alpha.8

- Add offline packaging, translation and dashboard consistency tests.
- Add local dashboard generator and installation/runtime validation checklist.

# Changelog

## 0.1.0-alpha.7 (development)
- Native manual profile selector and dashboard control row; explicit manual-mode opt-in remains mandatory.
- Persisted selection via config entry options and existing reload listener. Six additional policy and dashboard tests. Runtime validation pending.

## 0.1.0-alpha.6 (development)
- Portable native Lovelace dashboard examples in Italian and English, with resident/source diagnostics, profile preview, blockers and pending restoration.
- Read-only dashboard; control remains in the existing confirmed options flow. No automatic dashboard installation. Runtime validation pending.

## 0.1.0-alpha.5 (development)
- Opt-in automatic and manual profile execution, monitor default, explicit confirmation and hold.
- Persistent pre-change restoration journal; dynamic Home restoration, validation, serialized commands and state confirmation.
- Fail-stop behavior, target/source conflict protection, local diagnostics and regression tests.
- Native UI and actual Home Assistant execution still need runtime validation.

## 0.1.0-alpha.4 (development)
- Native target configuration, current-state capture for the home profile, live read-only preview and blockers. No service execution.

## 0.1.0-alpha.3 (development)
- Pure profile planner for home, away and night, with per-entity desired states, hold behavior and unavailable/invalid-option blockers.
- Preview only: not yet connected to the native UI or service execution. Eight additional unit tests.

## 0.1.0-alpha.2 (development)
- Native resident management and independent state mappings per source; alpha.1 data remains readable.
- Positive-only evidence, conservative priority rule, source diagnostics and departure countdown.
- Original brand icons, Italian and English options-flow labels, additional regression tests.
- Still monitor-only; no runtime validation or public release yet.

## 0.1.0-alpha.1 (development)
- Pure presence inference, explicit state mappings, delay, optional freshness.
- Alarm-aware profile recommendations and read-only sensor scaffold.
- Basic native configuration flow with English and Italian translations.
- Unit tests for unknown, disagreement, alarm states and departure delay.
