# Recovery procedure experiment: Procrastinate and PostgreSQL

Development experiment after the frozen alpha. This uses the real third-party
Procrastinate queue and a deliberately small task application authored here.
It does not claim a Procrastinate bug, endorsement, outside review, customer
deployment or adoption. The unchanged portable checker receives only JSON;
it imports neither this application nor the queue library.

Execution status at this initial implementation: the PostgreSQL workload has
not yet run. The declared expectations below must match a retained hosted result
before any integration success is claimed.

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

The output directory must be new. The CI workflow supplies its own disposable
PostgreSQL service. Its `postgres:17` tag can move; retain the actual image digest
and observed server version from the hosted run, not just the tag. Evidence
captures the actual installed dependency versions and source hashes.

Worker logs, external witnesses, crash observations, two consistent read-only
snapshots, concrete checker verdicts and cleanup results are retained. Snapshots
use one repeatable-read read-only transaction after the relevant workers stop.
`after_restart` refers to a new worker process, not a database or host restart.
The test's short heartbeat threshold is used only after positively observing
the owned worker's death; it is not production heartbeat tuning advice.

No multi-worker race, physical power loss, distributed exactly-once effect,
replication guarantee, load budget or hiring score is claimed. Every run is
internally authored automation; independent review and outside use remain open.

## Sources

- [Pinned stalled-job recovery documentation](https://github.com/procrastinate-org/procrastinate/blob/0a47a4c1a6b56161cabef6d44cbe15d401f2fb58/docs/howto/production/retry_stalled_jobs.md).
- [Pinned manager API](https://github.com/procrastinate-org/procrastinate/blob/0a47a4c1a6b56161cabef6d44cbe15d401f2fb58/procrastinate/manager.py).
- [Pinned schema configuration](https://github.com/procrastinate-org/procrastinate/blob/0a47a4c1a6b56161cabef6d44cbe15d401f2fb58/docs/howto/production/schema.md).
- [GitHub PostgreSQL service-container documentation](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers).
