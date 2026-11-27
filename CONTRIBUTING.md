# Contributing

The immediate review question is whether the declared recovery requirements
accept legitimate alternatives and reject unsafe repairs without inspecting the
repair's identity. New platforms or a large curriculum are outside this phase.

## Useful reports

- A legitimate repair rejected by the evaluator.
- An unsafe repair accepted by the evaluator.
- A setup or cleanup failure on a clearly identified environment.
- An application-specific check that catches an additional failure mechanism.

For a repair challenge, retain the evaluator digest before and after, state the
expected verdict before running it, and include the repair source, commands,
exit status and raw report. See docs/REVIEW_PROTOCOL.md for the full protocol.

Keep the original failure and add a regression check when proposing a fix.
Distinguish an invalid environment/run from an unresolved incident. Do not remove
failed attempts to improve reported success rates or redefine legitimate behavior
after observing a result.

## Validation

```sh
python3 -m unittest -v
python3 lab.py compare --output evidence/my-run.json
```

Use `python3 validate.py` for the full recorded local sequence. Optional
Chaos Toolkit validation is documented in docs/FRAMEWORK_COMPARISON.md.

## Trust and disclosure

Repair modules execute with the caller's user permissions; they are not isolated.
Never include production credentials, private customer data or employer incident
details without permission. Declare relevant AI assistance and maintainer help.
Automated tests alone do not constitute independent human review.

A proposed lab must document its mechanism, resource and privilege requirements,
fidelity limits, expected recovery obligations, cleanup and negative controls.
Do not attach unsupported seniority labels, novelty claims or performance numbers.

## Evidence

Do not overwrite historical reports with a new run. Use a new output filename.
Leave public source snapshots and their original hashes available for reproducing
findings. A checksum identifies bytes; it does not prove trusted execution.
