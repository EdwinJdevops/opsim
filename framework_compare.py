"""Execute the same authored contract under existing Chaos Toolkit orchestration."""
import argparse
import datetime
import hashlib
import importlib.metadata
import json
from pathlib import Path
import tempfile

from chaoslib.experiment import ensure_experiment_is_valid, run_experiment
import chaos_bridge
from lab import Fixture, STRATEGIES, VALID, establish_baseline, write_json


def compare(output):
    root = Path(__file__).parent
    experiment = json.loads((root / "framework_experiment.json").read_text())
    ensure_experiment_is_valid(experiment)
    cases, invalid = [], []
    with tempfile.TemporaryDirectory(prefix="opsim-chaos-") as temp:
        for strategy in STRATEGIES:
            work = Path(temp) / strategy
            work.mkdir()
            fixture = Fixture(work)
            chaos_bridge.state = {"fixture": fixture, "strategy": strategy, "injected": False}
            try:
                establish_baseline(fixture)
                journal = run_experiment(experiment)
                post = journal.get("steady_states", {}).get("after", {})
                report = chaos_bridge.state.get("report")
                if report is None or "steady_state_met" not in post:
                    raise RuntimeError("missing completed recovery evaluation")
                verdict = post["steady_state_met"]
                if not isinstance(verdict, bool):
                    raise RuntimeError("framework returned a non-boolean verdict")
                cases.append({"strategy": strategy, "framework_contract_pass": verdict,
                              "expected_pass": strategy in VALID, "report": report, "journal": journal})
            except Exception as error:
                invalid.append({"strategy": strategy, "status": "invalid_run", "error": type(error).__name__ + ": " + str(error)})
            finally:
                fixture.stop()
                chaos_bridge.state = {}
    result = {"created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "comparison_scope": "orchestrator portability using the same authored evaluator; not independent grading or performance comparison",
              "versions": {p: importlib.metadata.version(p) for p in ("chaostoolkit", "chaostoolkit-lib")},
              "source_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                for name in ("lab.py", "framework_compare.py", "chaos_bridge.py", "framework_experiment.json")},
              "cases": cases, "invalid_runs": invalid,
              "matrix_as_expected": not invalid and len(cases) == len(STRATEGIES) and
                  all(c["framework_contract_pass"] == c["expected_pass"] for c in cases)}
    write_json(output, result)
    print(json.dumps({"matrix_as_expected": result["matrix_as_expected"], "cases": len(cases), "invalid_runs": invalid}, indent=2))
    return 0 if result["matrix_as_expected"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(compare(args.output.resolve()))
