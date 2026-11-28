# Outside review and unassisted operator trial

Status: no completed outside result has been recorded in the review issue or the
existing reviewer correspondence as of 2026-11-28. A sent request is not a review,
delivery confirmation, endorsement or adoption result.

## Two questions, two records

1. **Evaluator review:** can a reviewer author a legitimate alternative repair and
   an unsafe repair against frozen checks, with expected outcomes specified first?
   Follow [the review protocol](REVIEW_PROTOCOL.md) and record all source digests,
   including `storage.py`. Earlier v0.3 challenges have their own frozen commits.
2. **Operator usability:** can an outside engineer complete the persistent session
   without maintainer intervention and explain any setup or cleanup failure?
   Follow [the operator instructions](OPERATOR_WORKFLOW.md) against a recorded
   current commit. The documented repair aid is allowed for this usability test.

Reading the supplied solution does not demonstrate independent diagnosis. This is
not a blind incident assessment or a validated hiring/seniority benchmark. Record
any prior exposure, AI assistance, hints or maintainer intervention. No assistant-
generated participant or synthetic review can close either human gate.

## Reproduction entry point

Use a disposable Linux environment containing no employer incident data or production
credentials. Inspect code before executing repair modules or optional fault shims.

```sh
git clone https://github.com/EdwinJdevops/opsim.git opsim-review
cd opsim-review
git rev-parse HEAD
python3 --version
python3 -m unittest -v
```

Retain the commit SHA; do not pull changes while a session is running. Follow the
operator workflow through deploy, inspect, repair, verify, debrief and destroy.
The optional [pilot capture tool](PILOT_CAPTURE.md) records chosen commands and
interventions while keeping the human gate open for reviewer assessment. It does
not apply a repair or establish independent authorship.
Fault-injection compiler/mount privileges are not prerequisites for this core
operator usability trial. Run optional probes separately only if reviewing them.

## Return evidence

Record the commit, source digests, kernel/OS, architecture, Python and SQLite
versions, commands, exact exit statuses and raw reports. Record which documentation
was read, every intervention and why, unclear instructions, stale state, leftover
resources and whether a second session would help a named engineering task.
For evaluator review, include submitted repair source and its expected/observed
verdicts. Do not discard failed or invalid runs.
For the storage model, review its stated persistence rules, interposer scope,
calibrations and pre-replay oracle separately. A passing finite model run is not
physical-device testing. See [the exact model contract](PERSISTENCE_MODEL.md).

Return the usability record on issue #4, or the evaluator challenge on issue #1
with the exact revision reviewed. A disagreement is useful evidence, not a reason
to adjust the expected result to preserve a passing badge. Remove credentials and
employer-private material before publishing a report.

One completed trial closes only that observed trial. It does not establish repeat
team adoption, population-wide usability, production reliability or hiring validity.
