# HPCC-13 — authenticated archive and isolated recovery validation

Validation-only follow-up to 0.1.0-alpha.12. The integration manifest stays at
alpha.12; no tag, release, beta or domestic Home Assistant changes.

## Source lineage

Original Library bundle SHA-256:
`944a703ac85fb298a2e6b25f1dd5237c54424d7351ac443436df910e923b5ad9`.
Original commit `d4b2153f85e770496238164f8851b589f24b97ef`, tree
`f737b9682a8bb70574f9156dde418dcdb225debe`, 12 original commits, 40 files.
The sanitized GitHub history is independent and starts at
`8de266ee4fd12fd0c657609d1e4c4b8999705291`. Never republish the original
history into this repository; keep the two lineages separate.

An authenticated browser downloaded the private GitHub main branch (alpha.10)
and the synced hpcc-13-sync branch (alpha.12). All 34 and 40 respective paths
and SHA-256 file digests matched their original Git refs, including binary icons.
GitHub ZIP did not encode Unix permission bits; this comparison verifies bytes
and paths, not remote Git tree modes. Uploads changed only the required files.

## Isolated test results

- 76 unit tests on each of Python 3.12.16, 3.13.18 and 3.14.11.
- HA Core 2025.1.0 and 2026.12.4: native config flows, monitor default, consent,
  automatic and manual profiles, persistence through restart, unavailable
  source/target safeguards, reload/remove all passed with synthetic helpers.
- Actual HACS 2.0.5 and Marketplace installer writers consumed the authenticated
  downloaded ZIP bytes: alpha.10 install → alpha.12 update → alpha.10
  downgrade → alpha.12 reinstall. Each pass matched all 16 installed component
  file digests and HA loader-discovered manifest version.
- HACS: simulated failed ZIP download and failed fallback file download,
  exercising actual validation and backup/restore; previous file bytes and
  recorded installed version unchanged.
- Marketplace: simulated invalid manifest archive, actual error and backup
  restore; previous file bytes unchanged.

The browser authenticated the archive downloads. Catalogs still used local
fixture metadata and injected archive bytes, not live API transport. No
credential was exported from the browser. Direct authenticated custom repository
registration, API requests/downloads and front-end catalog workflows are
outstanding; GitHub API access for this private repository was not available via
the connector. The ZIP comparison does not imply these gates were passed.
Keep the repository private and beta blocked.

## Reproduce

Obtain authorized repository ZIPs for the two exact snapshots and verify them
with the script (no real HA instance is needed):

```sh
python -m unittest discover -s tests -q
/path/to/ha-2026-venv/bin/python scripts/validate_runtime.py
/path/to/ha-2025-venv/bin/python scripts/validate_runtime.py
/path/to/ha-2026-venv/bin/python scripts/validate_install.py \
  --archive 77aa329=/path/to/alpha10.zip --archive d4b2153=/path/to/alpha12.zip \
  77aa329 d4b2153 77aa329 d4b2153
/path/to/ha-2025-venv/bin/python scripts/validate_install.py \
  --hacs-config /path/to/isolated/hacs-config \
  --archive 77aa329=/path/to/alpha10.zip --archive d4b2153=/path/to/alpha12.zip \
  77aa329 d4b2153 77aa329 d4b2153
```

These Git-ref commands refer to the private original development bundle, which
retains the original hashes, not the sanitized GitHub history.
