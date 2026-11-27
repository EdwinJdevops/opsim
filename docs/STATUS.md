# Status snapshot

Updated: 2026-11-27. Version: experimental v0.3 candidate with a cleanup patch.

## Implemented

- A standard-library Python CLI and synthetic local HTTP/SQLite worker exercise.
- Explicit healthy baseline, fault confirmation and recovery evaluation.
- Three accepted repairs and ten negative/no-repair controls.
- Historical retry, authentication, integrity and process-restart checks.
- A Chaos Toolkit adapter using the same evaluator.
- Frozen counterexamples, failed attempts, raw reports and review protocol.

## Recorded validation

15 unit/integration tests passed; 39 native case executions over three repeated
13-case matrices matched expectations; 13 framework cases matched with the same
evaluator. These are recorded internal results, not independent coverage or an
assertion that a GitHub workflow has run.

The original candidate archive remains unchanged, with SHA-256
ad974f171f2ee23a9f8da896bc2def77ece36e435b22c1fb8211345cd9036a57.
Its evaluator is preserved at initial published commit
`13ab7dce8d2813f8ae243cf63132779b9e130096`.

The first GitHub run at that commit passed 15 tests and the 13-case matrix on
Python 3.14.4. It also emitted HTTP error-response cleanup warnings. Current
source closes those responses explicitly and includes two regression tests.
See [the cleanup patch record](CLEANUP_PATCH.md) for the changed digest and results.
The earlier raw evidence describes the original candidate, not the patched source.

## Outside validation

The later [SQLite storage experiment](SQLITE_STORAGE.md) exercises actual POSIX
process kills after HTTP acknowledgement, inside the worker transaction and after
commit, plus an unsafe split-commit control. Three local repetitions matched all
four expected outcomes. The evaluator source remains unchanged from the cleanup
patch. Host/power failures, contention and explicit cross-runtime storage policy
remain unvalidated; see [the remaining gates](ENGINEERING_GATES.md).

Independent review, unassisted runs, repeat team use and hiring validity remain
pending. A review request has been sent; no independent result or endorsement is
claimed. Outreach correspondence is separate from this source repository.

The original v0.2 package remains frozen. No production usage, minimum hardware
requirement or competitor superiority is claimed.

## Purpose of this repository

Make the current source and evidence inspectable at a stable commit, allow
specific review reports and repair submissions, and support reproducible runs.
Creating a repository does not satisfy any external validation gate by itself.
