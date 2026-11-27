#!/usr/bin/env python3
"""Test-only, path-scoped fsync/fdatasync EIO injection; not power-loss testing."""
import argparse
import contextlib
import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from lab import Fixture, assess_recovery, establish_baseline, inject_failure, write_json
from filesystem_probe import observation


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SyncFaultFixture(Fixture):
    def __init__(self, root, environment, service_script=None):
        super().__init__(root)
        self.fault_environment = environment
        self.service_script = service_script

    def start(self):
        original = subprocess.Popen

        def spawn(*args, **kwargs):
            if self.service_script is not None:
                command = list(args[0])
                command[1] = str(self.service_script)
                args = (command, *args[1:])
            kwargs["env"] = {**kwargs.get("env", {}), **self.fault_environment}
            return original(*args, **kwargs)

        with patch("lab.subprocess.Popen", side_effect=spawn):
            return super().start()


def directory_experiment(root, library, service_script=None):
    metadata = root / "metadata"
    database = root / "database"
    metadata.mkdir()
    database.mkdir()
    armed = metadata / "armed"
    audit = metadata / "sync-errors.log"
    environment = {"LD_PRELOAD": str(library), "OPSIM_SYNC_ROOT": str(database.resolve()),
                   "OPSIM_SYNC_ARMED": str(armed), "OPSIM_SYNC_AUDIT": str(audit),
                   "OPSIM_SYNC_MODE": "directory"}
    fixture = SyncFaultFixture(metadata, environment, service_script)
    fixture.database = database / "queue.sqlite"
    report = {}
    service_root = service_script.parent if service_script else Path(__file__).parent
    report["service_source_sha256"] = {name: digest(service_root / name) for name in ("lab.py", "storage.py")}
    job = {"id": "uncertain-commit", "payload": "may already be committed"}
    try:
        establish_baseline(fixture)
        inject_failure(fixture)
        before = observation(fixture)
        armed.touch()
        status, body = fixture.request("/jobs", job)
        after = observation(fixture)
        report.update({"before_injection": before, "request_during_injection": {"http_status": status, "body": body},
                       "after_indeterminate_response": after})
        retry_status, retry_body = fixture.request("/jobs", job)
        report["retry_while_sync_fault_remains_armed"] = {"http_status": retry_status, "body": retry_body}
        armed.unlink()
        # The client resolves the indeterminate response with the SAME id and
        # payload before treating it as acknowledged work in the witness.
        fixture.submit(job["id"], job["payload"])
        conflict, _ = fixture.request("/jobs", {"id": job["id"], "payload": "different payload"})
        fixture.configure(paused=False)
        fixture.wait_for_effects(len(fixture.expected), budget=3)
        report["recovery_verification"] = assess_recovery(fixture, "indeterminate-directory-sync")
        final = observation(fixture)
        report["after_retry_recovery_and_restart"] = final
        events = audit.read_text() if audit.exists() else ""
        report["injection_events"] = events
        original_rows = {row[0]: row for row in before["jobs"]}
        observed_original = {row[0]: row for row in after["jobs"] if row[0] in original_rows}
        report["checks"] = {
            "directory_sync_error_was_injected": bool(events) and all(
                "path=" + str(database) + " errno=EIO" in line for line in events.splitlines()),
            "response_is_indeterminate_not_acknowledged": status == 503 and body.get("outcome") == "indeterminate" and
                body.get("storage_error", {}).get("sqlite_name") == "SQLITE_IOERR_DIR_FSYNC",
            "unacknowledged_job_can_already_exist": [job["id"], job["payload"], 0] in after["jobs"],
            "retry_remains_indeterminate_while_directory_sync_fails": retry_status == 503 and
                retry_body.get("outcome") == "indeterminate" and retry_body.get("storage_error", {}).get("os_errno") == errno.EIO,
            "prior_accepted_work_preserved": original_rows == observed_original and before["effects"] == after["effects"],
            "conflicting_retry_rejected": conflict == 409,
            "one_effect_after_same_id_retry_and_restart": sum(row[0] == job["id"] for row in final["effects"]) == 1,
            "full_recovery_contract_passes": report["recovery_verification"]["recovery_contract_pass"],
        }
        report["status"] = "executed"
        report["passed"] = all(report["checks"].values())
    except Exception as error:
        report.update({"status": "invalid_run", "passed": False,
                       "error": type(error).__name__ + ": " + str(error)})
    finally:
        armed.unlink(missing_ok=True)
        fixture.stop()
        report["operation_history"] = fixture.history
        report["service_log"] = (metadata / "service.log").read_text() if (metadata / "service.log").exists() else ""
    return report


