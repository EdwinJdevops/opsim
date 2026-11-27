# Persistent operator workflow: queue-backlog/v1

Status: implemented experimental workflow, awaiting an unassisted outside trial.
This is one deliberately small exercise. There is no production Kubernetes or
cloud twin, assessment credential, agent sandbox or scenario catalog here.

## Runtime and state

Use Linux with `/proc` and working `os.pidfd_open` / `signal.pidfd_send_signal`
APIs. The current development profile is Python 3.12+; exact executed versions
belong to their run records, not a claim that every later version is supported.
The commands must run under the same user, kernel boot and PID namespace.
Ephemeral execution containers that replace their namespace between commands
cannot manage an earlier namespace's session.

State defaults to `$XDG_STATE_HOME/opsim`, or `~/.local/state/opsim`. An optional
global `--state-dir` selects a dedicated root. It must be owned by the caller,
private (0700) and not a symlink. Each deployment has a generated ID and private
subdirectory. The loopback HTTP fixture has no cloud credentials or external
service dependency. This is trusted-local operation; state hashes do not protect
against a user who controls the host and evaluator.

## Run a complete session

From the repository root in a Linux shell:

```sh
SESSION=$(python3 opsim.py deploy queue-backlog | python3 -c 'import json,sys; print(json.load(sys.stdin)["session"])')
python3 opsim.py inspect "$SESSION"
python3 opsim.py configure "$SESSION" --paused false
python3 opsim.py verify "$SESSION"
python3 opsim.py debrief "$SESSION"
python3 opsim.py destroy "$SESSION"
```

The deployment establishes a healthy baseline, confirms a paused-worker backlog,
then returns. Its service remains running after the launcher command exits.
`inspect` gives the operator the URL, database/config/log paths, pending count,
worker diagnostics and prior verification attempts. `restart` restarts the owned
service without changing its repair configuration. `configure --paused false` is
the simplest legitimate repair aid for this fixture. It is not a general production
remediation engine. The operator may inspect and repair the dedicated database or
configuration with their own trusted tools within the existing contract.

## Verification and evidence

`verify` returns exit 0 for accepted, 1 for rejected, and 2 for invalid execution.
Each result goes into a new `verify-NNN.json` with its source digests and timestamp.
The manifest retains the report's digest. An invalid run is never an engineer's
failed score. `debrief` names the violated obligations from the latest report,
shows the scenario cause and explains the repair/architecture tradeoffs. Its
timestamp identifies the verification it describes; later application edits do
not make an old report current again.

The original accepted-operation witness is kept separately from the application
database. It must remain unchanged. A second issued-operation record preserves
acknowledged active probes across attempts, so repeated verification remains
meaningful. Before replaying historical work, the evaluator checks that accepted
completions already exist and are valid. It does not reinsert missing original
jobs to make a repair pass. Active probes still mutate the fixture; this is a
controlled exercise, not read-only production inspection.

Changing the code revision, corrupting a witness, or detecting an interrupted
verification makes the attempt invalid. Retain that evidence, destroy the owned
service and deploy a new session. Reports and issued-operation records are
atomically replaced with fsync calls; actual host-power-loss behavior is untested.
If the state filesystem itself cannot accept writes, a report may not be
persistable and the command reports an invalid run on stdout.

## Process ownership and cleanup

The session manifest records the service PID, kernel boot ID, PID namespace,
process start ticks and exact command line. The launcher waits for exec identity
before recording it. A pipe gate prevents the service from starting before that
record has been saved; premature launcher exit closes the gate and the child exits.

Signals are sent through pidfds after identity checks. A saved PID alone is not
authority to terminate a process. A reused PID, changed namespace or mismatched
command is refused. A per-session advisory lock prevents concurrent CLI operations.
These are safeguards for accidental stale state, not a security boundary against
a malicious same-user process.

`destroy` is idempotent and stops only the recorded owned service. It deliberately
retains session files and reports. It does not recursively delete a supplied path.
There is currently no automatic evidence-retention quota or garbage collector;
remove retained session directories only when their evidence is no longer needed.

## Executed checks and remaining gate

The test suite exercises separate CLI processes within a stable Linux namespace,
repeat verification, rejection before repair and acceptance afterwards, loss of
original work without self-healing, stale-identity refusal, concurrent-command
refusal, interrupted verification, witness/revision mismatch and startup-gate EOF.

Initial lifecycle development failed when execution-tool commands used different
PID namespaces and when process identity was captured too early during startup.
The refused cleanup did not signal an unrelated process. The first launcher source
and command output remain in `audit/operator-attempt-01.py` and
`evidence/operator-attempt-01.json`. Another attempted launcher used
`posix_spawn(..., setsid=True)`, which this Python build rejected with
`NotImplementedError`; the delivered launcher uses `fork` / `setsid` / `execve`
and waits for the exact child command. Later reports describe their own revision.

All of this is internal evidence. Issue #4 still requires an outside engineer to
complete the workflow without maintainer intervention; independent review of
the evaluator and the process-ownership logic is pending.
