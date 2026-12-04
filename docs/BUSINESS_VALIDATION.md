# Business validation contract for the alpha

Date: 2026-12-01. These are hypotheses and decision rules, not customer findings.
No completed outside pilot, repeat team use, willingness to pay, hiring validity,
market share or platform-replacement result is claimed in the checked records.

Post-alpha experiment, 2026-12-03: a [standalone data checker](PORTABLE_CHECKER.md)
accepts application-independent recovery evidence. This is a bounded interface
experiment using the existing fixture as its first exporter, not a new scenario
catalog or a validated product pivot. Its next gate is an outside team exporting
its own application's evidence and choosing to retain the check for a named task.
The alpha pilot and independent review gates remain open.

2026-12-04: a [Procrastinate/PostgreSQL integration](PROCRASTINATE_INTEGRATION.md)
now demonstrates three queue-success outcomes that violate the data contract
and a reconciliation-before-retry procedure that preserves the observed effect.
This is technical evidence, not customer validation. The proposed job is to let
a team check its own queue-recovery procedure in CI against business-operation
evidence. A team must still supply its application/runbook, review adapter
assumptions and choose to retain the check. No economic benefit is established.

## Proposed initial users

| User | Proposed job | Current evidence | Missing evidence |
| --- | --- | --- | --- |
| Engineer practicing recovery | Repair a local incident without discarding accepted work or weakening auth/retries | Executable lifecycle, accepted alternatives and unsafe controls | Outside engineer finishes unaided and identifies a concrete benefit |
| Maintainer writing an exercise | Challenge whether the evaluator distinguishes legitimate and unsafe repairs | Frozen false acceptances, regression checks and repair-file interface | Reviewer-authored repairs against frozen checks; false acceptance/rejection findings |
| Team running a rehearsal | Use an inspectable exercise and retained evidence in a facilitated session | Source and capture tooling are available | Named team completes a session and voluntarily requests a second one |

The narrow proposed benefit is an inspectable recovery contract and evidence of
what the grader missed. Running locally removes a cloud account from this fixture's
requirements. Neither fact establishes economic savings, learner outcomes or demand.
No paid-platform feature/cost comparison or industry-standard claim is supported
by this alpha's execution results.

## Pilot questions and records

Before the session, record the participant's intended task, prior solution
exposure and relevant environment. During it, capture setup failures, commands,
help/AI use, invalid runs, cleanup and points of confusion. Afterwards ask:

1. What named engineering task did this help you practice or review?
2. Which outcome or instruction was wrong, unclear or untrustworthy?
3. Would you choose a second session for that task? What would make it unnecessary?

Return the exact revision, transcript and raw verification reports under the
[outside-trial protocol](OUTSIDE_TRIAL.md). The maintainer reviews those records;
the tool cannot certify independence. A successful guided usability trial does
not prove blind diagnosis ability or predict job performance.

## Scope decisions

The current proposed expansion threshold remains three unaided outside runs and
two teams choosing a second session. These are project decision rules, not a
statistically validated adoption metric. Record denominators and unsuccessful
attempts; do not count downloads, stars, impressions or a sent invitation as a
completed pilot. Investigate every unsafe acceptance or legitimate rejection
before relying on that evaluator revision.

Until there is evidence of repeat use, keep the core to this one fixture, repair
contract and review workflow. Do not add a bundled Kubernetes/cloud platform,
large scenario catalog or monetization infrastructure simply to make the launch
look larger. If participants cannot name a useful task or do not choose to return,
revise or stop the proposed expansion and retain the results.

## Tonight's public request

The alpha invites a bounded contribution: an outside engineer completes the
workflow without live maintainer coaching, or a reviewer supplies one legitimate
alternative and one unsafe repair with expected verdicts specified before running.
Publish problems and disagreement with the same care as successful results.
This invitation is the business experiment; its response is not yet evidence.
