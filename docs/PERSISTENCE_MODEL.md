# Declared sync-boundary persistence model

Updated: 2026-11-28. Status: internally calibrated and executed; awaiting outside
review. This is a deliberately limited storage model, not a physical power cut.
The production service and its storage policy are unchanged by this experiment.

## Model contract

A test-only Linux x86-64 interposer observes one fresh directory containing only
`queue.sqlite` and its DELETE-mode rollback journal. Successful file fsync or
fdatasync snapshots the file's complete current bytes and length into a separate
shadow directory. Successful directory fsync snapshots which of the two names
exist. After the owned service is killed, recovery starts from those shadows in a
new directory. The live kernel-cached files are never the recovery source.

The model discards every unsynchronized data/name change. Synchronization and
individual intercepted calls are atomic model transitions. The initial database
is provisioned durable by the parent, with no journal present. Each failed
lifetime contains one mutating transaction, with mmap disabled. Earlier completed
work is a fixture initial condition. The worker case additionally obtains a real
HTTP 202 for its pending operation before provisioning the durable initial image.
The parent holds the offered/acknowledged-operation witness outside the modeled
failure domain.

This model excludes partial sync, torn sectors, background writeback, arbitrary
write reordering, concurrent transactions, WAL, multiple journal generations,
operator-manifest durability and physical devices. It is not a proof over all
possible persistence states or all SQLite VFS implementations. It currently requires
Linux x86-64, dynamic libc calls, `/proc`, a C compiler and supported file/directory
syncs. A different I/O trace is an invalid/unsupported run, never a silent pass.

[Linux's sync contract](https://man7.org/linux/man-pages/man2/fsync.2.html) treats
file and directory synchronization separately. SQLite describes
[rollback commit](https://www.sqlite.org/atomiccommit.html) and
[the EXTRA policy](https://www.sqlite.org/pragma.html#pragma_synchronous).
Those contracts inform this model; they do not demonstrate that a particular
controller, filesystem or virtual disk satisfies its assumptions.

## Calibration before workload results

Eight primitive controls are required before running the fixture:

| Primitive | Required reconstructed outcome |
| --- | --- |
| Write without file sync | Old bytes return; differ from live files after SIGKILL |
| Write followed by file sync | New bytes survive |
| Truncate without file sync | Old length/bytes return |
| New file with file sync only | New name is absent |
| New file with file and directory sync | Name and bytes survive |
| Unlink without directory sync | Old name returns; differs from the live directory |
| Unlink followed by directory sync | Name remains absent |
| Write/sync outside scope | No modeled event; tracked image unchanged |

These controls demonstrate that reconstruction drops state beyond what a process
kill alone drops. They calibrate this implementation against its stated rules;
they are not independent validation of those rules or exhaustive interception
coverage of arbitrary application code.

## Workload and oracle

The reference trace must show database/journal writes and file syncs, directory
sync and journal unlink. Each cut run must match the corresponding reference
prefix. Cuts cover before the transaction, after each intercepted successful
write/truncate/sync/unlink, and after the parent observes HTTP acceptance or
worker completion. The helper stops at the selected event; only its parent kills
it. No device, existing filesystem, host service or VM is powered down.

SQLite opens the reconstructed image and recovers any hot journal **before**
replaying offered requests. Checks require integrity, preservation of the initial
completed work, presence of acknowledged work, and an atomic done/effect pair.
An unacknowledged operation may be absent or present. Observed worker completion
must survive. Only then does recovery retry the same ID/payload, reject a
conflicting payload and require exactly one effect and the complete history.
A final successful retry cannot erase a failed pre-replay durability check.

Two prespecified controls change the helper's policy, without modifying the
production source. OFF should lose unsynchronized acknowledged bytes. FULL can
restore an unlinked journal because this model discards the unsynchronized
journal deletion. Both must fail the declared durability contract while remaining
valid executions. This is an expected policy distinction under this model, not a
new SQLite defect. The production policy remains EXTRA.

## Reproduce and inspect

```sh
python3 persistence_probe.py --output evidence/my-persistence.json
```

Use a fresh report filename. Compilation, source/binary digests, runtime versions,
settings readback, calibration traces, parent witnesses, reconstructed image
digests, pre-replay rows, recovery rows and per-case checks are retained in the
JSON report. Exit 0 means all expected outcomes matched, including rejection of
both unsafe controls. Exit 1 means an executed expectation failed. Exit 2 means
invalid setup/execution; it cannot count as a rejected repair or a passed model.
The manual CI workflow also prints the complete report, including failures.

Executed local record: [persistence-model-04.json](../evidence/persistence-model-04.json).
It matched 42 expected workload outcomes: 40 EXTRA cases and two rejected policy
controls, plus eight calibrations. Exact Python/SQLite/compiler/kernel versions
and source digests belong to that report. Hosted execution is a separate result.

The [hosted run](https://github.com/EdwinJdevops/opsim/actions/runs/46118400206)
at `d64945545810fc18bd2107112b2c7ceed85a398a` also matched all 42 expected
outcomes and eight calibrations on Python 3.14.4 / SQLite 3.46.1, Linux x86-64.
The complete [hosted model report](../evidence/persistence-hosted-20261128.json)
was extracted from the timestamp-prefixed JSON printed in
[the retained raw job log](../evidence/ci-persistence-model-20261128.log).
Production and harness source hashes match the local record. The same workflow's
other two jobs passed 31 tests, the 13-case matrix, process-crash checks, filesystem
ENOSPC and scoped sync faults. Raw
[core](../evidence/ci-core-validation-20261128-run8.log) and
[storage](../evidence/ci-storage-faults-20261128-run8.log) job logs are retained.
Hosted CI is a second runtime execution, not independent authorship or review.

The [first attempt](../evidence/persistence-model-attempt-01.json) and its
[frozen source](../audit/persistence-model-attempt-01/persistence_probe.py) remain
retained. Its worker job was inserted directly as an initial condition rather than
obtaining an HTTP acknowledgement. Later runs strengthen that setup and separately
require an observed completed worker transaction to survive. Do not present the
first attempt as observing an HTTP acknowledgement for that seeded worker job.

## Gate status

The bounded model has internal execution evidence. Independent model review,
broader persistence schedules and physical-device testing remain open. In
particular this does not validate the operator's JSON state files, remote effects,
production workloads, or untrusted submitted repairs. Neither this model nor CI
can close the outside-review or unaided-human-workflow gate.
