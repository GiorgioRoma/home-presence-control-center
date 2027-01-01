# Beta release gate — HPCC-11

Status: blocked. Alpha.11 is a development candidate, not a published release.

| Check | Result |
| --- | --- |
| Original alpha.10 bundle/history/tree | Verified (77aa329; tree d1723d00e316bf5d1c68327d8575466ea5a401b5) |
| 75 offline unit tests | Passed on Python 3.12.16, 3.13.5 and 3.14.11 |
| Core runtime, Python 3.13.18 | Passed on Home Assistant 2025.1.0 (declared minimum) |
| Core runtime, Python 3.14.11 | Passed on Home Assistant 2026.12.4 |
| HACS 2.0.5 real manifest validators | Passed, offline |
| 2026.12.4 Marketplace real manifest validators | Passed, offline |
| Authenticated catalog download/install/update | Not tested; repository remains private |
| Full frontend/dashboard rendering, recorder and live-device validation | Not tested; isolated runtime excludes HTTP and physical devices |
| Remote candidate commit | Not verified; do not promote before synchronization and privacy clearance |
| Production deployment | Not authorized |

## Reproduction

Use disposable virtual environments, no tokens or real entities. From the repository root:

```sh
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python homeassistant==2026.12.4
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/validate_runtime.py
.venv/bin/python scripts/validate_catalog.py
```

For the minimum version, use a separate Python 3.13 environment with
`homeassistant==2025.1.0`. For HACS manifest validation, install its declared
requirements into that environment and extract the official HACS 2.0.5
release ZIP into a separate disposable configuration's `custom_components/hacs`.
Run `scripts/validate_catalog.py --hacs-config /path/to/disposable/config`.
The script does not use a token or contact GitHub. It validates metadata, not
an end-to-end catalog install.

The runtime script loads real Core registries, config/options flows, sensor,
select, input_boolean and input_select services, and private Store persistence.
It checks monitor opt-in, automatic and manual profiles, no-op/reload regression,
full Core stop/start, dynamic restoration, unavailable presence/target, unload
and removal. The real lab intentionally does not start the full frontend or
network services. Full bootstrap hit the sandbox's network interface restriction.

Alpha.10 reproduced a synchronous task race on a no-op automatic profile after
reload: the task completed before its handle was assigned, leaving a permanent
running status. Alpha.11 explicitly defers task scheduling and the same scenario
passes on both Core versions. No production device was used.

Before beta, finish the outstanding steps in [validation.md](validation.md),
resolve the GitHub privacy cleanup, verify the reviewed remote commit, and obtain
release approval. Do not tag or publish beta while any required check remains open.

## HPCC-12 follow-up

See [HPCC-12 isolated UI and installation validation](hpcc-12.md) for subsequent results and remaining gates.
