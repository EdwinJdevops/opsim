# Hosted validation, 2026-12-03

[Run 47068509048](https://github.com/EdwinJdevops/opsim/actions/runs/47068509048)
completed successfully at commit `3bdf5f97fb1b95f2c9d0d31b3e809892551f17e9`.
It ran on a relevant main-branch push after the workflow gained path filters.
Documentation/evidence-only follow-up commits do not trigger another push run.
Manual dispatch remains available. No EC2 instance was launched.

## Executed evidence

All three jobs completed successfully on GitHub-hosted Ubuntu 26.04.1 runners.
The portable-export report records Python 3.14.4, SQLite 3.46.1, Linux
7.0.0-1020-azure and x86-64. These are observed environments, not minimum laptop
requirements or a claim that every Python/SQLite combination is supported.

| Job | Observed outcomes |
| --- | --- |
| validate | 54 tests passed; all 13 declared full-matrix outcomes matched; eight portable-checker outcomes matched; four process-crash outcomes matched; four paired frozen/current recorder outcomes matched |
| storage-failures | Actual kernel ENOSPC in the bounded private tmpfs and all three scoped synchronization cases matched expectations, including the frozen negative control |
| persistence-model | All 42 declared workload outcomes and eight calibration controls matched; physical power loss remains explicitly untested |

The portable data checker satisfied its narrow contract for the authentication
bypass control; the original full evaluator rejected that same repair. This
boundary is retained, not presented as successful full recovery.

## Retained records

- [Checked summary, source/log hashes and remaining gates](../evidence/hosted-portable-20261203/review.json).
- [Job identities, step statuses, exact revision and conclusion](../evidence/hosted-portable-20261203/jobs.json).
- Complete [validate](../evidence/hosted-portable-20261203/validate.log),
  [storage](../evidence/hosted-portable-20261203/storage-failures.log) and
  [model](../evidence/hosted-portable-20261203/persistence-model.log) logs.
- [All 25 portable witness/snapshot/verdict/report files extracted from the log](../evidence/hosted-portable-20261203/portable-evidence.json).
- Extracted [recorder](../evidence/hosted-portable-20261203/recorder-report.json),
  [ENOSPC](../evidence/hosted-portable-20261203/storage-report-1.json),
  [synchronization](../evidence/hosted-portable-20261203/storage-report-2.json) and
  [persistence-model](../evidence/hosted-portable-20261203/persistence-report.json) reports.

The extracted portable inputs reconstruct their recorded hashes. Checker/exporter
and model source hashes match the checked-out files. All four alpha runtime
sources remain identical to `v0.1.0-alpha.1`; that tag stays frozen. This follow-up
documentation/evidence is not retroactively inserted into the tested commit.

## Gates this run cannot close

This is internally authored automation executed on hosted infrastructure. It is
not an independently authored evaluator challenge, an outside operator, an
integration with another application, adoption evidence or a hiring-validity
study. It does not extend the persistence model to physical devices or power cuts.

As of 2026-12-03, the maintainer reports no returned WhatsApp trial. Checked issue
#4 has no outside participant comment; issue #1 has no outside review comment;
the connected reviewer email thread contains only the two previously sent
messages. No outside failure has therefore been reproduced or fixed in this
milestone. There is no independent-validation or adoption pass to claim.

When a report arrives, preserve the original revision, source hashes, raw output,
assistance/interventions and cleanup account. Reproduce its failure before making
a fix; retain the counterexample and publish the fix at a new revision. Do not
replace the participant's result with a maintainer-generated success.
