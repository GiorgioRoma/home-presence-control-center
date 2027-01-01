# HPCC-12 — isolated UI and installation validation

Development candidate only. No release, tag, production access or GitHub Actions run.

## Original baseline

- Alpha.11 commit: `b1e706d3280ae880770b6d61f2abd6f270116492`
- Alpha.11 tree: `dc02312b84066fc8549bf07aec6e661ba25e574d`
- Original complete bundle SHA-256: `e352bed18dfe3f262a02af4b6f6566377f8b7126be634abff9aa85864d91e260`
- Preserve the original history in the private development bundle. Do not push this
  history to the sanitized GitHub repository: the latter has a different root.

## Results

- 76 unit tests on Python 3.12.16, 3.13.18 and 3.14.11.
- HA Core 2026.12.4 real frontend, native Lovelace, actual localhost authentication,
  synthetic input_boolean and input_select helpers. Italian and English dashboards
  at 1400×900 and 390×844: nine cards, no horizontal page overflow and no Lovelace
  error card. Inspected the rendered screenshots. Away/Home/Night controls sent
  actual service calls to synthetic targets, including restore.
- HACS 2.0.5 on HA 2025.1.0: actual installer and ZIP extraction, update, reload
  of custom component discovery and file-by-file SHA-256 verification.
- Marketplace on HA 2026.12.4: actual installer writer, backup, archive extraction,
  manifest validation and loader refresh, with a deliberately invalid update
  demonstrating complete rollback.
- Both installer tests supply remote metadata and ZIP bytes from local Git
  refs instead of contacting GitHub. They do not prove authenticated custom
  repository registration, credential handling, UI catalog workflows or downloads
  from GitHub. Legacy HACS failed-download recovery is not asserted.
- The lab uses a synthetic loopback adapter, a disposable configuration and a
  random lab-only account; no discovery integrations or physical devices are needed.

## Corrections

The idle countdown previously displayed Unknown in the native attribute row.
Both dashboard examples now render an absent countdown as a dash and an active
one in seconds. Planned actions present entity and current → desired values
rather than dumping raw JSON. The control explanation explicitly warns that
the optional selector works only in manual mode and can trigger real actions.

## Reproduce

From the repository root, use isolated environments as in release-gate.md.

```sh
python -m unittest discover -s tests -v
/path/to/ha-2026-venv/bin/python scripts/validate_runtime.py
/path/to/ha-2026-venv/bin/python scripts/validate_install.py 77aa329 b1e706d HEAD
/path/to/ha-2025-venv/bin/python scripts/validate_install.py --hacs-config /path/to/disposable/hacs-config 77aa329 b1e706d HEAD
python scripts/validate_ui.py --ha-python /path/to/ha-2026-venv/bin/python --chromium /path/to/chromium
```

The UI driver needs Playwright and a working Chromium executable. Optional
`--screenshots /path/to/output` saves local synthetic screenshots. The runner
binds only to a dynamically selected loopback port and restricts browser HTTP
requests to that local origin. The test scripts use internal HA and catalog APIs
and are tied to the tested versions. They are not production integration code.

## Outstanding gates

Authenticated installation/update from the private GitHub repository; catalog
frontend flows, mobile native app/other browsers, minimum HA frontend UI,
recorder and real device validation; verified remote candidate sync after
privacy clearance; explicit beta authorization. Do not expose the repository
to run these tests or touch the domestic HA.
