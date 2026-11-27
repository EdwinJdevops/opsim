#!/usr/bin/env python3
"""Bounded POSIX process-crash checks for the existing SQLite fixture."""
import argparse
import contextlib
import datetime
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

from lab import Fixture, Service, write_json


def snapshot(database):
    # Recovery may need to write a hot journal, so do not open read-only here.
    with contextlib.closing(sqlite3.connect(database, timeout=3)) as conn:
        return {
            "jobs": [list(row) for row in conn.execute("SELECT job_id,payload,done FROM jobs ORDER BY seq")],
            "effects": [list(row) for row in conn.execute("SELECT job_id,payload FROM effects ORDER BY seq")],
            "integrity_check": [row[0] for row in conn.execute("PRAGMA integrity_check")],
        }


def storage_settings(service):
    with contextlib.closing(service.connect()) as conn:
        return {
            "journal_mode": conn.execute("PRAGMA journal_mode").fetchone()[0],
            "synchronous": conn.execute("PRAGMA synchronous").fetchone()[0],
            "busy_timeout_ms": conn.execute("PRAGMA busy_timeout").fetchone()[0],
            "foreign_keys": conn.execute("PRAGMA foreign_keys").fetchone()[0],
            "isolation_level": conn.isolation_level,
            "autocommit": getattr(conn, "autocommit", "not available"),
        }


def barrier(marker, boundary, conn):
    write_json(marker, {"boundary": boundary, "in_transaction": conn.in_transaction})
    # Parent kills this owned helper after observing the exact boundary.
    # EOF means the parent disappeared; do not resume the transaction.
    sys.stdin.buffer.read(1)
    os._exit(3)


class BoundaryConnection:
    """Instrument the real worker SQL and commit; do not replace its algorithm."""
    def __init__(self, conn, boundary, marker, split_commit):
        self.conn = conn
        self.boundary = boundary
        self.marker = marker
        self.split_commit = split_commit
        self.wrote_effect = False

    def __getattr__(self, name):
        return getattr(self.conn, name)

    def __enter__(self):
        self.conn.__enter__()
        return self

    def __exit__(self, kind, value, traceback):
        result = self.conn.__exit__(kind, value, traceback)
        if kind is None and self.wrote_effect and self.boundary == "after_commit":
            barrier(self.marker, self.boundary, self.conn)
        return result

    def execute(self, sql, parameters=()):
        result = self.conn.execute(sql, parameters)
        if sql.startswith("INSERT INTO effects("):
            self.wrote_effect = True
            if self.split_commit:
                # Deliberately unsafe control: publish the effect before done=1.
                self.conn.commit()
            if self.boundary == "after_effect_insert":
                barrier(self.marker, self.boundary, self.conn)
        return result


def worker(args):
    service = Service(args.database, args.config)
    original_connect = service.connect
    service.connect = lambda: BoundaryConnection(
        original_connect(), args.boundary, args.marker, args.split_commit)
    service.work()


def kill_owned(process):
    process.kill()
    code = process.wait(timeout=5)
    if code != -signal.SIGKILL:
        raise RuntimeError("owned process did not exit through SIGKILL: " + str(code))
    return code


