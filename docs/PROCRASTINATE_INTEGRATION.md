# Recovery procedure experiment: Procrastinate and PostgreSQL

Development experiment after the frozen alpha. This uses the real third-party
Procrastinate queue and a deliberately small task application authored here.
It does not claim a Procrastinate bug, endorsement, outside review, customer
deployment or adoption. The unchanged portable checker receives only JSON;
it imports neither this application nor the queue library.

Both the initial and pinned-image hosted executions matched all eight declared
outcomes. The pinned [run 47284361221](https://github.com/EdwinJdevops/opsim/actions/runs/47284361221)
at `e7036df77416c96835b83e33b315e1a12e0334d7` passed all four jobs, including
the existing 54-test suite and 13-case original repair matrix. The local executor
had no PostgreSQL server or Docker; live queue execution occurred on the hosted
runner. Local read-only rechecks used the captured data.

## Failure and proposed use

Procrastinate documents that a forcibly killed worker can leave a job in `doing`
and that the stalled job can be retried. Business effects and queue completion
are separate transactions in this application. A job can therefore have committed
its effect without having reported completion. A runbook which retries it may
make the queue green while duplicating that effect.

The proposed use is a CI test for a team's recovery procedure: check recorded
business obligations as well as queue status. That is a usefulness hypothesis;
an internal third-party integration does not prove a team wants this tool.

## Declared outcomes, before execution

Each case owns a fresh random PostgreSQL schema. A real queue defer returns its
job ID before a client witness is saved outside PostgreSQL. A test-only barrier
then stops the task at an exact transaction boundary. The driver kills its own
worker through a pidfd, waits for exit, verifies the stalled job and committed
effects, and only then permits the documented stalled-job retry.

| Case | Expected queue state | Expected data-check exit |
| --- | --- | --- |
| healthy | succeeded | 0 |
| retry_before_effect | succeeded; one effect | 0 |
| retry_after_effect | succeeded; duplicate effect | 1 |
| atomic_receipt_retry | succeeded; one effect with pre-existing atomic deduplication | 0 |
| retrofit_without_reconciliation | succeeded; duplicate despite newly enabled deduplication | 1 |
| reconcile_then_retry | succeeded; confirmed prior effect reconciled before retry | 0 |
| split_receipt_retry | succeeded; receipt exists but effect is missing | 1 |
| no_repair | doing; no completed effect | 1 |

The atomic case has its receipt/effect transaction in place before the crash.
It is not proof that adding idempotency after an ambiguous commit repairs
history. The separate retrofit control demonstrates that limitation; the
reconciliation case checks the one existing matching effect while all writers
are stopped, backfills its receipt, then enables atomic handling before retry.
An ambiguous external payment/provider effect cannot be reconciled by assuming
the local task database is complete. Such an adapter needs its own evidence.

The effects table deliberately has no uniqueness constraint on operation ID;
duplicates remain visible. The safe receipt has a separate unique identity and
is committed atomically with a new business effect. The split variant deliberately
violates that rule. The checker does not write to or repair any of these tables.

## Dependencies and execution

Procrastinate is pinned to 3.12.0; the reviewed release source is commit
`0a47a4c1a6b56161cabef6d44cbe15d401f2fb58`. The optional integration uses
`requirements.txt` with distribution hashes. The original standard-library core
and frozen alpha acquire no dependency on PostgreSQL or Procrastinate.

Use only a disposable PostgreSQL database named `opsim_integration` on loopback.
Set PGHOST, PGPORT, PGDATABASE, PGUSER and PGPASSWORD for that disposable database.
The driver refuses other host/database identities. It creates only random
`opsim_it_` schemas and checks a per-schema ownership nonce before dropping them.
This is an accident-prevention guard, not a boundary against a malicious local
user. Never point the experiment at production or employer data.

```sh
python3 -m venv .venv-procrastinate
.venv-procrastinate/bin/python -m pip install --require-hashes -r integrations/procrastinate/requirements.txt
.venv-procrastinate/bin/python integrations/procrastinate/scenario.py --output ../opsim-procrastinate-trial
```

The output directory must be new. CI supplies its own disposable PostgreSQL
service, pinned to `postgres@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9`.
The observed server was PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1), with Python
3.14.4 and Procrastinate 3.12.0. Evidence records installed dependency versions
and source hashes. These are executed versions, not a broad support matrix.

Worker logs, external witnesses, crash observations, two consistent read-only
snapshots, concrete checker verdicts and cleanup results are retained. Snapshots
use one repeatable-read read-only transaction after the relevant workers stop.
`after_restart` refers to a new worker process, not a database or host restart.
The test's short heartbeat threshold is used only after positively observing
the owned worker's death; it is not production heartbeat tuning advice.

No multi-worker race, physical power loss, distributed exactly-once effect,
replication guarantee, load budget or hiring score is claimed. Every run is
internally authored automation; independent review and outside use remain open.

## Actual feedback and review without a server

Seven cases reported queue success. Three of those violated the data contract:
naive retry and idempotency retrofitted after the crash each produced two effects;
the split receipt/effect case produced zero. Reconciliation before retry retained
one effect. Counts stayed the same after the next worker restart. Every owned
worker stopped and every owned schema was cleaned up. The checker received
witnesses and snapshots, not case/repair names.

From a main checkout, inspect the captured wrong recovery with only Python:

```sh
python3 recovery_check.py evidence/procrastinate-20261204/pinned-capture/retry_after_effect/evidence.json
```

Exit 1 is the expected violation. The reconciled case exits 0:

```sh
python3 recovery_check.py evidence/procrastinate-20261204/pinned-capture/reconcile_then_retry/evidence.json
```

All eight pinned captures were also checked on Python 3.12.16 with site
initialization disabled and no queue/database dependency. Verdict objects matched
the hosted Python 3.14 results; input files remained unchanged.

Records: [checked summary and hashes](../evidence/procrastinate-20261204/review.json),
[actual outcomes](../evidence/procrastinate-20261204/outcomes.csv),
[pinned capture](../evidence/procrastinate-20261204/pinned-capture/validation.json),
[job statuses](../evidence/procrastinate-20261204/jobs-pinned.json),
[integration log](../evidence/procrastinate-20261204/pinned-ci.log), and
[core-suite log](../evidence/procrastinate-20261204/pinned-main.log).
The initial [capture](../evidence/procrastinate-20261204/capture/validation.json)
and [log](../evidence/procrastinate-20261204/ci.log) remain separate.

## Sources

- [Pinned stalled-job recovery documentation](https://github.com/procrastinate-org/procrastinate/blob/0a47a4c1a6b56161cabef6d44cbe15d401f2fb58/docs/howto/production/retry_stalled_jobs.md).
- [Pinned manager API](https://github.com/procrastinate-org/procrastinate/blob/0a47a4c1a6b56161cabef6d44cbe15d401f2fb58/procrastinate/manager.py).
- [Pinned schema configuration](https://github.com/procrastinate-org/procrastinate/blob/0a47a4c1a6b56161cabef6d44cbe15d401f2fb58/docs/howto/production/schema.md).
- [GitHub PostgreSQL service-container documentation](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers).
