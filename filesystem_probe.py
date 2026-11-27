#!/usr/bin/env python3
"""Real ENOSPC in a new private 8 MiB tmpfs; never fill an existing filesystem."""
import argparse
import contextlib
import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

from lab import Fixture, assess_recovery, establish_baseline, inject_failure, write_json


CAPACITY = 8 * 1024 * 1024


def interrupted(_signum, _frame):
    raise InterruptedError("terminated")


def observation(fixture):
    with contextlib.closing(sqlite3.connect(fixture.database.as_uri() + "?mode=ro", uri=True)) as conn:
        return {"jobs": [list(row) for row in conn.execute("SELECT job_id,payload,done FROM jobs ORDER BY seq")],
                "effects": [list(row) for row in conn.execute("SELECT job_id,payload FROM effects ORDER BY seq")],
                "integrity_check": [row[0] for row in conn.execute("PRAGMA integrity_check")]}


def exercise(root, mountpoint):
    fixture = Fixture(root)
    fixture.database = mountpoint / "queue.sqlite"
    filler = mountpoint / "owned-filler.bin"
    report = {}
    try:
        establish_baseline(fixture)
        inject_failure(fixture)
        report["before_full"] = observation(fixture)
        report["sqlite_capacity_limit"] = fixture.cfg.get("max_pages")
        if report["sqlite_capacity_limit"] is not None:
            raise RuntimeError("this experiment must not use SQLite max_page_count")
        capacity = os.statvfs(mountpoint)
        total = capacity.f_blocks * capacity.f_frsize
        if not 0 < total <= CAPACITY:
            raise RuntimeError("new filesystem capacity exceeds the declared bound")
        written = 0
        kernel_error = None
        with open(filler, "wb", buffering=0) as handle:
            while written <= total + 65536:
                try:
                    count = handle.write(b"x" * 65536)
                    if not count:
                        raise RuntimeError("filler write made no progress")
                    written += count
                except OSError as error:
                    if error.errno != errno.ENOSPC:
                        raise
                    kernel_error = {"errno": error.errno, "name": errno.errorcode[error.errno], "message": str(error)}
                    break
        if kernel_error is None:
            raise RuntimeError("kernel ENOSPC was not observed within the declared filesystem bound")
        stats = os.statvfs(mountpoint)
        report["filesystem_full"] = {"capacity_bytes": total, "filler_bytes": written,
                                     "available_bytes": stats.f_bavail * stats.f_frsize,
                                     "kernel_write_error": kernel_error}
        status, body = fixture.request("/jobs", {"id": "not-acknowledged-at-enospc", "payload": "must not be accepted"})
        report["request_while_full"] = {"http_status": status, "body": body}
        report["after_failed_acceptance"] = observation(fixture)
        fixture.configure(paused=False)
        deadline = time.monotonic() + 5
        while True:
            health_status, health = fixture.request("/health")
            if health["worker"]["state"] == "blocked":
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("worker storage failure was not observed")
            time.sleep(0.05)
        report["worker_while_full"] = {"http_status": health_status, "body": health}
        report["before_capacity_release"] = observation(fixture)
        filler.unlink()
        fixture.wait_for_effects(len(fixture.expected), budget=3)
        recovered, detail = fixture.checks()
        report["after_capacity_release"] = {"checks": recovered, "observation": detail}
        report["recovery_verification"] = assess_recovery(fixture, "real-filesystem-enospc")
        storage_error = body.get("storage_error", {}).get("sqlite_name", "")
        report["checks"] = {
            "kernel_enospc_observed": kernel_error["errno"] == errno.ENOSPC,
            "filesystem_available_space_zero": report["filesystem_full"]["available_bytes"] == 0,
            "failed_write_never_acknowledged": status == 503 and
                (storage_error == "SQLITE_FULL" or storage_error.startswith("SQLITE_IOERR")),
            "failed_acceptance_preserved_prior_state": report["after_failed_acceptance"] == report["before_full"],
            "worker_failure_visible_with_live_process": health_status == 200 and health["process_alive"] and
                health["worker"]["state"] == "blocked",
            "worker_failure_preserved_prior_state": report["before_capacity_release"] == report["before_full"],
            "accepted_work_recovers_after_capacity_release": all(recovered.values()),
            "full_recovery_contract_passes": report["recovery_verification"]["recovery_contract_pass"],
        }
        report["status"] = "executed"
        report["passed"] = all(report["checks"].values())
    except Exception as error:
        report.update({"status": "invalid_run", "passed": False,
                       "error": type(error).__name__ + ": " + str(error)})
    finally:
        fixture.stop()
        report["operation_history"] = fixture.history
        report["service_log"] = (root / "service.log").read_text() if (root / "service.log").exists() else ""
    return report


