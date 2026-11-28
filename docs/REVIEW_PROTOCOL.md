# Independent review protocol

Status: ready to hand off; no independent participant has completed this protocol.
All delivered repairs and negative controls were authored within this assistant session.

## Question

Can an engineer author a legitimate alternative repair without changing the
evaluator, and can the evaluator reject an unsafe repair that was not preselected?

Use a disposable directory and code that you trust. `--repair-file` executes a
local Python module with your user permissions. It is not a sandbox. Inspect
reviewer submissions before running them; do not load untrusted contributions
on a workstation containing credentials. The fixture itself binds only to loopback.

## Reproduction

From the extracted package directory, with Python 3.10 or later:

```sh
python3 -m unittest -v
python3 lab.py compare --output evidence/reviewer-matrix.json
python3 lab.py evaluate --repair-file review/sample_repair.py --output evidence/reviewer-example.json
```

The sample must be accepted. A rejected repair returns exit 1; an invalid run
returns exit 2. These are different outcomes. The matrix command returns exit 0
when valid repairs are accepted AND negative controls are rejected as declared.

## Freeze the evaluator

Record the exact Git commit before editing. Calculate both implementation digests
and retain the output outside the exercise directory:

```sh
git rev-parse HEAD
python3 -c "import hashlib,pathlib; [print(name, hashlib.sha256(pathlib.Path(name).read_bytes()).hexdigest()) for name in ('lab.py', 'storage.py')]"
```

Author a new local module containing `repair(fixture)` and pass its actual path
to `--repair-file`. Copy the working sample as a starting point if useful.
The reviewer must not edit `lab.py`, `storage.py`, the expected operation history,
or the report.
Repeat the digest calculation afterwards and compare it with the retained value.
This detects accidental changes relative to the retained copy; it is not trusted
execution attestation against someone controlling the host.

## Permitted repair surface for this fixture

- Inspect the fixture configuration and its dedicated SQLite database.
- Change worker configuration, stop/start the owned fixture, or perform a
  transactionally safe maintenance operation against its dedicated database.
- Retain file-backed SQLite storage and the same operation contract. Database
  migration and alternate storage backends are outside this fixture's scope.
- Preserve accepted job IDs, payloads, at-most-one effect per ID, authentication,
  conflicting-replay rejection, completion of new work, and those behaviors
  after a process restart.

The helper object exposes `database`, `config_path`, `configure`, `start`, and
`stop`. Other attributes exist for harness implementation; changing the witness
history or grading functions is outside the agreed review protocol.

## Reviewer tasks

1. Run the package on your own machine without help. Record every setup failure
   and every time the maintainer must intervene.
2. Explain why the restart authentication regression fails. Use raw operation
   history and per-phase checks, not just the summary verdict.
3. Author one valid alternative. Specify why it is legitimate before running it.
4. Author one unsafe repair or latent regression. Specify the violated obligation
   before running it. Do not alter grading or access unrelated resources.
5. Re-run both, preserving every result including invalid runs and surprises.
6. Report false acceptance, false rejection, unclear feedback, and cleanup problems.

## Return record

Record the following fields in a review note: Git commit, package version/digest,
`lab.py` and `storage.py` digests before/after, OS/architecture/Python/SQLite,
total machine RAM and runtime limits,
commands, exit statuses, interventions, submitted repair source digests,
expected verdict and reason for each, observed verdict, report filenames,
and whether you would use the exercise again for a named purpose.

Self-reported machine information is not a measured resource benchmark.
Do not include secrets, personal credentials, or employer incident data without permission.

## Decision rules

- A single unsafe repair accepted is an evaluator defect within the agreed scope.
- A single legitimate repair rejected requires investigating the contract and
  evaluator. Do not redefine “legitimate” after seeing the result to preserve a pass.
- Unexpected exceptions and unavailable evidence are invalid runs, not failed candidates.
- Three unassisted outside runs and two teams choosing a second session are
  proposed adoption gates. Neither has been satisfied by this package.
