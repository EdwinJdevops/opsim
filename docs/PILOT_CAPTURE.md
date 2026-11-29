# Outside operator pilot capture

Status: instrumentation internally tested; no completed outside pilot recorded.
This is a usability trial with a documented repair aid, not a blind diagnosis test,
hiring score or proof of seniority. The participant should not be coached live.

## Participant procedure

Clone the public repository into a disposable Linux environment. Record the exact
commit and freeze it during the trial. Follow [the operator contract](OPERATOR_WORKFLOW.md)
and [outside-trial protocol](OUTSIDE_TRIAL.md). Read source before execution.
Keep employer data and credentials out of the trial environment.

From the repository root, start the recorder with a new sibling output directory
and a self-chosen alias:

```sh
git rev-parse HEAD
python3 trial_capture.py --output ../opsim-operator-trial --participant outside-reviewer
```

Enter `opsim.py` arguments without an interpreter or script prefix. For example,
enter `deploy queue-backlog` to begin. The recorder returns the actual generated
session ID. Choose subsequent inspect, verify, configure, restart, debrief and
destroy commands from the operator guide. The recorder supplies a private state
root; do not add `--state-dir`. It executes argument lists directly, not a shell.
It does not choose or apply the repair for the participant.

Use `note TEXT` to record setup trouble, external commands/tools, documentation
read, prior solution exposure, AI assistance, hints and every intervention. Enter
`finish` when done. Record abandoned attempts too. If using a database tool for a
permitted repair, describe the exact commands in a note; outside actions are not
automatically observed by this recorder.

The transcript retains selected commands, exit statuses, stdout/stderr, wall-clock
command durations, timestamps and implementation hashes. Its Git SHA is recorded
when run inside a checkout. An exit status is not a skill score. It captures an
operator's account; it does not attest to identity, independence, honesty, absence
of outside commands or absence of AI assistance. Even terminal input cannot prove
human authorship. `outside_gate_closed` always stays false in machine output.

## Cleanup and return

The participant must explicitly destroy their session. The recorder separately
records sessions left running by the participant, then attempts cleanup using
the process-identity/pidfd checks loaded at recorder startup, under the session
lock. It does not execute a changed copy of the CLI. Fallback cleanup does
not count as successful participant cleanup. A forced recorder/host kill can
prevent fallback cleanup; retained state and the normal operator recovery rules
still apply. No evidence directories are recursively deleted.

The current `opsim-operator-capture/v2` report retains source read errors, final
source hashes, command execution status and partial timeout output with original
byte counts/hashes. Source changes and cleanup refusal invalidate a capture.
Capture exit 0 describes recorder completion, not repair acceptance or an outside
human result. See the [source-change cleanup audit](RECORDER_CLEANUP_AUDIT.md) for
two preserved failures in the earlier recorder and the regression evidence.

Review `trial.json` and retained session verification reports before sharing.
Publish the transcript, exact commit/source hashes and a short statement of
observed friction on issue #4. Do not publish configuration files containing
session tokens or private workstation/employer data. If private details must be
removed, retain the original locally and explicitly identify each redaction; do
not silently edit outcomes. Maintainers should assess evidence and interventions
before marking any outside trial complete.

Evaluator correctness is separate: issue #1 requires a reviewer-authored
legitimate alternative and an unsafe repair, expected verdicts specified first,
against unchanged checks. Completing this guided operator workflow cannot close
that gate.

## Internal checks already executed

The internally scripted [full workflow transcript](../evidence/operator-capture-internal-02/trial.json)
records deployment, inspection, rejection before repair, configuration, restart,
acceptance after repair, debrief and two idempotent destroys. A separate
[fallback-cleanup transcript](../evidence/operator-capture-internal-03/trial.json)
leaves the participant's destroy step undone and records recorder cleanup instead.
Both explicitly identify automated internal execution. Neither is an outside
participant, a usability success claim or independent review.
