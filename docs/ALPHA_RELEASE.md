# opsim 0.1.0-alpha.1

Date: 2026-12-01. Release type: experimental prerelease for trusted local review.
This is the first tagged release. Earlier v0.1/v0.2/v0.3/v0.4 labels in retained
audit material identify development artifacts, not a previously supported release
series. MIT license. Core operation uses the Python standard library.

## User and problem

For an engineer rehearsing a repair, the relevant question is whether accepted
work, authentication and retries remain correct after recovery. A running process
or cleared queue alert is insufficient in this fixture. For a maintainer authoring
an exercise, an equally important question is whether the evaluator accepts an
unsafe repair or rejects a legitimate one.

This alpha serves those two small workflows with one synthetic HTTP/SQLite queue
exercise. It is ready for inspectable public experimentation under the contract
below. It does not meet the original full-cloud simulator specification and is not
being released as a KodeKloud replacement, production incident platform, agent
sandbox or hiring benchmark.

## Install from the frozen release

```sh
git clone --branch v0.1.0-alpha.1 --depth 1 https://github.com/EdwinJdevops/opsim.git
cd opsim
python3 --version
python3 -m unittest -v
```

Use the same Linux user, kernel boot and PID namespace for a persistent session.
Read [the operator workflow](OPERATOR_WORKFLOW.md) before deploying. No pip package,
container image, hosted runtime or cloud account is required for the core exercise.
The source tag is the distribution; no standalone binary is supplied.

```sh
SESSION=$(python3 opsim.py deploy queue-backlog | python3 -c 'import json,sys; print(json.load(sys.stdin)["session"])')
python3 opsim.py inspect "$SESSION"
python3 opsim.py configure "$SESSION" --paused false
python3 opsim.py restart "$SESSION"
python3 opsim.py verify "$SESSION"
python3 opsim.py debrief "$SESSION"
python3 opsim.py destroy "$SESSION"
```

This supplies a documented repair aid for usability review. It is not a blind
incident-diagnosis test. `verify` returns 0 accepted, 1 rejected, and 2 invalid run.
The capture recorder's exit 0 means recording completed, not that a repair passed.

## Runtime and support contract

| Surface | Alpha contract |
| --- | --- |
| Persistent workflow | Linux with `/proc`, `fork`, `os.pidfd_open` and `signal.pidfd_send_signal`; stable PID namespace and user |
| Executed runtimes | Recorded local Python 3.12.14 / SQLite 3.53.1 and hosted Python 3.14.4 / SQLite 3.46.1; individual reports identify their own environments |
| Other Python/SQLite versions | Python 3.12+ is the development profile; unlisted combinations are unvalidated, not guaranteed supported |
| Operating systems | Windows/macOS native operation is unvalidated; no complete WSL/container compatibility matrix is claimed |
| Optional ENOSPC probe | Linux namespaces plus util-linux mount/unshare tools; checks a fresh bounded 8 MiB tmpfs, not a real drive |
| Optional sync/model probes | Compatible Linux dynamic linking and C compiler; persistence model specifically requires x86-64 and its recorded I/O surface |
| Hardware | No measured minimum laptop RAM/CPU or cold-start budget is published |
| Compatibility | Alpha report/session formats may change; keep old checkouts with old sessions, reports and witnesses |
| Maintenance | Defect reports through GitHub issues; no SLA, availability or security-certification promise |

The [security boundary](../SECURITY.md) is part of the execution contract. Do not run
untrusted repair modules on a workstation containing credentials.

## Evidence and unresolved gates

The release evidence index is [the fresh validation record](../evidence/release-alpha1-20261201/validation.json).
It records exact source hashes, environment, commands and outcomes. Read each raw
probe report as well as the command's exit status. A passed matrix includes
expected rejection of unsafe controls. Repeated internal runs are not independent
review. Historical results and their original source snapshots remain retained.

Previously hosted [recorder-patch validation](https://github.com/EdwinJdevops/opsim/actions/runs/46263612129)
passed 37 tests, the 13-case repair matrix, process-crash checks, storage faults,
the bounded persistence model and the frozen/current recorder comparison. Its
runtime code is unchanged in the release preparation; release documentation and
fresh evidence have their own commit.

Open gates at release preparation: outside evaluator/model review, an unaided
outside operator trial, demonstrated repeat team use, physical-device power-cut
testing, broader platform/resource measurements and any hiring-validity study.
The [business validation contract](BUSINESS_VALIDATION.md) names the proposed users
and the evidence needed to justify expanding scope.

## Upgrade, cleanup and rollback

Do not update a checkout while a session is active. Destroy its owned service
using that session's original checkout and state root; keep reports and witnesses.
Use a separate checkout and a fresh state root for another revision. Old session
state is not migrated automatically. If a PID namespace or identity no longer
matches, follow the refusal in the operator contract instead of signaling a bare
PID. Evidence directories are retained deliberately; review them before manual
removal. No production infrastructure is modified by these commands.

The alpha can be withdrawn or superseded if a reproducible unsafe acceptance,
legitimate-repair rejection, unexpected process action or evidence-loss defect is
found. Preserve the failing source and report. Do not silently move its tag or
change expected outcomes to keep a green result.
