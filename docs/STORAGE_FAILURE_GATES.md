# Filesystem, synchronization and power-failure gates

Updated: 2026-11-28. These are application-level experiments, internally authored.
They do not establish production readiness, absence of vulnerabilities, or general
SQLite reliability. SQLite has its own extensive [anomaly/crash tests](https://www.sqlite.org/testing.html).

## Three distinct failure mechanisms

| Experiment | Mechanism exercised | What it cannot establish |
| --- | --- | --- |
| `storage_probe.py` | SIGKILL around selected application transaction boundaries | Loss of kernel caches, block writes, or host power |
| `filesystem_probe.py` | Real kernel ENOSPC on a newly mounted, bounded 8 MiB tmpfs | Physical-device behavior, controller caches, or persistence after power loss |
| `sync_fault_probe.py` | Test-only Linux dynamic interposition returning EIO for scoped fsync/fdatasync calls | A real drive failing, torn sectors, write reordering, or an actual power cut |

## Real filesystem ENOSPC

The harness creates new user and mount namespaces, maps the non-root caller to
root only within that user namespace, and uses private mount propagation. It
refuses a caller's unchanged mount namespace or initial-namespace root mapping.
It mounts only a fresh temporary directory. No existing filesystem is filled.
The capacity is verified before filler writes; the declared bound is 8 MiB.

Only the fixture's database and journal live in the bounded filesystem. Config,
witness, logs and reports stay outside it. The filler reaches an actual kernel
ENOSPC with zero available filesystem space. The test checks HTTP 503, preservation
of prior stored state, visible worker failure with a live HTTP process, and recovery
of accepted work after capacity is released. Cleanup stops the owned service and
unmounts the temporary filesystem. The outer launcher bounds runtime and kills its
own isolated process group if interrupted or timed out.

```sh
python3 filesystem_probe.py --output evidence/my-filesystem-enospc.json
```

This requires Linux, util-linux `unshare`/`mount`/`umount`, and permitted unprivileged
user namespaces. Prerequisite failure is an invalid run, never a passed gate.
Use a new report filename for every execution.

The first hosted attempt could not create its unprivileged UID mapping:
`unshare: write failed /proc/self/uid_map: Operation not permitted`.
That failed [run](https://github.com/EdwinJdevops/opsim/actions/runs/46019297425)
is not a passed filesystem test; its [job log is retained](../evidence/ci-fault-attempt-01.log).
The hosted workflow instead uses privileged `unshare` only to establish a new
user/mount namespace with inner root mapped to the non-root runner UID/GID. The
experiment still enforces its single non-root outer UID mapping and private mount
namespace. It does not run repository Python as initial-namespace root or disable
the host's namespace policy. This setup is separate from the normal local command.

A second [hosted attempt](https://github.com/EdwinJdevops/opsim/actions/runs/46116718827)
was denied while writing `/proc/self/setgroups`. Its
[failed job log](../evidence/ci-fault-attempt-02.log) is retained too. The privileged
mapping uses `--setgid` to set the inner group and drop supplementary groups,
without separately asking `unshare` to write a setgroups-deny setting. The helper's
single non-root outer UID and new mount-namespace checks remain required.

The adjusted launcher passed both storage steps in
[run 7](https://github.com/EdwinJdevops/opsim/actions/runs/46117078351), at commit
`722350b4f61ee1281d7595d5656058f64a37c630`. The
[retained job log](../evidence/ci-storage-success-20261128.log) records inner UID 0
mapped only to outer UID 1001, kernel ENOSPC, zero available space, recovery after
capacity release, both synchronization-error cases and the expected rejection of
the frozen directory-retry control. Runtime: Python 3.14.4, SQLite 3.46.1,
util-linux 2.41.3 and GCC 15.2.0. These are hosted internal executions, not an
outside review or a power-loss experiment. The log contains probe summaries;
the full JSON report files from that ephemeral runner were not exported.

## File and directory synchronization errors

The second harness compiles `faults/sync_eio.c` into a private temporary shared
library. It supplies LD_PRELOAD only to its owned fixture/control subprocesses;
it does not install or load the library globally. A private file arms the failure.
The interposer resolves descriptor paths through `/proc/self/fd` and limits faults
to files inside the dedicated database directory, or the directory itself in a
separate case. It records each injected error. A same-library outside-scope control
must still synchronize successfully. Compiler, binary and source digests are recorded.

```sh
python3 sync_fault_probe.py --output evidence/my-sync-errors.json
```

This requires a compatible Linux dynamic loader, libc, `/proc` and a C compiler
available as `cc`. An unsupported backend or absent injection is not evidence of
correct recovery.

File-sync failures test rejection without acknowledging the failed write, worker
error visibility, preservation of prior work and recovery after disarming the fault.

The directory case exposed an indeterminate commit: HTTP 503 /
SQLITE_IOERR_DIR_FSYNC was returned while the submitted job was already present.
A second challenge found that the older read-only receipt retry returned 202 while
the directory sync error remained armed. The prespecified 503 expectation failed;
[the counterexample is retained](../evidence/directory-retry-counterexample.json),
with source under `audit/frozen-pre-directory-retry/`.

Current storage error responses explicitly say `outcome=indeterminate` and direct
the client to reuse the same ID/payload. In this profile, a stored-receipt retry
attempts to synchronize its directory before acknowledging it. Continuing EIO
therefore continues to return 503. After the fault is removed, the probe retries
the same ID, rejects a conflicting payload, and checks one effect after processing
and restart. A frozen negative-control service must reproduce the old retry gap;
an invalid execution is not counted as successful reproduction.

This extra directory synchronization is a conservative application policy. It does
not turn these tests into host-power-loss validation, nor prove every storage
stack honors synchronization. [Linux documents](https://man7.org/linux/man-pages/man2/fsync.2.html)
that file and directory synchronization are distinct operations. The precise
rollback-mode durability assumptions also matter; see [SQLite's documentation](https://www.sqlite.org/pragma.html#pragma_synchronous).

## Bounded persistence model and remaining physical gate

The [sync-shadow model](PERSISTENCE_MODEL.md) now reconstructs a fresh recovery
directory from synchronized file/name snapshots. Calibration demonstrates actual
discard of unsynchronized state, beyond killing the process. Its finite local
trace matched 42 expected outcomes and eight controls. That model still needs
independent review and broader schedule coverage. Physical-device power-loss
testing remains open; this model does not validate it.

A broader harness needs a disposable VM or explicit storage-fault model
whose write-persistence behavior is demonstrated, not assumed. Keep the client
witness outside the failed storage domain. Target journal creation/writes/sync,
database writes/sync, journal deletion and directory sync, then recover before
resubmitting witness payloads. Record exact image, runtime, filesystem, storage/cache
configuration and failure boundaries.

The oracle must distinguish acknowledged operations from offered but indeterminate
ones. Loss of acknowledged work under the declared storage assumptions is a failure.
An indeterminate operation may be absent or present; retrying its same ID/payload
must not create duplicate effects. Do not redefine expectations after a result.
Retain invalid runs and counterexamples as well as successful recoveries.

Killing Python is not this test. Killing a VM without demonstrating the guest/block
cache model is also insufficient to claim that power-loss behavior was validated.
An emulated storage model still does not certify a physical drive/controller.

## Combined reproduction

```sh
python3 validate.py --storage-faults
```

The validator creates a fresh evidence directory. Optional Chaos Toolkit execution
still uses the same evaluator and does not supply independent review. Current
aggregate results belong to [their recorded source digests](../evidence/storage-failure-gates/validation.json).