def run_case(name, root):
    fixture = Fixture(root)
    helper = None
    marker = root / "boundary.json"
    split = name == "split_commit_negative_control"
    boundary = "after_commit" if name == "after_commit" else "after_effect_insert"
    try:
        fixture.configure(paused=True)
        fixture.start()
        fixture.submit("accepted-0", "payload-0")
        before = snapshot(fixture.database)
        if before["jobs"] != [["accepted-0", "payload-0", 0]] or before["effects"]:
            raise RuntimeError("acknowledged pending baseline not established")
        service = Service(str(fixture.database), fixture.config_path)
        settings = storage_settings(service)
        if name == "after_http_ack":
            code = kill_owned(fixture.process)
            fixture.stop()
            boundary_record = {"boundary": "HTTP 202 received with worker paused"}
        else:
            fixture.stop()
            fixture.configure(paused=False)
            command = [sys.executable, str(Path(__file__).resolve()), "_worker",
                       "--database", str(fixture.database), "--config", str(fixture.config_path),
                       "--marker", str(marker), "--boundary", boundary]
            if split:
                command.append("--split-commit")
            with open(root / "helper.log", "w") as log:
                helper = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                          env={"PATH": os.defpath, "PYTHONHASHSEED": "0"})
                deadline = time.monotonic() + 5
                while not marker.exists():
                    if helper.poll() is not None:
                        raise RuntimeError("helper exited before boundary: " + (root / "helper.log").read_text())
                    if time.monotonic() >= deadline:
                        raise RuntimeError("transaction boundary not reached")
                    time.sleep(0.01)
                boundary_record = json.loads(marker.read_text())
                code = kill_owned(helper)
        after_kill = snapshot(fixture.database)
        expect_committed = name == "after_commit"
        expected_before = {"jobs": [["accepted-0", "payload-0", int(expect_committed)]],
                           "effects": [["accepted-0", "payload-0"]] if expect_committed else [],
                           "integrity_check": ["ok"]}
        fixture.configure(paused=False)
        fixture.start()
        deadline = time.monotonic() + 3
        while fixture.observe()[1] != 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        replay_status, _ = fixture.request("/jobs", {"id": "accepted-0", "payload": "payload-0"})
        fixture.stop()
        after_recovery = snapshot(fixture.database)
        checks = {
            "transaction_boundary_preserved": after_kill == expected_before,
            "same_payload_retry_accepted": replay_status == 202,
            "one_effect_after_recovery_and_retry": after_recovery == {
                "jobs": [["accepted-0", "payload-0", 1]],
                "effects": [["accepted-0", "payload-0"]], "integrity_check": ["ok"]},
        }
        if name != "after_http_ack":
            checks["transaction_open_at_insert_only"] = (
                boundary_record["in_transaction"] == (boundary == "after_effect_insert"))
        return {"name": name, "status": "executed", "storage_settings": settings,
                "acknowledged_before_crash": before, "boundary": boundary_record,
                "process_exit_code": code, "after_kill": after_kill,
                "after_recovery_and_retry": after_recovery, "checks": checks,
                "expected_contract_pass": not split, "observed_contract_pass": all(checks.values())}
    finally:
        if helper is not None:
            if helper.poll() is None:
                helper.kill()
                helper.wait(timeout=5)
            if helper.stdin is not None:
                helper.stdin.close()
        fixture.stop()


def probe(output):
    if os.name != "posix":
        write_json(output, {"status": "invalid_run", "error": "This probe requires POSIX SIGKILL"})
        return 2
    cases = []
    with tempfile.TemporaryDirectory(prefix="opsim-storage-") as temp:
        for name in ("after_http_ack", "after_effect_insert", "after_commit", "split_commit_negative_control"):
            root = Path(temp) / name
            root.mkdir()
            try:
                case = run_case(name, root)
            except Exception as error:
                logs = {p.name: p.read_text() for p in root.glob("*.log")}
                case = {"name": name, "status": "invalid_run", "error": type(error).__name__ + ": " + str(error),
                        "logs": logs}
            cases.append(case)
    passed = all(c["status"] == "executed" and
                 c["observed_contract_pass"] == c["expected_contract_pass"] for c in cases)
    report = {
        "schema": "opsim-storage-probe/v1", "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": "single-host POSIX SIGKILL at controlled boundaries; no host crash, power loss or concurrent writers",
        "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                        "system": platform.system(), "architecture": platform.machine()},
        "source_sha256": {p: hashlib.sha256(Path(__file__).with_name(p).read_bytes()).hexdigest()
                          for p in ("lab.py", "storage.py", "storage_probe.py")},
        "probe_as_expected": passed, "cases": cases,
    }
    write_json(output, report)
    print(json.dumps({"environment": report["environment"], "storage_settings": cases[0].get("storage_settings")}))
    for case in cases:
        print(case["name"] + ": " + case["status"] + " observed=" + str(case.get("observed_contract_pass")))
    print("probe_as_expected=" + str(passed))
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("_command", nargs="?", choices=("_worker",))
    parser.add_argument("--database")
    parser.add_argument("--config")
    parser.add_argument("--marker", type=Path)
    parser.add_argument("--boundary", choices=("after_effect_insert", "after_commit"))
    parser.add_argument("--split-commit", action="store_true")
    args = parser.parse_args()
    if args._command == "_worker":
        if not all((args.database, args.config, args.marker, args.boundary)):
            parser.error("_worker requires database, config, marker and boundary")
        return worker(args)
    if args.output is None:
        parser.error("--output is required")
    return probe(args.output.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
