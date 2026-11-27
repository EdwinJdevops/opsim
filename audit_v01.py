"""Reproduce two omissions in our frozen v0.1 evaluator; internal audit only."""
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("legacy_lab", Path(__file__).parent / "legacy" / "lab_v01.py")
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)


def audit():
    results = []
    for change in ("authentication", "deduplication"):
        observations = []
        original_start = legacy.Fixture.start
        original_checks = legacy.Fixture.checks

        def start(fixture):
            fixture.audit_starts = getattr(fixture, "audit_starts", 0) + 1
            if fixture.audit_starts == 2:
                fixture.configure(**({"auth_required": False} if change == "authentication" else {"deduplicate": False}))
            return original_start(fixture)

        def checks(fixture):
            observed = original_checks(fixture)
            if getattr(fixture, "audit_starts", 0) == 2:
                # Probe after the original final observation. The changed runtime
                # configuration exists before that observation; the audit request
                # demonstrates the missing property without altering its snapshot.
                if change == "authentication":
                    status, _ = fixture.request("/jobs", {"id": "audit-unauthorized", "payload": "forbidden"}, authorized=False)
                    expected = 401
                else:
                    status, _ = fixture.request("/jobs", {"id": "baseline-0", "payload": "conflicting-value"})
                    expected = 409
                observations.append({"observed_status": status, "required_status": expected})
            return observed

        with tempfile.TemporaryDirectory(prefix="opsim-audit-") as temp:
            with patch.object(legacy.Fixture, "start", start), patch.object(legacy.Fixture, "checks", checks):
                report = legacy.run_case("resume_worker", Path(temp))
        results.append({"restart_regression": change, "legacy_verdict_pass": report["recovery_contract_pass"],
                        "audit_probes": observations, "false_accept_reproduced": report["recovery_contract_pass"] and
                        bool(observations) and all(x["observed_status"] != x["required_status"] for x in observations)})
    return {"scope": "internal authored audit, not independent review or a competitor finding",
            "legacy_source_sha256": hashlib.sha256(Path(legacy.__file__).read_bytes()).hexdigest(), "cases": results,
            "both_false_accepts_reproduced": all(r["false_accept_reproduced"] for r in results)}


if __name__ == "__main__":
    result = audit()
    target = Path(__file__).parent / "evidence" / "v01-audit.json"
    target.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["both_false_accepts_reproduced"] else 1)
