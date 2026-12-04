# Status snapshot

Updated: 2026-12-04. Published version: 0.1.0-alpha.1 experimental prerelease;
main includes later development components.

## Current implementation and validation

The new [Procrastinate/PostgreSQL integration](PROCRASTINATE_INTEGRATION.md)
matched eight declared recovery outcomes in both initial and pinned-image hosted
runs. The final [run](https://github.com/EdwinJdevops/opsim/actions/runs/47284361221)
at `e7036df77416c96835b83e33b315e1a12e0334d7` passed all four jobs, including
the existing 54-test suite and 13-case original repair matrix. Three cases made
the queue report success while losing or duplicating a business effect; the
checker rejected those outcomes. Reconciliation before retry preserved one effect.
All worker/schema cleanup, source/input hashes, pinned image/dependencies and
eight local read-only rechecks are in the [review record](../evidence/procrastinate-20261204/review.json).
This is internal integration of a real third-party queue with a task application
authored here. No upstream defect, endorsement, outside-team application, adoption,
independent review, database restart or power-loss validation is claimed. Checked
review/pilot issues still contain no outside result on 2026-12-04.

The earlier [hosted validation](HOSTED_VALIDATION_20261203.md) passed all three
jobs at `3bdf5f97fb1b95f2c9d0d31b3e809892551f17e9`: 54 tests, the 13-case full
matrix, eight portable-checker outcomes, four process-crash outcomes, four paired
recorder outcomes, real bounded-filesystem ENOSPC, three scoped synchronization
cases and the 42-outcome/eight-calibration persistence model. The complete logs,
portable witnesses/snapshots/verdicts, extracted reports and checked source hashes
are retained. The runner used Python 3.14.4 / SQLite 3.46.1 on Linux x86-64.
This closes hosted execution for those sources, not an independent human gate.
The maintainer reports no returned WhatsApp trial yet; checked GitHub issues and
review email also contain no completed outside result as of 2026-12-03.

Main adds an experimental [portable data checker](PORTABLE_CHECKER.md) after the
frozen alpha. It reads client-operation witnesses and post-repair/post-restart
effect snapshots without importing the application or replaying requests.
It separates satisfied/violated data obligations from invalid evidence and
returns concrete per-operation counterexamples. It does not establish full
recovery, authenticity/completeness of supplied evidence or an outside result.
The original runtime files and the alpha pilot remain unchanged.
The [new internal validation record](../evidence/portable-checker-20261203/review.json)
records 54 passing tests, eight matching live-export outcomes and all 13 expected
full-lab matrix outcomes. The authentication boundary control satisfies the
data-only contract and is rejected by the original full evaluator. Source hashes,
initial/final unit logs, exported witnesses and raw reports are retained. That
earlier local-only record is unchanged; the hosted run above checks the same
runtime/checker source digests at the later workflow revision.

An additional [isolated installation check](ISOLATED_INSTALL_CHECK.md) ran the
frozen alpha in a restricted filesystem and separate PID namespace with an empty
home and hidden runtime site-packages. All 37 tests and the scripted
rejection/repair/restart/debrief/idempotent-cleanup sequence passed; the checkout
and source hashes stayed unchanged. Its raw launch/validation reports are retained.
The kernel/runtime and network namespace were reused, so this is not a fresh-OS,
network-isolation or outside-human result. Full network-namespace setup was denied
and is recorded separately. No dependencies were deleted or EC2 instance launched.

The [alpha release](https://github.com/EdwinJdevops/opsim/releases/tag/v0.1.0-alpha.1)
was published on 2026-12-03 at `b7c8b579029875c2a2d879276a0f0370d2c6846b`.
The 2026-12-01 publication attempt had stopped at a usage-limit approval failure;
it had not created a release or tag. The tag now resolves to the prepared source.
A [clean tagged-checkout check](../evidence/published-alpha1-check-20261203.json)
passed 37 tests and the persistent operator workflow, including rejection before
repair, acceptance after repair/restart and two idempotent destroys. Runtime source
hashes match the release's recorded validation inputs. These are internal results.
The tag remains frozen; this follow-up record and the
[post-alpha plan](POST_ALPHA_PLAN.md) are later repository documentation/evidence.

The [first tagged alpha](ALPHA_RELEASE.md) packages the existing runtime without
changing service, evaluator, recorder or storage-model code. The fresh
[release check](../evidence/release-alpha1-20261201/validation.json) passed all seven
command groups: 37 tests, the 13-case matrix, four process-crash outcomes, the
four-case recorder comparison, bounded filesystem ENOSPC, scoped synchronization
errors and the 42-outcome/eight-calibration persistence model. That record names
the exact environment and runtime source hashes. The release contract documents
supported execution boundaries, compatibility limits, cleanup and rollback.
The [business validation plan](BUSINESS_VALIDATION.md) states hypotheses rather
than presenting a sent invitation or public release as customer validation.

The [pilot recorder cleanup audit](RECORDER_CLEANUP_AUDIT.md) reproduced two source-
change failures in the previous recorder: missing source aborted final reporting,
and changed CLI source broke fallback cleanup. Both left owned services alive.
The current recorder uses startup-loaded ownership checks for cleanup, retains
unreadable-source/partial command output evidence and marks cleanup refusal invalid.
The frozen recorder, raw counterexamples, four-case paired audit and 37-test local
suite result are retained. Production service/storage/model sources are unchanged.
The [hosted recorder-patch run](https://github.com/EdwinJdevops/opsim/actions/runs/46263612129)
at `eca7634ea57a7b5f189ec57e478f3b01347cc7a4` passed all three jobs, including
37 tests and the four paired recorder outcomes. Its complete validation log and
extracted audit report are linked in the recorder audit. These belong to this
revision, separately from the earlier 31-test workflow below.

The later [storage-failure gates](STORAGE_FAILURE_GATES.md) add actual kernel
ENOSPC on a private bounded tmpfs, scoped sync-error injection, and a frozen
directory-retry counterexample. Storage errors now explicitly report indeterminate
outcomes. Same-receipt retries attempt directory synchronization before acknowledging
the stored receipt. The exact current command outputs and source digests are in
[the storage-failure validation record](../evidence/storage-failure-gates/validation.json).
Power-loss behavior, physical-device faults and completed outside trials remain open.

A bounded [persistence model](PERSISTENCE_MODEL.md) now has calibrated internal
execution evidence: 42 expected workload outcomes and eight primitive controls.
It drops unsynchronized bytes/names and checks reconstructed state before replay;
both OFF and FULL policy controls are rejected for losing acknowledged work under
the declared model. This covers a finite trace with atomic sync transitions, not
physical power cuts, torn writes, arbitrary writeback schedules or operator-state
durability. The independent model review gate remains open.
The [hosted model run](https://github.com/EdwinJdevops/opsim/actions/runs/46118400206)
at `d64945545810fc18bd2107112b2c7ceed85a398a` matched the same 42 outcomes and
eight calibrations on Python 3.14.4 / SQLite 3.46.1. All three jobs passed;
the complete model report and raw job logs are linked in the model protocol.

The [operator capture tool](PILOT_CAPTURE.md) records participant-selected commands
and distinguishes participant cleanup from fallback cleanup. Both recorded smoke
checks are explicitly internal automation, not outside participants. No outside
pilot or independent validator result is recorded as of 2026-12-03.

The hosted storage-failure job at commit
`722350b4f61ee1281d7595d5656058f64a37c630` also passed the filesystem ENOSPC
and scoped synchronization-error probes, including the expected frozen negative
control. Both earlier failed namespace setup attempts remain recorded in
[the storage gate notes](STORAGE_FAILURE_GATES.md).
The other job in that same [hosted run](https://github.com/EdwinJdevops/opsim/actions/runs/46117078351)
passed 31 tests, the 13-case repair matrix and the four-case process-crash probe.
Its [job log is retained](../evidence/ci-validation-success-20261128.log).

The storage/operator results below belong to the earlier implementation revision.

The current revision adds an explicit SQLite writer policy and storage-failure
diagnostics, plus the persistent Linux [operator workflow](OPERATOR_WORKFLOW.md).
It implements deploy, inspect, configure, restart, verify, debrief and idempotent
destroy with retained evidence. The source digests and command outputs are in
[the implementation validation record](../evidence/implementation-v0.4/validation.json).

Executed locally: 30 tests passed; 39 native case executions over three repetitions
matched the 13-case matrix; the four-case process-crash experiment matched its
expected outcomes; 13 Chaos Toolkit cases matched using the same evaluator.
The sample, unsafe and raising repair modules returned expected exits 0, 1 and 2.

The new tests cover storage-setting readback, lock-timeout visibility and recovery,
bounded SQLite capacity exhaustion, operator session round trips, repeat
verification, pre-repair rejection, missing-work preservation, PID ownership,
namespace mismatch, concurrent session locking, interrupted verification,
witness/revision mismatch and startup-gate EOF. They are internally authored.

The physical-device/power-loss portions of issue #3, outside workflow trial in #4,
independent evaluator review, hardware budgets and hiring validity remain open.
The earlier evaluator is retained under `audit/frozen-v0.3-storage/lab.py` and at
its published commit; older raw reports do not describe this changed implementation.

## Implemented

- A standard-library Python CLI and synthetic local HTTP/SQLite worker exercise.
- Explicit healthy baseline, fault confirmation and recovery evaluation.
- Three accepted repairs and ten negative/no-repair controls.
- Historical retry, authentication, integrity and process-restart checks.
- A Chaos Toolkit adapter using the same evaluator.
- Frozen counterexamples, failed attempts, raw reports and review protocol.

## Earlier v0.3 validation (historical)

15 unit/integration tests passed; 39 native case executions over three repeated
13-case matrices matched expectations; 13 framework cases matched with the same
evaluator. These are recorded internal results, not independent coverage or an
assertion that a GitHub workflow has run.

The original candidate archive remains unchanged, with SHA-256
ad974f171f2ee23a9f8da896bc2def77ece36e435b22c1fb8211345cd9036a57.
Its evaluator is preserved at initial published commit
`13ab7dce8d2813f8ae243cf63132779b9e130096`.

The first GitHub run at that commit passed 15 tests and the 13-case matrix on
Python 3.14.4. It also emitted HTTP error-response cleanup warnings. Current
source closes those responses explicitly and includes two regression tests.
See [the cleanup patch record](CLEANUP_PATCH.md) for the changed digest and results.
The earlier raw evidence describes the original candidate, not the patched source.

## Outside validation

The earlier [SQLite storage experiment](SQLITE_STORAGE.md) exercises actual POSIX
process kills after HTTP acknowledgement, inside the worker transaction and after
commit, plus an unsafe split-commit control. Three local repetitions matched all
four expected outcomes. At that earlier revision, the evaluator source was unchanged
from the cleanup patch. The current implementation above has its own source digests.
Host/power and physical-device failures remain unvalidated; the later bounded
tmpfs ENOSPC experiment is recorded separately above;
see [the remaining gates](ENGINEERING_GATES.md).

Independent review, unassisted runs, repeat team use and hiring validity remain
pending. A review request has been sent; no independent result or endorsement is
claimed. Outreach correspondence is separate from this source repository.

The original v0.2 package remains frozen. No production usage, minimum hardware
requirement or competitor superiority is claimed.

## Purpose of this repository

Make the current source and evidence inspectable at a stable commit, allow
specific review reports and repair submissions, and support reproducible runs.
Creating a repository does not satisfy any external validation gate by itself.
