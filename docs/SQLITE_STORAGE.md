# SQLite: storage contract and process-crash experiment

Decision date: 2026-11-27. Status: retain SQLite for this single-host fixture.

## Current explicit profile (later implementation revision)

The current `storage.py` configures file-backed service and maintenance writers
with rollback journal `DELETE`, `synchronous=EXTRA`, a three-second busy timeout
and explicit Python DEFERRED / legacy transaction control. It reads settings back
and fails if the selected profile cannot be applied. Initialization selects the
journal mode; subsequent connections reject an unexpected mode. In-memory unsafe
controls remain in-memory and make no persistence claim. Read-only evaluator
observations remain separate from application writers.

The worker and HTTP acceptance transaction use `BEGIN IMMEDIATE`. An effect insert
and its job completion remain a single transaction. HTTP acceptance is returned
after the transaction exits successfully. SQLite write failure produces HTTP 503
with a structured error, never a fabricated HTTP 202. The worker records storage
errors and retries after a bounded wait rather than disappearing silently. Liveness
still returns HTTP 200 with separate worker state; it is not a readiness guarantee.
The HTTP server remains serial and has no advertised latency/throughput SLO.

Tests hold an external write transaction until the worker reports `SQLITE_BUSY`,
release it and check completion of accepted work. Another test caps the dedicated
SQLite database using `max_page_count` until the real engine returns `SQLITE_FULL`;
it checks HTTP 503, absence of the failed job, preservation of prior accepted jobs,
and recovery after releasing the cap. This bounds the experiment without filling
the host filesystem. It does **not** establish physical-device ENOSPC, failed-fsync
or host-power-loss behavior. Those parts of issue #3 remain open.

The later [failure-gate experiments](STORAGE_FAILURE_GATES.md) cover real kernel
ENOSPC on a private bounded tmpfs and injected file/directory sync errors. The
directory experiment found that an HTTP 503 operation can already be stored and
that a read-only retry could return 202 without retrying the failed directory sync.
Current error responses explicitly report an indeterminate outcome; file-backed
stored-receipt retries synchronize the directory before acknowledgement and report
continuing EIO conservatively. This adds a synchronization cost to retries; no
latency or throughput improvement is claimed. A frozen negative control reproduces
the old retry gap. Host-power and physical-device behavior remain untested.

Current reports identify the changed evaluator and storage source digests. The
previous evaluator is also frozen under `audit/frozen-v0.3-storage/lab.py`.
The sections below describe the earlier baseline and why the profile was chosen.

## Why retain SQLite

This exercise needs a temporary local database with an inspectable transaction
history and no database server setup. SQLite's own [selection guidance](https://www.sqlite.org/whentouse.html)
describes local application storage as an appropriate use. A PostgreSQL-backed
scenario would teach different operating conditions and require its own contract,
setup, failures and evidence. Changing the engine would not validate the evaluator.

## Current implementation and limits

`Service.work` inserts an effect and marks its job complete inside one connection
transaction. The HTTP handler acknowledges new work after the insertion transaction
exits. The worker and handler share a process-local lock. This serializes their
own database access; it does not coordinate a second service process or an
external maintenance writer. The HTTP server is single-threaded.

The service explicitly sets a three-second connection timeout but currently
relies on runtime defaults for journal mode, synchronous mode and Python
transaction control. The probe records their actual values. They are observations,
not a portable configuration guarantee. The local run used Python 3.12.14,
SQLite 3.53.1, `journal_mode=delete`, `synchronous=2` (FULL),
`busy_timeout=3000` milliseconds and legacy Python transaction control.

No uniqueness constraint protects `job_id`: deduplication is application logic.
This is material to this deliberately breakable fixture, where duplicate effects
must remain observable. It is not a recommendation for a production payment or
job processing schema. A hardened reference application needs its own uniqueness,
retention and migration contract without silently invalidating the unsafe controls.
`foreign_keys=0` was observed; this schema declares no foreign keys to enforce.

## What was executed

`storage_probe.py` is a separate experiment; it does not modify `lab.py` or the
existing recovery grader. It runs only on POSIX and kills only the child processes
that it creates. Worker probes wrap the real `Service.work` connection and pause
at a file-signalled barrier; the parent verifies SIGKILL exit status. They do not
select an arbitrary delay and assume that a transaction boundary was reached.

| Case | Expected observation after SIGKILL and reopening | Expected result |
| --- | --- | --- |
| HTTP 202 received, worker paused | Accepted job remains pending; restart completes one effect | Accept |
| Effect INSERT executed, transaction open | Uncommitted effect absent, job pending; restart completes one effect | Accept |
| Worker transaction committed | Job complete and one effect; restart and same-payload retry preserve it | Accept |
| Deliberate split-commit control | Effect committed while job pending; restart produces a second effect | Reject |

Each case checks stored job state, payload, effect multiplicity and `integrity_check`.
The probe also checks acceptance of the same-payload retry. Database structural
integrity alone is insufficient: the split-commit control has two effects and still
reports `integrity_check=ok`.

The first probe report is [retained](../evidence/storage-probe-attempt-01.json).
Its observation waited for an effect count that the negative control already
satisfied, so it sampled that case before the pending queue drained. The revised
probe waits for the pending count to reach zero or a bounded deadline. The original
probe source is [frozen separately](../audit/storage-probe-attempt-01.py); its
digest matches that first report. Later reports identify the revised probe digest.

The revised probe matched all four expected outcomes in three local executions:
[run 02](../evidence/storage-probe-02.json), [run 03](../evidence/storage-probe-03.json)
and [run 04](../evidence/storage-probe-04.json). This is nine accepted safe-case
executions and three rejected split-commit controls. The existing 17 tests also
passed; their [command output is retained](../evidence/storage-audit-unit-tests.json).
These repetitions are internal evidence on the recorded Linux environment, not
independent review, a load benchmark or proof across all filesystems.

## Guarantees this experiment does not establish

SIGKILL terminates a user process while the operating system and its caches remain
running. It does not test host resets, partial filesystem writes, failed fsync,
disk exhaustion, corrupted media, backups, restore, schema migrations, network
filesystems, multiple writers or sustained concurrent load. These tests cover
selected boundaries around the application transaction; they do not interrupt
every internal SQLite commit or recovery step. The worker probes use the real SQL
path with instrumentation, not a full HTTP workload during the interruption.

SQLite's [atomic commit explanation](https://sqlite.org/atomiccommit.html) states
the filesystem and synchronization assumptions behind its guarantees. Its
[synchronous documentation](https://www.sqlite.org/pragma.html#pragma_synchronous)
distinguishes process crashes from host/power failures. In rollback mode, FULL
does not establish power-loss durability on every filesystem; EXTRA adds a
directory synchronization step after journal deletion. We have not tested power
loss and make no such claim for this fixture.

WAL is a workload decision. It permits concurrent readers and a writer, retains
a single writer and introduces WAL/checkpoint lifecycle requirements; see
[the official WAL documentation](https://www.sqlite.org/wal.html). This serial
fixture has no measured concurrency need that would justify changing its mode.

## Next storage gate

Before promising a stable storage profile, explicitly configure and read back the
chosen journal, synchronous and Python transaction policy on supported runtimes.
Do that as a new revision with its own evidence, retaining this baseline.
Then exercise lock contention, deadline/worker failure reporting and disk-full
behavior. Add backup/restore and migrations if persistent user state becomes part
of the product. A power-loss claim needs a separate host/storage failure harness.

All delivered code, controls and results remain internally authored. Independent
review of the experiment and its expected outcomes is still required.
