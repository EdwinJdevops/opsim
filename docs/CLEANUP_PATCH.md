# HTTP error-response cleanup patch

Date: 2026-11-27.

## Observation

[Hosted run 45960232639](https://github.com/EdwinJdevops/opsim/actions/runs/45960232639)
tested initial commit `13ab7dce8d2813f8ae243cf63132779b9e130096` on Python 3.14.4.
All 15 tests and the declared 13-case matrix passed. The logs also reported
implicit cleanup of HTTPError response bodies for 401 and 409 responses.
This is a resource-lifecycle defect; no measured descriptor leak or grading
error is claimed from the warnings alone.

## Change

`Fixture.request` now manages HTTPError as a context manager, so the response is
closed whether JSON parsing succeeds or raises. Two regression tests exercise
those paths and check that the underlying body is closed. They do not change
the recovery contract, repair strategies, operation witness or expected matrix.

The original candidate and initial published commit remain unchanged.
Current `lab.py` SHA-256:
`ced0608f917ff4e7656d930b2d3b0ed61d4905fffee6c1991590913bf0e9351b`.
The earlier raw reports describe the earlier evaluator digest.

## Executed local validation

Environment: Python 3.12.14, Linux.

```sh
python3 -m unittest -v
python3 lab.py compare --output evidence/cleanup-fix-matrix.json
```

17 tests passed. All 13 repair outcomes matched the declared matrix: three
accepted repairs and ten rejected/no-repair controls. The new raw matrix is
[preserved here](../evidence/cleanup-fix-matrix.json).

These are internal results. The initial hosted run above predates this patch;
its success must not be cited as validation of the patched revision. A later
hosted run must identify its own commit. Independent review remains pending.
