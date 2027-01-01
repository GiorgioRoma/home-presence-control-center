# Installation and validation checklist (alpha.12)

Do not install on a production security system before completing this checklist.
The declared minimum HA version passed the isolated Core checks; the current Core desktop/mobile dashboard and offline catalog writer checks also passed. Authenticated catalog installation and the minimum-version frontend remain unverified.

1. Verify the reviewed candidate commit in the intended repository. Keep the repository private until privacy cleanup is confirmed. Create a version tag/release only after approval and validation.
2. In a disposable Home Assistant instance with HACS (or the built-in Marketplace on HA 2026.11+), add the repository as a custom Integration repository, download, restart, and add HPCC from Devices & services. Confirm no setup or translation errors.
3. Create synthetic input_boolean presence and target helpers and an input_select spotlight helper. Configure sources and profiles. Verify present, away after delay, unavailable, and conflicting evidence. Do not use actual security devices.
4. Confirm monitor mode makes no service calls. Enable manual mode explicitly and verify Home/Away/Night/Hold. Test automatic mode separately, including changes while a transition is running.
5. Test dynamic restoration after a restart, failed/unavailable targets, orphaned snapshots and recovery. Restore all targets before removing the entry.
6. Generate a dashboard using the actual entity IDs, then create a new dashboard and paste the output in the raw editor. Verify desktop/mobile rendering, translations, and manual selector availability. Never replace an existing dashboard.
7. Verify unload/reload and removal, check HA logs and recorder behavior, and record exact HA/HACS versions and results. Repeat on the declared minimum supported HA version before claiming compatibility.

Offline checks: `python -m unittest discover -s tests -v` and `python -m compileall -q custom_components tests scripts`. These unit checks do not exercise Home Assistant APIs or HACS installation; use the isolated scripts for those checks.

For the automated isolated runtime and catalog manifest checks, see [release-gate.md](release-gate.md).
