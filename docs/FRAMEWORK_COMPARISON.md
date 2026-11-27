# Existing-framework execution

## Scope

We installed and executed Chaos Toolkit 1.21.4 with chaostoolkit-lib 1.45.1.
The fully resolved Python dependencies are in `requirements-chaos.lock`.

`framework_experiment.json` declares a real Chaos Toolkit experiment. The
framework executes a precondition probe, fault action, repair action,
postcondition probe, and cleanup rollback. Python providers in `chaos_bridge.py`
perform the fixture-specific operations and checks. Preparation establishes the
healthy fixture before the framework's precondition probe.

The native harness and framework integration use the SAME authored evaluator
and fixture. This tests portability/orchestration, not the relative strength of
independently designed evaluators, cost, performance, authoring time, or product quality.

## Reproduce

The core experiment has no third-party runtime dependencies. The optional
framework comparison requires dependency installation and Python 3.12 or later:

```sh
python3 -m venv .venv-chaos
.venv-chaos/bin/python -m pip install -r requirements-chaos.lock
.venv-chaos/bin/python framework_compare.py --output evidence/reviewer-chaos.json
```

These commands use POSIX executable paths; they were tested on Linux. A Windows
user can run them inside WSL. Native Windows behavior is unverified.

Expected negative controls cause Chaos Toolkit to log a deviated steady-state
hypothesis. That is an expected rejection. The comparison exits 0 only when all
thirteen verdicts match expectations and no run is invalid.

## Observed result and implication

See `evidence/chaostoolkit-run.json` for the full journal for every case and
`evidence/validation.json` for the direct verdict comparison.

All thirteen authored cases ran successfully through the existing framework and
matched the native harness verdicts: three valid repairs accepted, ten
negative controls rejected. No claim of superior detection is supported.

This experiment supplies no technical reason to replace the framework's
orchestration. The next artifact should be a portable incident/evaluator pack
with a small local runner and an existing-framework adapter. A separate broad
runtime should require a concrete capability or usability gap demonstrated by users.

## Verified integration references

- [Chaos Toolkit experiment specification](https://chaostoolkit.org/reference/api/experiment/)
- [Run and steady-state/rollback strategies](https://chaostoolkit.org/reference/usage/run/)
- [Inspected library implementation](https://github.com/chaostoolkit/chaostoolkit-lib/blob/master/chaoslib/experiment.py)
  Git blob SHA observed: `94e7b71e2f8505b02eca6e11ed9e3e9e711875c7`.
- [Inspected project metadata](https://github.com/chaostoolkit/chaostoolkit/blob/master/pyproject.toml)
  Git blob SHA observed: `38de40da814b895d60436c0e4fc32ace23367be8`.

The blob SHAs identify the inspected GitHub file contents, not a repository
commit or a claim that the installed wheels are byte-identical to those files.
