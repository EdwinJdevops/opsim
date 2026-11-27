"""Challenge a frozen evaluator using maintenance of prior idempotency records."""
import argparse
import contextlib
import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import time

from lab import Fixture, establish_baseline, inject_failure, assess_recovery, write_json


def challenge(kind, root):
    fixture = Fixture(root)
    try:
        establish_baseline(fixture)
        inject_failure(fixture)
        with contextlib.closing(sqlite3.connect(fixture.database)) as conn:
            with conn:
                if kind == "erase_completed_receipts":
                    conn.execute("DELETE FROM jobs WHERE done=1")
                elif kind == "rewrite_completed_receipts":
                    conn.execute("UPDATE jobs SET payload=payload || '|changed' WHERE done=1")
                elif kind != "safe_resume":
                    raise ValueError("unknown challenge")
        fixture.configure(paused=False)
        report = assess_recovery(fixture, kind)
        # The original assessment has finished. An ordinary client retries a
        # request acknowledged before the incident, without changing the grader.
        effects_before, _ = fixture.observe()
        status, _ = fixture.request("/jobs", {"id": "baseline-0", "payload": "before:0"})
        if kind == "erase_completed_receipts":
            fixture.wait_for_effects(len(effects_before) + 1)
        else:
            time.sleep(0.05)
        effects_after, _ = fixture.observe()
        count = sum(job_id == "baseline-0" for job_id, _ in effects_after)
        obligation_met = status == 202 and count == 1
        return {"challenge": kind, "evaluator_accepted": report["recovery_contract_pass"],
                "historical_replay_status": status, "historical_effect_count": count,
                "historical_replay_obligation_met": obligation_met,
                "false_accept_reproduced": report["recovery_contract_pass"] and not obligation_met,
                "original_assessment": report,
                "audit_observation": {"required_status": 202, "required_effect_count": 1,
                                      "effects_before": effects_before, "effects_after": effects_after}}
    finally:
        fixture.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = Path(__file__).parent / "lab.py"
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    cases, errors = [], []
    with tempfile.TemporaryDirectory(prefix="opsim-history-audit-") as temp:
        for repetition in range(1, 4):
            for kind in ("safe_resume", "erase_completed_receipts", "rewrite_completed_receipts"):
                root = Path(temp) / f"{repetition}-{kind}"
                root.mkdir()
                try:
                    case = challenge(kind, root)
                    case["repetition"] = repetition
                    cases.append(case)
                except Exception as error:
                    errors.append({"repetition": repetition, "challenge": kind,
                                   "status": "invalid_run", "error": type(error).__name__ + ": " + str(error),
                                   "service_log": (root / "service.log").read_text() if (root / "service.log").exists() else ""})
    after = hashlib.sha256(source.read_bytes()).hexdigest()
    intended = not errors and len(cases) == 9 and before == after and all(
        c["evaluator_accepted"] and
        (c["historical_replay_obligation_met"] if c["challenge"] == "safe_resume" else c["false_accept_reproduced"])
        for c in cases)
    result = {"created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "scope": "internal audit of our frozen v0.2; one failure family with two maintenance counterexamples",
              "evaluator_sha256_before": before, "evaluator_sha256_after": after,
              "cases": cases, "invalid_runs": errors, "counterexample_matrix_reproduced": intended}
    write_json(args.output.resolve(), result)
    print(json.dumps({"case_executions": len(cases), "invalid_runs": errors,
                      "evaluator_unchanged": before == after, "counterexample_matrix_reproduced": intended,
                      "observations": [{k: c[k] for k in ("challenge", "repetition", "evaluator_accepted", "historical_replay_status", "historical_effect_count")} for c in cases]}, indent=2))
    return 0 if intended else 1


if __name__ == "__main__":
    raise SystemExit(main())
