# Status snapshot

Date: 2026-11-25. Version: experimental v0.3 candidate.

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

The implementation `lab.py` is unchanged from the verified v0.3 candidate archive,
whose SHA-256 is ad974f171f2ee23a9f8da896bc2def77ece36e435b22c1fb8211345cd9036a57.
Repository-facing documentation and the manual workflow were added separately.

## Outside validation

Independent review, unassisted runs, repeat team use and hiring validity remain
pending. A review request has been sent; no independent result or endorsement is
claimed. Outreach correspondence is separate from this source repository.

The original v0.2 package remains frozen. No production usage, minimum hardware
requirement or competitor superiority is claimed.

## Purpose of this repository

Make the current source and evidence inspectable at a stable commit, allow
specific review reports and repair submissions, and support reproducible runs.
Creating a repository does not satisfy any external validation gate by itself.
