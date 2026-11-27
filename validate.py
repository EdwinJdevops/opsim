"""Retain validation outputs, including expected rejections and invalid runs."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from lab import STRATEGIES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chaos-python", type=Path)
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--storage-faults", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    evidence = (args.evidence_dir.absolute() if args.evidence_dir else
                root / "evidence" / ("validation-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")))
    evidence.mkdir(parents=True, exist_ok=False)
    commands = [(0, [sys.executable, "-m", "unittest", "-v"]),
                (0, [sys.executable, "storage_probe.py", "--output", str(evidence / "storage-probe.json")]),
                (0, [sys.executable, "audit_v01.py"])]
    if args.storage_faults:
        commands.extend((0, [sys.executable, script, "--output", str(evidence / report)])
                        for script, report in (("filesystem_probe.py", "filesystem-enospc.json"),
                                               ("sync_fault_probe.py", "sync-eio.json")))
    for repetition in range(1, 4):
        commands.append((0, [sys.executable, "lab.py", "compare", "--output", str(evidence / f"run-{repetition:02d}.json")]))
    for name, expected in (("sample", 0), ("unsafe", 1), ("raising", 2)):
        commands.append((expected, [sys.executable, "lab.py", "evaluate", "--repair-file",
                                   f"review/{name}_repair.py", "--output", str(evidence / f"{name}-repair.json")]))
    if args.chaos_python:
        # Preserve the venv launcher path; resolving its symlink loses venv identity.
        commands.append((0, [str(args.chaos_python.absolute()), "framework_compare.py", "--output", str(evidence / "chaostoolkit-run.json")]))
    outcomes = []
    for expected, command in commands:
        try:
            run = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=90)
            record = {"command": command, "expected_exit": expected, "actual_exit": run.returncode,
                      "matched": run.returncode == expected, "stdout": run.stdout, "stderr": run.stderr}
        except subprocess.TimeoutExpired as error:
            record = {"command": command, "expected_exit": expected, "actual_exit": None,
                      "matched": False, "error": type(error).__name__}
        outcomes.append(record)
        print("PASS " if record["matched"] else "FAIL ", " ".join(command), flush=True)
    native = []
    for repetition in range(1, 4):
        path = evidence / f"run-{repetition:02d}.json"
        native.append(json.loads(path.read_text()) if path.exists() else {})
    stable = all(r.get("matrix_as_expected") is True and len(r.get("cases", [])) == len(STRATEGIES) and not r.get("invalid_runs") for r in native)
    framework_match = None
    if args.chaos_python:
        path = evidence / "chaostoolkit-run.json"
        framework = json.loads(path.read_text()) if path.exists() else {}
        direct = {c["strategy"]: c["recovery_contract_pass"] for c in native[0].get("cases", [])}
        adapted = {c["strategy"]: c["framework_contract_pass"] for c in framework.get("cases", [])}
        framework_match = framework.get("matrix_as_expected") is True and direct == adapted and len(direct) == len(STRATEGIES)
    result = {"created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "python": platform.python_version(), "system": platform.system(), "architecture": platform.machine(),
              "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.glob("*.py")},
              "commands": outcomes, "native_matrix_executions": 3, "native_case_executions": sum(len(r.get("cases", [])) for r in native),
              "storage_faults_requested": args.storage_faults, "power_loss_tested": False,
              "native_matrices_as_expected": stable, "framework_verdicts_match_native": framework_match,
              "all_checks_passed": all(o["matched"] for o in outcomes) and stable and framework_match is not False}
    (evidence / "validation.json").write_text(json.dumps(result, indent=2) + "\n")
    print("all_checks_passed=" + str(result["all_checks_passed"]))
    return 0 if result["all_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
