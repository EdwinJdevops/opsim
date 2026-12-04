# opsim

Local incident rehearsals with executable recovery checks.

**[Release: 0.1.0-alpha.1](https://github.com/EdwinJdevops/opsim/releases/tag/v0.1.0-alpha.1) — experimental prerelease.** One synthetic HTTP/SQLite exercise,
internally tested on Linux. Independent review, production fidelity, hiring
validity and team adoption are unproven.

Start with the [alpha release contract](docs/ALPHA_RELEASE.md),
[security boundary](SECURITY.md) and [business validation plan](docs/BUSINESS_VALIDATION.md).
The alpha ships one recovery exercise and inspectable evidence. Outside pilots
and independent review remain required before stronger claims or scope expansion.
The [post-alpha decision](docs/POST_ALPHA_PLAN.md) distinguishes competitive
overlap, broader infrastructure coverage and the separate hiring-validity question.

An available service can still have lost accepted work, weakened authentication,
or broken retry behavior. This prototype evaluates those obligations before
and after a process restart and tests the evaluator against unsafe repairs.

## Run locally

Linux and Python 3.12 or later for the current supported development profile.
Persistent sessions additionally require `/proc`, `fork`, and working pidfd APIs
in the same PID namespace across commands. The implementation uses the standard
library; the recorded local runtime is Python 3.12.14. Run from the repository root:

```sh
SESSION=$(python3 opsim.py deploy queue-backlog | python3 -c 'import json,sys; print(json.load(sys.stdin)["session"])')
python3 opsim.py inspect "$SESSION"
python3 opsim.py configure "$SESSION" --paused false
python3 opsim.py verify "$SESSION"
python3 opsim.py debrief "$SESSION"
python3 opsim.py destroy "$SESSION"
```

`deploy` leaves an owned service running after the launcher exits. `inspect`
shows its endpoint, queue state and diagnostic paths. The `configure` command
is a fixture repair aid; direct inspection and edits to the dedicated local
configuration/database are also permitted. `verify` observes accepted work before
active probes, restarts the owned service, and preserves each attempt. `destroy`
stops the service and retains evidence. See [the operator contract](docs/OPERATOR_WORKFLOW.md).

For the automated repair matrix and trusted repair modules:

```sh
python3 -m unittest -v
python3 lab.py compare --output evidence/my-run.json
python3 lab.py evaluate --repair-file review/sample_repair.py --output evidence/my-repair.json
```

For the bounded POSIX process-crash experiment:

```sh
python3 storage_probe.py --output evidence/my-storage.json
```

See [the SQLite storage decision and experiment](docs/SQLITE_STORAGE.md) and
[the remaining engineering gates](docs/ENGINEERING_GATES.md). A process kill
does not simulate loss of host power.

The fixture binds to loopback. Automated cases use temporary databases/processes;
persistent sessions retain their private state and evidence until the user removes it.
The core requires no cloud account, Docker or model API key. Optional framework
execution has separate dependencies.

`evaluate` executes the selected local repair module with your user permissions.
Inspect the code and use a disposable environment for contributions you do not
trust. This runner is not a sandbox or trusted hiring attestation.

## Check another application's recovery evidence — main only

The development branch adds a standalone, read-only data checker. It accepts a
client-operation witness and two complete effect snapshots, without importing
the fixture or connecting to the application. This is a bounded interface
experiment after the alpha; it is not included in `v0.1.0-alpha.1`.

Try a retained live-fixture export:

```sh
python3 recovery_check.py evidence/portable-checker-20261203/resume_worker/evidence.json
```

The report distinguishes satisfied data obligations, concrete violations and
invalid evidence (exits 0, 1 and 2). A satisfied data contract does not establish
authentication, retry HTTP behavior, complete recovery or a trusted source for
the supplied evidence. A real Procrastinate/PostgreSQL integration now runs
internally; outside-team application integration and demand remain unproven.
See the [schema, adapter obligations and limits](docs/PORTABLE_CHECKER.md).

## Recovery procedures on a real queue — main only

The optional [Procrastinate/PostgreSQL experiment](docs/PROCRASTINATE_INTEGRATION.md)
matched eight declared crash/retry outcomes. In three cases the queue reports
success while its data contract fails. A reconciliation-before-retry case
preserves one effect. These are constructed application-level failures, not
upstream bug claims. The pinned hosted run passed all four jobs.

Review the [captured outcomes](evidence/procrastinate-20261204/review.json)
without running PostgreSQL. The live experiment has optional hash-locked
dependencies; the core remains standard-library-only and the alpha stays frozen.

## What the exercise checks

1. Establish a healthy baseline.
2. Pause the worker, accept more requests, and confirm the intended backlog.
3. Apply a repair.
4. Observe whether accepted work completed before active retry probes.
5. Check new work, authentication, conflicting replays, payloads and effect counts.
6. Retry completed historical requests without creating duplicate effects.
7. Restart the process and repeat the behavioral checks.

Missing or invalid completions are not retried from the evaluator's witness:
resubmission could otherwise repair the very loss being graded.

The matrix contains three accepted repairs and ten rejected/no-repair controls.
Exit 0 from `compare` means the whole matrix matched those declared expectations;
it does not mean every repair passed.

For a submitted repair, exit 0 means accepted, exit 1 rejected, and exit 2 an
invalid run. Execution failures must not be scored as successful recovery.

## Why this is still experimental

Internal audits found real omissions in earlier evaluators, including missed
post-restart checks and a historical-replay blind spot. A first historical-replay
patch also recreated deleted work inside its own test. Frozen counterexamples
and failed attempts remain in the evidence, rather than being removed.

Historical v0.3 candidate validation: 15 tests passed; three repetitions of the
13-case native matrix matched expectations; the same 13 cases matched under
Chaos Toolkit using the SAME evaluator. Those repeated cases do not establish
independent correctness or competitor superiority.

The current storage and persistent-session revision has separate
[implementation evidence](evidence/implementation-v0.4/validation.json). Earlier
reports and frozen sources remain unchanged. The same authorship limitation applies.

The later [storage-failure gate record](evidence/storage-failure-gates/validation.json)
adds real kernel ENOSPC on a private tmpfs and scoped file/directory synchronization
errors. The latter exposed an indeterminate commit and a stored-receipt retry gap;
the fix and frozen counterexample are described in
[the storage-failure protocol](docs/STORAGE_FAILURE_GATES.md). A 503 response can
mean the write outcome is unknown. Reuse the same ID/payload instead of generating
a new operation ID. These experiments do not establish power-loss safety.

The separate [declared persistence model](docs/PERSISTENCE_MODEL.md) reconstructs
recovery from synchronized byte/name snapshots, discarding unsynchronized changes
instead of recovering from the live kernel cache. Its local record matches 42
expected workload outcomes and eight calibration controls. Both deliberately
weakened policy controls are rejected before replay can hide lost acknowledged
work. This bounded, internally authored model does not validate physical devices
or every persistence schedule.

```sh
python3 persistence_probe.py --output evidence/my-persistence.json
```

See [executed results](evidence/RESULTS.md), [the historical-replay audit](docs/HISTORY_REPLAY_AUDIT.md),
and [current status](docs/STATUS.md).

## Review or contribute

Start with [the independent review protocol](docs/REVIEW_PROTOCOL.md) and
[CONTRIBUTING.md](CONTRIBUTING.md). Useful contributions include a legitimate
alternative repair, a missed unsafe repair, a false rejection, or an unassisted
setup report. Specify the expected outcome before running the evaluator.

For all local validation commands, raw logs and three repetitions:

```sh
python3 validate.py
```

To include the optional Linux mount/compiler fault probes, with a fresh evidence
directory and the prerequisites documented in the protocol:

```sh
python3 validate.py --storage-faults
```

An outside reviewer can use [the trial handoff](docs/OUTSIDE_TRIAL.md). No outside
completion, independent endorsement, or validated hiring score is claimed.
The optional [pilot recorder](docs/PILOT_CAPTURE.md) captures an operator's selected
commands, statuses, source hashes and cleanup. Its internal scripted checks are
not outside-human trials and its output cannot certify independence.
The [recorder cleanup audit](docs/RECORDER_CLEANUP_AUDIT.md) retains two earlier
source-change resource leaks and their fixes. The current capture format is v2;
source changes and cleanup failures are invalid executions.

For existing-framework execution, follow [the Chaos Toolkit adapter instructions](docs/FRAMEWORK_COMPARISON.md).
The GitHub workflow runs on relevant Python/fault/repair/audit/workflow changes
on `main` and also supports manual dispatch. Documentation/evidence-only changes
do not trigger the push workflow. Portable-checker evidence is retained in its
job log. A hosted execution is internal CI, not an outside human review. The
[latest hosted validation](docs/HOSTED_VALIDATION_20261203.md) passed all three
jobs, including 54 tests, the portable checker and the original repair matrix;
its complete evidence is retained. The historical
[first hosted run](https://github.com/EdwinJdevops/opsim/actions/runs/45960232639)
passed 15 tests and the 13-case matrix at the initial published commit. It also
exposed HTTP error-response cleanup warnings. A subsequent cleanup patch adds
two regression tests; see [the patch record](docs/CLEANUP_PATCH.md). Hosted test
success does not establish independent correctness or adoption.

## Limits and prior art

This is bounded functional testing of a single-host HTTP/SQLite application.
It does not establish concurrent-load behavior, distributed exactly-once effects,
power-loss durability, minimum laptop RAM, full Kubernetes/cloud fidelity, or a
portable measure of engineer seniority. Historical evidence includes the recorded
environment paths and original failures; current code is at the repository root.

The project is AI-assisted. All delivered repairs and checks were authored within
the same assistant work session; independent human review remains pending.

[Chaos Toolkit](https://chaostoolkit.org/), [SREGym](https://github.com/SREGym/SREGym),
[AIOpsLab](https://github.com/microsoft/AIOpsLab), and
[Jepsen](https://github.com/jepsen-io/jepsen) provide relevant prior art. This
prototype does not claim to invent fault injection or correctness checking.

MIT licensed; see [LICENSE](LICENSE).