def experiment(root, library):
    metadata = root / "metadata"
    database = root / "database"
    metadata.mkdir()
    database.mkdir()
    armed = metadata / "armed"
    audit = metadata / "sync-errors.log"
    environment = {"LD_PRELOAD": str(library), "OPSIM_SYNC_ROOT": str(database.resolve()),
                   "OPSIM_SYNC_ARMED": str(armed), "OPSIM_SYNC_AUDIT": str(audit)}
    fixture = SyncFaultFixture(metadata, environment)
    fixture.database = database / "queue.sqlite"
    report = {}
    try:
        establish_baseline(fixture)
        inject_failure(fixture)
        before = observation(fixture)
        report["before_injection"] = before
        armed.touch()
        # Both calls must still succeed outside the scoped database directory,
        # even while the same preloaded library is armed in this child.
        control = subprocess.run(
            [sys.executable, "-c",
             "import os,sys; f=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT,0o600); os.write(f,b'control'); os.fsync(f); os.fdatasync(f); os.close(f)",
             str(metadata / "outside-scope-control")],
            env={"PATH": os.defpath, **environment}, capture_output=True, text=True, timeout=5)
        report["outside_scope_control"] = {"exit_code": control.returncode, "stderr": control.stderr,
                                            "events_before_database_write": audit.read_text() if audit.exists() else ""}
        status, body = fixture.request("/jobs", {"id": "not-acknowledged-on-sync-error", "payload": "not accepted"})
        report["request_during_injection"] = {"http_status": status, "body": body}
        report["after_failed_acceptance"] = observation(fixture)
        fixture.configure(paused=False)
        deadline = time.monotonic() + 5
        while True:
            health_status, health = fixture.request("/health")
            if health["worker"]["state"] == "blocked":
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("worker did not report synchronization failure")
            time.sleep(0.05)
        report["worker_during_injection"] = {"http_status": health_status, "body": health}
        report["before_disarm"] = observation(fixture)
        armed.unlink()
        fixture.wait_for_effects(len(fixture.expected), budget=3)
        recovered, detail = fixture.checks()
        report["after_disarm"] = {"checks": recovered, "observation": detail}
        report["recovery_verification"] = assess_recovery(fixture, "injected-sync-eio")
        events = audit.read_text() if audit.exists() else ""
        report["injection_events"] = events
        report["checks"] = {
            "outside_scope_sync_succeeds": control.returncode == 0 and
                report["outside_scope_control"]["events_before_database_write"] == "",
            "scoped_sync_error_was_injected": bool(events) and all(
                "path=" + str(database) + "/" in line and "errno=EIO" in line for line in events.splitlines()),
            "failed_write_never_acknowledged": status == 503 and
                body.get("outcome") == "indeterminate" and
                body.get("storage_error", {}).get("sqlite_name", "").startswith("SQLITE_IOERR"),
            "failed_acceptance_preserved_prior_state": report["after_failed_acceptance"] == before,
            "worker_failure_visible_with_live_process": health_status == 200 and health["process_alive"] and
                health["worker"]["state"] == "blocked",
            "worker_failure_preserved_prior_state": report["before_disarm"] == before,
            "accepted_work_recovers_after_disarm": all(recovered.values()),
            "full_recovery_contract_passes": report["recovery_verification"]["recovery_contract_pass"],
        }
        report["status"] = "executed"
        report["passed"] = all(report["checks"].values())
    except Exception as error:
        report.update({"status": "invalid_run", "passed": False,
                       "error": type(error).__name__ + ": " + str(error)})
    finally:
        armed.unlink(missing_ok=True)
        fixture.stop()
        report["operation_history"] = fixture.history
        report["service_log"] = (metadata / "service.log").read_text() if (metadata / "service.log").exists() else ""
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists():
        parser.error("output already exists; retain it and choose a new report filename")
    source = Path(__file__).with_name("faults") / "sync_eio.c"
    report = {"schema": "opsim-sync-eio/v1", "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "scope": "Linux dynamic-library interposition returning EIO at scoped sync calls; not a physical-device or power-loss test",
              "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                              "system": platform.system(), "architecture": platform.machine()},
              "source_sha256": {name: digest(Path(__file__).with_name(name))
                                for name in ("lab.py", "storage.py", "filesystem_probe.py", "sync_fault_probe.py")},
              "interposer_source_sha256": digest(source)}
    try:
        if sys.platform != "linux":
            raise RuntimeError("this probe requires Linux dynamic linking and /proc")
        with tempfile.TemporaryDirectory(prefix="opsim-sync-eio-") as temp:
            root = Path(temp)
            library = root / "sync_eio.so"
            command = ["cc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread",
                       str(source), "-ldl", "-o", str(library)]
            build = subprocess.run(command, capture_output=True, text=True, timeout=30)
            report["build"] = {"command": command, "exit_code": build.returncode,
                               "stdout": build.stdout, "stderr": build.stderr,
                               "compiler": subprocess.run(["cc", "--version"], capture_output=True, text=True, timeout=5).stdout}
            if build.returncode:
                raise RuntimeError("interposer compilation failed")
            report["interposer_binary_sha256"] = digest(library)
            cases = []
            for name, operation, expected in (("file-sync-failure", experiment, True),
                                               ("directory-sync-indeterminate-commit", directory_experiment, True),
                                               ("frozen-directory-retry-negative-control", directory_experiment, False)):
                case_root = root / name
                case_root.mkdir()
                if not expected:
                    frozen = Path(__file__).with_name("audit") / "frozen-pre-directory-retry" / "lab.py"
                    case = operation(case_root, library, service_script=frozen)
                else:
                    case = operation(case_root, library)
                case["name"] = name
                case["expected_pass"] = expected
                cases.append(case)
            report["cases"] = cases
        report["passed"] = all(case["status"] == "executed" and case["passed"] == case["expected_pass"]
                             for case in report["cases"])
    except Exception as error:
        report.update({"status": "invalid_run", "passed": False,
                       "error": type(error).__name__ + ": " + str(error)})
    write_json(output, report)
    print(json.dumps({"passed": report["passed"], "environment": report["environment"],
                      "cases": [{"name": case["name"], "expected_pass": case["expected_pass"],
                                 "observed_pass": case["passed"], "checks": case.get("checks"), "error": case.get("error")}
                                for case in report.get("cases", [])],
                      "error": report.get("error")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