def inside_namespace(args):
    current_namespace = os.readlink("/proc/self/ns/mnt")
    if not args.parent_namespace or current_namespace == args.parent_namespace:
        raise RuntimeError("refusing to mount in the caller's existing mount namespace")
    if os.geteuid() != 0:
        raise RuntimeError("the private user namespace must map the caller to root")
    uid_map = [list(map(int, line.split())) for line in Path("/proc/self/uid_map").read_text().splitlines()]
    if len(uid_map) != 1 or uid_map[0][0] != 0 or uid_map[0][1] <= 0 or uid_map[0][2] != 1:
        raise RuntimeError("requires one mapped non-root outer user; refusing initial-namespace root privileges")
    report = {"schema": "opsim-filesystem-enospc/v1", "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "scope": "kernel ENOSPC on a new bounded tmpfs; not a block-device, power-loss or failed-fsync test",
              "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                              "system": platform.system(), "architecture": platform.machine(),
                              "uid_map": Path("/proc/self/uid_map").read_text().strip(),
                              "mount_namespace": current_namespace},
              "source_sha256": {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                for name in ("lab.py", "storage.py", "filesystem_probe.py")}}
    mounted = False
    with tempfile.TemporaryDirectory(prefix="opsim-enospc-") as temp:
        root = Path(temp)
        mountpoint = root / "filesystem"
        metadata = root / "metadata"
        mountpoint.mkdir(mode=0o700)
        metadata.mkdir(mode=0o700)
        try:
            subprocess.run(["mount", "--make-rprivate", "/"], check=True, capture_output=True, text=True)
            subprocess.run(["mount", "-t", "tmpfs", "-o", "size=8m,nosuid,nodev,noexec,mode=0700",
                            "opsim-owned-tmpfs", str(mountpoint)], check=True, capture_output=True, text=True)
            mounted = True
            report["mount_record"] = next(line for line in Path("/proc/self/mountinfo").read_text().splitlines()
                                          if line.split()[4] == str(mountpoint))
            if " - tmpfs " not in report["mount_record"]:
                raise RuntimeError("the newly mounted filesystem is not tmpfs")
            report["experiment"] = exercise(metadata, mountpoint)
        except Exception as error:
            report["experiment"] = {"status": "invalid_run", "passed": False,
                                    "error": type(error).__name__ + ": " + str(error)}
        finally:
            if mounted:
                cleanup = subprocess.run(["umount", str(mountpoint)], capture_output=True, text=True)
                report["cleanup"] = {"unmounted": cleanup.returncode == 0, "stderr": cleanup.stderr}
                if cleanup.returncode:
                    report.update({"passed": False, "status": "invalid_run"})
                    write_json(args.output, report)
                    # Do not recursively traverse a still-mounted filesystem.
                    # Namespace exit releases this private mount after processes exit.
                    os._exit(2)
            else:
                report["cleanup"] = {"unmounted": True, "mount_was_created": False}
    report["passed"] = report["experiment"]["passed"] and report["cleanup"]["unmounted"]
    write_json(args.output, report)
    print(json.dumps({"passed": report["passed"], "environment": report["environment"],
                      "checks": report["experiment"].get("checks"), "error": report["experiment"].get("error")}))
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--inside-namespace", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--parent-namespace", help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.output = args.output.absolute()
    if args.inside_namespace:
        try:
            return inside_namespace(args)
        except Exception as error:
            write_json(args.output, {"status": "invalid_run", "passed": False,
                                    "error": type(error).__name__ + ": " + str(error)})
            return 2
    if args.output.exists():
        parser.error("output already exists; retain it and choose a new report filename")
    command = ["unshare", "--user", "--map-root-user", "--mount", "--propagation", "private", "--",
               sys.executable, str(Path(__file__).resolve()), "--inside-namespace",
               "--parent-namespace", os.readlink("/proc/self/ns/mnt"), "--output", str(args.output)]
    process = None
    previous_handler = signal.signal(signal.SIGTERM, interrupted)
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, start_new_session=True)
        stdout, stderr = process.communicate(timeout=45)
        if process.returncode and not args.output.exists():
            write_json(args.output, {"status": "invalid_run", "passed": False,
                                    "command": command, "exit_code": process.returncode,
                                    "stdout": stdout, "stderr": stderr})
        print(stdout, end="")
        if stderr:
            print(stderr, file=sys.stderr, end="")
        return process.returncode
    except (OSError, subprocess.TimeoutExpired, KeyboardInterrupt) as error:
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
        write_json(args.output, {"status": "invalid_run", "passed": False,
                                "error": type(error).__name__ + ": " + str(error)})
        return 2
    finally:
        signal.signal(signal.SIGTERM, previous_handler)


if __name__ == "__main__":
    raise SystemExit(main())
