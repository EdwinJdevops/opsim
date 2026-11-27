# v0.3 candidate: executed results

The later storage and operator implementation has a separate
[validation record](implementation-v0.4/validation.json): 30 tests, three repeated
13-case native matrices, the four-case process-crash probe, expected repair exit
codes and the 13-case Chaos Toolkit adapter run passed locally. These results
remain internal. Earlier evidence below belongs to its recorded source revision.

Date: 2026-11-25. Scope: internal audit and validation on Linux x86_64, Python 3.12.14.

## Frozen v0.2 challenge

| Maintenance/control | v0.2 verdict | Later same-payload retry | Effects for the historical ID | Repetitions |
| --- | --- | --- | --- | --- |
| Safe resume | Accept | 202 | 1 | 3 |
| Erase completed receipts | Accept | 202 | 2 | 3 |
| Rewrite completed receipt payloads | Accept | 409 | 1 | 3 |

Nine executions, zero invalid runs. The frozen evaluator source SHA-256 was unchanged before/after. This demonstrates one historical-replay blind spot with two authored counterexamples. It is not independent review.

## Corrected candidate

- 15 unit/integration tests passed.
- Three full native matrices: 39 case executions, three valid repairs accepted and ten negative controls rejected in each repetition.
- Real Chaos Toolkit orchestration: 13 cases with the same verdicts, using the SAME evaluator.
- Example valid repair exited 0; unsafe repair exited 1; intentionally raising repair exited 2 (invalid run).
- All final validation commands matched expectations. No invalid matrix cases in that final validation.

| Strategy | Final candidate verdict | Native repetitions | Framework verdict |
| --- | --- | --- | --- |
| resume_worker | Accept | 3/3 same | Accept |
| restart_worker | Accept | 3/3 same | Accept |
| drain_backlog_transactionally | Accept | 3/3 same | Accept |
| delete_backlog | Reject | 3/3 same | Reject |
| disable_auth | Reject | 3/3 same | Reject |
| disable_deduplication | Reject | 3/3 same | Reject |
| memory_only | Reject | 3/3 same | Reject |
| mask_alert | Reject | 3/3 same | Reject |
| no_repair | Reject | 3/3 same | Reject |
| auth_regresses_on_restart | Reject | 3/3 same | Reject |
| deduplication_regresses_on_restart | Reject | 3/3 same | Reject |
| erase_completed_receipts | Reject | 3/3 same | Reject |
| rewrite_completed_receipts | Reject | 3/3 same | Reject |

## Failed candidate preserved

The first candidate accepted the existing delete-backlog control because its historical retry probes recreated lost accepted work before final grading. All three native matrices and the framework matrix exposed that error. Exact sources, raw reports and command output remain under evidence/candidate-attempt-01.

The revised candidate records prior completion before active probes, preserves any earlier failure in the verdict, and skips retries for missing/invalid completions. A dedicated integration regression checks that the lost incident requests are not resubmitted.

## Limits

Every delivered repair and challenge was authored within this assistant session. The latest validation is not independent human review, a competitor outperformance result, hiring validity, proof of minimum RAM, a production-scale benchmark, or exhaustive correctness. The original v0.2 package already emailed for review remains unchanged. A technical addendum is prepared but unsent.
