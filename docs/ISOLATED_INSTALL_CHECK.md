# Internal isolated alpha installation check

Date: 2026-12-03. Target: `v0.1.0-alpha.1`, commit
`b7c8b579029875c2a2d879276a0f0370d2c6846b`. This is additional internal
installation evidence, not an outside participant, independent review or fresh-OS
result. The published tag and its runtime sources were not changed.

## Question and method

Does the frozen alpha work with its development workspace and existing Python
site-packages unavailable, an empty home/state directory and a separate stable
PID namespace? Deleting the maintainer's installed dependencies is unnecessary.

The [recorded harness](../audit/isolated_alpha_check.py) makes a new shallow clone,
checks its exact commit and clean Git status, and runs it read-only in bubblewrap
user/PID/IPC/UTS namespaces. The visible filesystem contains the frozen source,
the read-only host Python runtime and system libraries, a private results mount,
new `/proc` and `/dev`, temporary `/tmp` and an empty home. Host `/workspace`
is absent. Runtime site-packages are overmounted with an empty filesystem, the
environment is cleared, and the initial/check commands use Python `-S`.

Python's [documented `-S` option](https://docs.python.org/3.12/using/cmdline.html#cmdoption-S)
disables `site` initialization; it is not OS isolation. Child service processes
use the unchanged alpha launcher and the same restricted filesystem. The
[bubblewrap project](https://github.com/containers/bubblewrap) supplies namespace
and filesystem mechanisms; the exact executed mount/namespace arguments are
retained in the launch report, rather than implying a general sandbox guarantee.

The first full-namespace capability probe failed while setting up network
loopback: `NETLINK_ROUTE` socket creation was denied. That
[observation](../evidence/isolated-alpha-20261203/setup-observation.json) is retained.
The executed workload therefore shares the host network namespace. No host
protections were changed. No dependency was removed and no cloud instance was
provisioned.

## Executed result

Python 3.12.16, SQLite 3.53.1, Linux 6.18.64, x86-64, bubblewrap 0.12.0.

- All 37 frozen-alpha unit/integration tests passed.
- Deploy and inspect succeeded; verification before repair rejected with exit 1.
- Configure, restart, verification after repair and debrief succeeded with exit 0.
- Destroy and repeated destroy succeeded; manifest process was absent and state
  was destroyed. The internal harness did not need fallback cleanup.
- Source hashes matched before/after, the checkout stayed clean, and the inside
  PID namespace differed from the host runner's namespace.

Raw records: [clone](../evidence/isolated-alpha-20261203/clone.json),
[launch](../evidence/isolated-alpha-20261203/launch.json), and
[validation, command output and verification reports](../evidence/isolated-alpha-20261203/validation.json).
The launch record includes the harness digest. Private session files remain in
the run directory; configuration/token files are not committed as evidence.

## Reproduce and interpret

From a later checkout containing the harness, with Linux, Git, bubblewrap and a
complete Python 3.12 runtime available:

```sh
python3 audit/isolated_alpha_check.py --output ../opsim-isolated-alpha-check
```

The output directory must not already exist. The harness clones the frozen tag
itself; it does not test later runtime changes from the checkout containing it.
Its recorded mount layout requires `/usr`, `/lib` and `/lib64`; other hosts can
refuse namespace setup. This is not a portable container distribution. Failed
setup must be reported, not counted as an application pass.

The existing kernel, Python build, SQLite build and shared libraries are reused;
network isolation and resource quotas are not claimed. This does not validate
fresh-distro provisioning, other machines/filesystems, physical power loss,
untrusted-code containment, human usability, market demand or hiring validity.
The outside operator and independent evaluator/model gates remain open.
