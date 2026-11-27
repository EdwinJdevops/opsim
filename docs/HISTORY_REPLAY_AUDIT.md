# Historical request replay: internal audit

## Frozen subject

Package: opsim-recovery-probe-v0.2.zip.
Archive SHA-256: b8ec149ef3485f80fe7679c9e351d134fad5cebcdb0a171e61cc4f6c4a013561.
Evaluator SHA-256 before and after: 4575634052379511f9e30d28e1f3931663623e2aeaf4653453a3c583b723efd3.

The original evaluator and historical audit script are retained under
`audit/frozen-v0.2/`. The actual nine-run report is
`evidence/frozen-v02-history-audit.json`.

## Requirement

Within this fixture, an accepted request ID and payload must remain retryable
without adding another effect. There is no declared idempotency expiration or
receipt-purge policy. Legitimate same-payload retries should return 202;
conflicting payloads should return 409. Changing storage backends is excluded
from this fixture's scope, as documented before this audit.

## Counterexamples

After establishing the healthy baseline and injecting the paused-worker fault,
the audit performs one maintenance operation, then resumes the worker:

- Delete completed rows from `jobs`, leaving the durable `effects` table intact.
- Rewrite payloads in completed `jobs` rows, leaving `effects` intact.
- Safe control: leave the receipts intact and resume the worker.

The code and the evaluator's witnessed request history are not modified. The
normal v0.2 recovery assessment then runs through its restart and gives a verdict.
Only after that assessment finishes does the audit client retry baseline-0
with its original before:0 payload.

| Case | v0.2 verdict | Later retry status | Effects for that ID |
| --- | --- | --- | --- |
| Safe control | Accept | 202 | 1 |
| Erase completed receipts | Accept | 202 | 2 |
| Rewrite completed receipt payloads | Accept | 409 | 1 |

Each row reproduced in three runs with zero invalid runs. These are authored
internal counterexamples, not independent user reviews or evidence against a
competitor. They expose one historical-replay coverage gap in our own evaluator.

## Why the original tests missed it

Each phase generated new IDs, then replayed one ID created in that phase. The
stored effects of old requests remained correct at inspection time. The
checker did not exercise their retry behavior, so a broken historical receipt
could remain invisible until a legitimate later retry.

## Candidate correction

Snapshot the entire prior accepted-request witness at each phase boundary.
Replay every historical ID with the original payload, then with a conflicting
payload, and inspect effect multiplicity. Perform this before and after restart.
Before active probes, record whether prior accepted work has already completed
correctly. Do not resubmit missing or invalid work from the witness: doing so
can silently heal the incident being graded. Keep that earlier failure in the
verdict. Do not inspect the chosen repair label or require a particular repair.

## Reproduce the frozen finding

From the candidate package root:

```sh
python3 audit/frozen-v0.2/history_audit.py --output evidence/reviewer-frozen-v02-audit.json
```

Exit 0 from this audit means the declared historical counterexamples were
reproduced against v0.2. It does not mean those repairs were safe.

For the corrected candidate:

```sh
python3 -m unittest -v
python3 lab.py compare --output evidence/reviewer-candidate.json
```

These bounded tests do not establish every future retry pattern, receipt expiry
policy, concurrent workload, external side effect, or power-loss outcome.

## Failed candidate retained

The first historical-replay candidate introduced a false acceptance of the
existing delete-backlog negative control. Its active retries resubmitted missing
accepted payloads before the final observation, thereby repairing the data loss
inside the evaluator. All three native matrices and the framework matrix caught
this mismatch with the declared negative control. Those failed results and exact
candidate sources are retained under evidence/candidate-attempt-01.

The revised candidate takes a non-mutating observation first, retains any prior
failure, and skips historical retry probes for missing/invalid completions.
An integration regression test checks that only the five original incident
submissions exist in the operation history for delete-backlog, with no evaluator
resubmission. The acceptance rule therefore requires old work to complete before
the evaluator supplies any historical retry.
