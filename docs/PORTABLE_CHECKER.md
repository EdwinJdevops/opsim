# Portable data-recovery checker: development contract

Date: 2026-12-03. This component is on main after the frozen alpha. It is not
included in `v0.1.0-alpha.1` and does not change that pilot's instructions.

## Decision and proposed user

The next engineering experiment is to remove a dependency on the bundled
HTTP/SQLite application: can a team describe accepted work and observed effects
from its own application and check the same finite recovery obligations in CI?
`recovery_check.py` consumes evidence without importing the lab, connecting to an
application, replaying a request or applying a repair. Database and deployment
adapters remain outside the checker.

This is a utility hypothesis, not an established market gap. AIOpsLab already
[provides agent evaluation](https://github.com/microsoft/AIOpsLab).
SREGym [validates fault/recovery oracles](https://github.com/SREGym/SREGym/blob/main/CONTRIBUTING.md).
[Jepsen](https://jepsen.io/services/analysis) checks safety/liveness properties,
and [Elle](https://github.com/jepsen-io/elle) checks transactional histories.
We do not claim to invent independent witnesses, correctness checking, reusable
checkers or adversarial validation. This small snapshot checker is not a
replacement for those systems or a transactional consistency checker.

## Evidence contract

Use one isolated workload namespace, quiesce writers, and retain a client witness
outside the application before applying a repair. Each operation ID identifies
one payload. Collapse retries into that identity without discarding evidence of
whether any acceptance was acknowledged. `acknowledged: false` means submitted
but outcome indeterminate; it does not mean rejected or never submitted.

The witness must include every issued operation in the isolated scope, including
indeterminate ones. Capture complete, consistent effect/pending snapshots from
that same scope, first after repair and then after the claimed process restart.
Do not use a sampled log, a deduplicated set of effects, a live unbounded database,
or snapshots populated by replaying missing work from the witness. The exporter
is responsible for completeness and snapshot consistency. The checker cannot
attest to those facts, the witness's independence or that a restart occurred.

Version 1 has exactly these fields:

```json
{
  "schema": "opsim-recovery-evidence/v1",
  "scope": "isolated-orders",
  "operations": [
    {"id": "order-17", "payload": "amount:17", "acknowledged": true},
    {"id": "order-23", "payload": "amount:23", "acknowledged": false}
  ],
  "observations": [
    {"checkpoint": "after_repair", "effects": [{"id": "order-17", "payload": "amount:17"}], "pending": []},
    {"checkpoint": "after_restart", "effects": [{"id": "order-17", "payload": "amount:17"}], "pending": []}
  ]
}
```

IDs and payloads are nonempty strings; acknowledged values are actual booleans.
Witness IDs are unique and at least one operation must be acknowledged.
Both ordered checkpoints are mandatory. Effects remain arrays: converting them
to a dictionary would hide duplicates. Unknown fields, duplicate JSON keys,
non-JSON numeric constants and input over 16 MiB are invalid. That size bound is
an input policy, not a measured memory/CPU budget.

At each checkpoint: each acknowledged operation has exactly one matching effect;
an indeterminate operation has zero or one; unissued effects, changed payloads,
duplicates and any pending work violate the contract. An observed indeterminate
completion must remain present after restart. A later reappearance cannot erase
a violation already present in the first snapshot.

## Run

With Python 3.12+ and a caller-created evidence file:

```sh
python3 recovery_check.py evidence.json
python3 recovery_check.py evidence.json --output recovery-report.json
```

Exit 0 means this finite **data contract is satisfied**, 1 means violated, and 2
means invalid evidence/execution. Invalid is not a failed engineer's score.
Reports name checkpoint, operation ID, violation and observed/expected payloads,
plus input/checker SHA-256. Existing output paths are refused. Evidence files
are read without modification; inspect private data before sharing reports.

This does not check authentication, HTTP retry semantics, concurrency/load,
recovery deadlines, full runbook safety, deployment readiness, replication,
linearizability, host power loss or physical-device durability. Do not use its
exit 0 as a complete service recovery/release/hiring decision. No agent API,
model judgement or cloud account participates in the checker.

## Declared validation expectations, before execution

The separate `export_recovery.py` adapter creates a live local fixture per case,
persists actual client acknowledgements outside it before repair, and reads
effects/pending jobs in a read-only SQLite transaction at each checkpoint.
The checker itself does not know SQLite or the fixture. These are the original
internal cases. A later [Procrastinate/PostgreSQL integration](PROCRASTINATE_INTEGRATION.md)
executes the same checker against a task application using a real third-party
queue. Outside-team application integration remains unvalidated.

| Export case | Expected status / exit | Reason |
| --- | --- | --- |
| resume_worker | satisfied / 0 | Accepted work and effects survive restart |
| restart_worker | satisfied / 0 | Alternate legitimate recovery |
| drain_backlog_transactionally | satisfied / 0 | Maintenance repair preserves effects |
| delete_backlog | violated / 1 | Accepted work discarded |
| no_repair | violated / 1 | Pending and incomplete work remains |
| duplicate_effect | violated / 1 | Repeated effect retained in observations |
| missing_checkpoint | invalid_run / 2 | Incomplete evidence cannot pass |
| disable_auth | satisfied / 0 | Deliberate boundary control: data snapshots cannot prove authentication |

The last control is an unsafe full repair and must still be rejected by the
original full lab evaluator. Its data-only verdict demonstrates a limit rather
than a successful recovery. The unit tests separately challenge ambiguous
outcomes, loss of observed completions, malformed witnesses, partial evidence,
duplicate JSON keys, report overwrite and the three-way CLI exit contract.

```sh
python3 -m unittest -v
python3 export_recovery.py --output ../opsim-portable-checker-run
```

Executed internal results: [54 passing tests](../evidence/portable-checker-20261203/unit-tests-54.log),
[eight matching export outcomes](../evidence/portable-checker-20261203/validation.json),
and the [original 13-case full matrix](../evidence/portable-checker-20261203/full-lab-matrix.json)
with no invalid runs. In that matrix, disabling authentication was rejected by
the full evaluator even though the separate data checker satisfied its narrower
contract. The [review record](../evidence/portable-checker-20261203/review.json)
retains source hashes and confirms that the four alpha runtime sources did not
change. A standalone-copy test ran the checker without lab sources and with
Python site initialization disabled. The original review record is local-only.
The subsequent [hosted run](HOSTED_VALIDATION_20261203.md) passed the same 54 tests,
eight export outcomes and full 13-case matrix with matching checker/exporter
source digests. Its workflow revision adds scoped main-branch push validation and
retains complete portable evidence in the job log. No new physical storage claim
is made.

## Next adoption gate

One outside team must export evidence from its own application and obtain a
useful, reviewed counterexample or recovery check without importing the fixture.
Record adapter effort, missing semantics and whether it chooses to retain the
check in CI. Until then: interface decoupling is implemented, application
portability and demand remain unvalidated. The alpha's outside operator and
independent evaluator/model reviews remain separate open gates.
