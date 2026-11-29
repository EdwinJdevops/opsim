# Pilot recorder source-change cleanup audit

Date: 2026-11-29. This is an internal operational audit, not an outside pilot or
security certification. The HTTP/SQLite service, PID ownership policy and storage
model are unchanged by this patch.

## Reproduced failures

The recorder at `a0033d1f9ea12f327f3b5c530c15396ae4806f80` was run against an
isolated source copy and a fresh private state directory. After deployment, the
audit modified only that disposable copy, then sent `finish`:

| Case | Frozen behavior | Required behavior |
| --- | --- | --- |
| Remove `storage.py` | Final hashing raises before cleanup; exit 1, service still alive, final report incomplete | Retain unreadable-source error, invalidate the trial and stop the owned service |
| Replace `opsim.py` with a controlled raising script | Fallback destroy executes the changed CLI; exit 2 but service remains alive | Do not execute changed CLI source during cleanup; invalidate and stop the owned service |

The [original counterexamples](../evidence/trial-capture-counterexamples-20261129.json)
include raw stdout/stderr, reports and owned-process liveness observations.
The [frozen recorder](../audit/trial-capture-v1/trial_capture.py) is unchanged.
Source modification violates the trial's frozen-checkout requirement; that makes
an invalid trial, but should not prevent safe cleanup or final evidence capture.
These observations establish a local resource leak and reporting failure, not a
remote exploit or an untrusted-repair sandbox escape.

## Change

The recorder loads the existing process-identity/pidfd ownership checks at startup.
Fallback cleanup validates its private session directory and manifest under the
session lock, checks the recorded process identity, stops only that owned process,
and retains a destroyed manifest. It does not spawn a later copy of `opsim.py`.
A stale identity is refused and recorded; the recorder does not guess a PID or
signal an unrelated process to make cleanup look successful.

Source read failures now become structured invalid-trial evidence. Source hashes
at the end and unreadable-source errors remain in the report. Cleanup failure also
makes the capture invalid. A new command is recorded as `running` before launch;
finished commands retain actual exit status. Deadline expiry and handled command
interruption are invalid executions. Temporary output files allow partial output
to be retained on those paths rather than losing it inside an exception. Captured
stdout/stderr include byte counts and SHA-256 hashes; their displayed text uses
UTF-8 replacement for undecodable bytes. The hashes cover original bytes, so text
with replacements is not a byte-for-byte reconstruction.

The report schema is now `opsim-operator-capture/v2`. Each command distinguishes
`running`, `executed` and `invalid_run`. A nonzero executed CLI exit remains visible;
it is not rewritten as a successful result. Capture exit 0 means recording finished
without source/recording/cleanup invalidity. It does not mean a repair passed or a
human gate closed. `outside_gate_closed` stays false.

## Reproduction and results

```sh
python3 -m unittest -v test_trial_capture
python3 audit_trial_capture.py --output evidence/my-recorder-audit.json
python3 -m unittest -v
```

The [paired audit](../evidence/trial-capture-cleanup-audit-20261129.json) runs both
mutations against frozen and current recorders. The frozen service remains alive
in both cases; the audit driver then stops it using the original captured identity.
The revised recorder exits 2, retains an invalid report, and stops its service in
both cases. All four expected outcomes matched. An invalid audit execution cannot
count as reproducing the negative control.

[Local full-suite evidence](../evidence/trial-capture-tests-20261129.json) records
37 passing tests, including six recorder regressions: both source-change failures,
stale-identity refusal, participant destroy versus fallback, timeout preserving
partial output and byte hashes, and an executed nonzero command exit. This audit
has not exercised every possible interruption, OOM, forced recorder kill, disk-full
or filesystem failure. Those limits must remain separate from observed passes.
The manual CI workflow additionally runs the paired audit and prints its report.

The [hosted run](https://github.com/EdwinJdevops/opsim/actions/runs/46263612129)
at `eca7634ea57a7b5f189ec57e478f3b01347cc7a4` passed all three jobs. Its
validation job passed 37 tests, the repair matrix, process-crash checks and all
four paired recorder outcomes. The full
[validation log](../evidence/ci-recorder-validation-20261129.log) is retained;
the complete [hosted paired audit](../evidence/trial-capture-hosted-audit-20261129.json)
is extracted from its timestamp-prefixed JSON. This remains internal validation.

## Remaining boundaries

Same-user source hashes and a local transcript are not trusted attestation. The
recorder is not a sandbox, does not observe all outside commands, and cannot prove
human identity or independence. A forced process/host kill can prevent reporting
and fallback cleanup. Failure to write the evidence filesystem can prevent a final
report even when the recorder attempts cleanup. Private state and the normal
process-ownership recovery rules still apply.

Outside evaluator/model review and an unaided operator trial remain open. Nothing
in this patch changes the earlier storage model's finite scope or demonstrates
physical-device power-loss behavior.
