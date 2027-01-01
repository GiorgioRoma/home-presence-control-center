# HPCC-14 — validation checkpoint

Development checkpoint, not a new Alpha or Beta release. Manifest remains
0.1.0-alpha.12. All environments, accounts and device states used in the tests
are disposable and synthetic.

## Provenance

- Original HPCC-13 bundle SHA-256:
  `dff33cf4acd7e8189af5d6baf9c9ccdf2bd4f3ddc881744aee25dfa177cd4efe`.
- Original local parent: `8b6a07477233200c1ec796f90b33f1e2ca1f658b`.
- Authenticated GitHub baseline: `6a3e13f99068a1096c3d655c88cfdaee068bd236`.
  Its downloaded source archive matched all 41 original paths and bytes.
- Keep the original bundle history separate from the sanitized remote history.

## Fix and verification

Prevent the integration's own entities (including renamed entities) from being
configured as sources or action targets. Registry ownership identifies them;
runtime legacy configurations report a blocker instead of applying changes.
This prevents self-confirming presence and recursive profile control.

- 77 unit tests across Python 3.12, 3.13 and 3.14.
- HA Core 2025.1.0 and 2026.12.4: native flows, opt-in, automatic and manual
  profiles, unavailable source/target protection, journal persistence, reload,
  full stop/start, state restoration, legacy self-reference blocking.
- Router presence and positive-only motion, unavailable router, synthetic
  night alarm and conflicting armed-away state: verified in real isolated Core.
  Actual household alarm and devices are out of scope.
- Real HA 2026.12.4 native configuration frontend: 1400x900 and 390x844.
  Add helper, configure resident, router and positive-only motion, verify monitor
  and excluded internal source/target. Real Lovelace dashboard IT/EN desktop/mobile
  with manual profile changes on synthetic helpers.
- Real HACS 2.0.5 and Marketplace manifest validation and installation writers:
  install Alpha 10, update to Alpha 12 baseline and development revision,
  restore Alpha 10, reinstall, test failed-download/invalid-archive rollback.
  All 16 component files checked by SHA-256 and loader discovery; previous
  bytes verified after failed update. Transport and metadata are local fixtures,
  including the authenticated baseline archive. No live catalog account
  authentication or end-to-end catalog UI installation is claimed.

## Release gate

Before Beta, complete actual HACS and Marketplace frontend install, update and
rollback using a properly authorized private-repository connection in an isolated
environment. The development revision intentionally has the same version; a
same-version replacement via the normal catalog picker is not asserted.
