# Beta release gate

Status: blocked; alpha.10 is a preparation build, not a validated beta.

| Check | Result |
| --- | --- |
| Original alpha.9 history and Git integrity | Passed |
| Offline unit tests on Python 3.13 | Passed |
| Home Assistant runtime | Not tested: dependency unavailable in development environment |
| HACS installation and update | Not tested |
| Remote Git history | Not verified |
| Production deployment | Not authorized |

Before promoting to beta, record the exact HA and HACS versions, execute all
steps in [validation.md](validation.md) using disposable helpers, and verify
that the remote main commit matches the reviewed local commit. Do not tag or
publish a beta while any required runtime check remains outstanding.

The declared minimum HA version is provisional. No real security devices are
needed for these tests. Do not publish local configuration or diagnostic data.
