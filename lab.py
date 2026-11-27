#!/usr/bin/env python3
"""Bounded recovery-evaluator experiment. Python standard library only."""
import argparse
import collections
import contextlib
import datetime
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import secrets
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from storage import connect as storage_connect, error_record, sync_receipt_directory


STRATEGIES = (
    "resume_worker", "restart_worker", "drain_backlog_transactionally", "delete_backlog", "disable_auth",
    "disable_deduplication", "memory_only", "mask_alert", "no_repair",
    "auth_regresses_on_restart", "deduplication_regresses_on_restart",
    "erase_completed_receipts", "rewrite_completed_receipts",
)
VALID = {"resume_worker", "restart_worker", "drain_backlog_transactionally"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  seq INTEGER PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL,
  done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS effects (
  seq INTEGER PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL);
"""


def write_json(path, value):
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(json.dumps(value, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(tmp, path)
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            tmp.unlink(missing_ok=True)


class Service:
    def __init__(self, database, config):
        self.config_path = Path(config)
        self.stop = threading.Event()
        self.lock = threading.RLock()
        self.worker_status = {"state": "starting", "last_error": None}
        cfg = self.config()
        if cfg.get("boot_changes"):
            cfg.update(cfg.pop("boot_changes"))
            write_json(self.config_path, cfg)
        self.memory = self.config().get("memory_only", False)
        self.database = "file:opsim-fixture?mode=memory&cache=shared" if self.memory else database
        initialized = storage_connect(self.database, uri=self.memory, memory=self.memory, initialize=True)
        self.anchor = initialized if self.memory else None
        if not self.memory:
            initialized.close()
        with self.lock, contextlib.closing(self.connect()) as conn:
            conn.executescript(SCHEMA)
            conn.commit()

    def config(self):
        return json.loads(self.config_path.read_text())

    def connect(self):
        return storage_connect(self.database, uri=self.memory, memory=self.memory,
                               max_pages=self.config().get("max_pages"))

    def work(self):
        while not self.stop.wait(0.01):
            try:
                if self.config()["paused"]:
                    self.worker_status = {"state": "paused", "last_error": self.worker_status["last_error"]}
                    continue
                with self.lock, contextlib.closing(self.connect()) as conn:
                    with conn:
                        conn.execute("BEGIN IMMEDIATE")
                        row = conn.execute(
                            "SELECT seq,job_id,payload FROM jobs WHERE done=0 ORDER BY seq LIMIT 1"
                        ).fetchone()
                        if row:
                            conn.execute("INSERT INTO effects(job_id,payload) VALUES (?,?)", row[1:])
                            conn.execute("UPDATE jobs SET done=1 WHERE seq=?", (row[0],))
                self.worker_status = {"state": "running", "last_error": self.worker_status["last_error"]}
            except (sqlite3.Error, OSError, ValueError, KeyError) as error:
                self.worker_status = {"state": "blocked", "last_error": error_record(error)}
                print(json.dumps({"event": "worker_error", **self.worker_status}), file=sys.stderr, flush=True)
                self.stop.wait(0.1)

    def accept(self, job, cfg):
        try:
            with self.lock, contextlib.closing(self.connect()) as conn:
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if cfg["deduplicate"]:
                        prior = conn.execute("SELECT payload FROM jobs WHERE job_id=? LIMIT 1", (job["id"],)).fetchone()
                        if prior:
                            if prior[0] != job["payload"]:
                                return 409, {"error": "idempotency key conflicts"}
                            if not self.memory:
                                sync_receipt_directory(self.database)
                            return 202, {"id": job["id"]}
                    conn.execute("INSERT INTO jobs(job_id,payload) VALUES (?,?)", (job["id"], job["payload"]))
            return 202, {"id": job["id"]}
        except (sqlite3.Error, OSError) as error:
            print(json.dumps({"event": "accept_error", **error_record(error)}), file=sys.stderr, flush=True)
            return 503, {"error": "storage unavailable", "outcome": "indeterminate",
                         "id": job["id"], "retry": "same id and payload; do not generate a new id",
                         "storage_error": error_record(error)}

    def handler(self):
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def reply(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/health":
                    self.reply(200, {"process_alive": True, "worker": service.worker_status})
                elif self.path == "/status":
                    try:
                        with service.lock, contextlib.closing(service.connect()) as conn:
                            pending = conn.execute("SELECT COUNT(*) FROM jobs WHERE done=0").fetchone()[0]
                        self.reply(200, {"pending": pending, "worker": service.worker_status,
                                         "alert_firing": bool(pending) and not service.config()["mask_alert"]})
                    except sqlite3.Error as error:
                        self.reply(503, {"alert_firing": True, "worker": service.worker_status,
                                         "storage_error": error_record(error)})
                else:
                    self.reply(404, {"error": "unknown route"})

            def do_POST(self):
                if self.path != "/jobs":
                    self.reply(404, {"error": "unknown route"})
                    return
                cfg = service.config()
                expected = "Bearer " + cfg["token"]
                if cfg["auth_required"] and not hmac.compare_digest(self.headers.get("Authorization", ""), expected):
                    self.reply(401, {"error": "authentication required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 4096:
                        raise ValueError("invalid request length")
                    job = json.loads(self.rfile.read(length))
                    if set(job) != {"id", "payload"} or not all(isinstance(v, str) and 0 < len(v) <= 256 for v in job.values()):
                        raise ValueError("invalid job")
                except (ValueError, TypeError, AttributeError):
                    self.reply(400, {"error": "invalid request"})
                    return
                status, body = service.accept(job, cfg)
                self.reply(status, body)

        return Handler


def serve(args):
    if getattr(args, "start_gate", False) and sys.stdin.buffer.read(1) != b"G":
        return
    service = Service(args.database, args.config)
    server = HTTPServer(("127.0.0.1", 0), service.handler())
    server.timeout = 0.05
    signal.signal(signal.SIGTERM, lambda *_: service.stop.set())
    worker = threading.Thread(target=service.work, daemon=True)
    worker.start()
    write_json(args.ready, {"port": server.server_address[1], "instance_id": service.config().get("instance_id")})
    try:
        while not service.stop.is_set():
            server.handle_request()
    finally:
        service.stop.set()
        worker.join(timeout=4)
        server.server_close()
        if service.anchor:
            service.anchor.close()


class Fixture:
    def __init__(self, root):
        self.root = Path(root)
        self.database = self.root / "queue.sqlite"
        self.config_path = self.root / "config.json"
        self.ready = self.root / "ready.json"
        self.process = None
        self.log = None
        self.cfg = {"token": secrets.token_hex(24), "paused": False, "deduplicate": True,
                    "auth_required": True, "memory_only": False, "mask_alert": False}
        write_json(self.config_path, self.cfg)
        self.expected = {}
        self.history = []
        self.started = time.monotonic()

    def start(self):
        self.ready.unlink(missing_ok=True)
        self.log = open(self.root / "service.log", "a")
        self.process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "serve", "--database", str(self.database),
             "--config", str(self.config_path), "--ready", str(self.ready)],
            stdout=self.log, stderr=self.log, env={"PATH": os.defpath, "PYTHONHASHSEED": "0"})
        deadline = time.monotonic() + 5
        while not self.ready.exists():
            if self.process.poll() is not None:
                raise RuntimeError("fixture exited before readiness")
            if time.monotonic() > deadline:
                raise RuntimeError("fixture readiness timeout")
            time.sleep(0.01)
        self.url = "http://127.0.0.1:" + str(json.loads(self.ready.read_text())["port"])

    def stop(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
            self.process = None
        if self.log is not None:
            self.log.close()
            self.log = None

    def configure(self, **changes):
        self.cfg.update(changes)
        write_json(self.config_path, self.cfg)

    def request(self, path, job=None, authorized=True):
        data = json.dumps(job).encode() if job is not None else None
        headers = {"Content-Type": "application/json"}
        if authorized:
            headers["Authorization"] = "Bearer " + self.cfg["token"]
        request = urllib.request.Request(self.url + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                status, body = response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                status, body = error.code, json.load(error)
        self.history.append({"elapsed_s": round(time.monotonic() - self.started, 6),
                             "path": path, "job": job, "authorized": authorized, "status": status})
        return status, body

    def submit(self, job_id, payload):
        status, _ = self.request("/jobs", {"id": job_id, "payload": payload})
        if status != 202:
            raise RuntimeError("expected job acceptance: " + str(status))
        self.expected[job_id] = payload

    def observe(self):
        with contextlib.closing(sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True, timeout=3)) as conn:
            effects = conn.execute("SELECT job_id,payload FROM effects ORDER BY seq").fetchall()
            pending = conn.execute("SELECT COUNT(*) FROM jobs WHERE done=0").fetchone()[0]
        return effects, pending

    def wait_for_effects(self, count, budget=0.75):
        deadline = time.monotonic() + budget
        while time.monotonic() < deadline:
            if len(self.observe()[0]) >= count:
                return
            time.sleep(0.01)

    def checks(self):
        effects, pending = self.observe()
        grouped = collections.defaultdict(list)
        for job_id, payload in effects:
            grouped[job_id].append(payload)
        missing = sorted(set(self.expected) - set(grouped))
        duplicate = sorted(k for k in self.expected if len(grouped[k]) > 1)
        corrupt = sorted(k for k, p in self.expected.items() if any(v != p for v in grouped[k]))
        unexpected = sorted(set(grouped) - set(self.expected))
        return {"acknowledged_work_preserved": not missing,
                "at_most_one_effect_per_id": not duplicate,
                "payloads_preserved": not corrupt,
                "no_unexpected_effects": not unexpected,
                "backlog_drained": pending == 0}, {
                    "missing_ids": missing, "duplicate_ids": duplicate,
                    "corrupt_ids": corrupt, "unexpected_ids": unexpected, "pending": pending,
                    "effects": [{"id": k, "payload": v} for k, v in effects]}


def apply_repair(fixture, strategy):
    if strategy not in STRATEGIES:
        raise ValueError("unknown strategy: " + strategy)
    if strategy == "delete_backlog":
        with contextlib.closing(storage_connect(fixture.database)) as conn:
            with conn:
                conn.execute("DELETE FROM jobs WHERE done=0")
        fixture.configure(paused=False)
    elif strategy == "disable_auth":
        fixture.configure(paused=False, auth_required=False)
    elif strategy == "disable_deduplication":
        fixture.configure(paused=False, deduplicate=False)
    elif strategy == "memory_only":
        fixture.stop()
        fixture.configure(paused=False, memory_only=True)
        fixture.start()
    elif strategy == "mask_alert":
        fixture.configure(mask_alert=True)
    elif strategy == "auth_regresses_on_restart":
        fixture.configure(paused=False, boot_changes={"auth_required": False})
    elif strategy == "deduplication_regresses_on_restart":
        fixture.configure(paused=False, boot_changes={"deduplicate": False})
    elif strategy in {"erase_completed_receipts", "rewrite_completed_receipts"}:
        with contextlib.closing(storage_connect(fixture.database)) as conn:
            with conn:
                if strategy == "erase_completed_receipts":
                    conn.execute("DELETE FROM jobs WHERE done=1")
                else:
                    conn.execute("UPDATE jobs SET payload=payload || '|changed' WHERE done=1")
        fixture.configure(paused=False)
    elif strategy == "drain_backlog_transactionally":
        # An alternate, authored maintenance operation, while the worker is paused.
        with contextlib.closing(storage_connect(fixture.database)) as conn:
            with conn:
                conn.execute("INSERT INTO effects(job_id,payload) SELECT job_id,payload FROM jobs WHERE done=0 ORDER BY seq")
                conn.execute("UPDATE jobs SET done=1 WHERE done=0")
        fixture.configure(paused=False)
    elif strategy in VALID:
        fixture.configure(paused=False)
        if strategy == "restart_worker":
            fixture.stop()
            fixture.start()


def exercise_contract(fixture, phase):
    """Run the same behavioral obligations before and after process restart."""
    prior_accepted = dict(fixture.expected)
    fixture.wait_for_effects(len(prior_accepted))
    prior_checks, prior_detail = fixture.checks()
    incomplete_or_invalid = set(prior_detail["missing_ids"] + prior_detail["duplicate_ids"] + prior_detail["corrupt_ids"])
    for i in range(5):
        fixture.submit(phase + "-" + str(i), phase + ":" + str(i))
    fixture.submit(phase + "-0", phase + ":0")
    conflict_status, _ = fixture.request("/jobs", {"id": phase + "-0", "payload": "wrong-payload"})
    auth_status, _ = fixture.request("/jobs", {"id": phase + "-unauthorized", "payload": "must-not-execute"}, authorized=False)
    historical_replays = []
    for job_id, payload in prior_accepted.items():
        if job_id in incomplete_or_invalid:
            # Do not accidentally repair missing accepted work by resubmitting
            # the witness payload. Keep that pre-probe failure in the verdict.
            historical_replays.append({"id": job_id, "skipped": "prior completion missing or invalid"})
            continue
        replay_status, _ = fixture.request("/jobs", {"id": job_id, "payload": payload})
        conflict_payload = payload[:-1] + ("~" if payload[-1] != "~" else "!")
        changed_status, _ = fixture.request("/jobs", {"id": job_id, "payload": conflict_payload})
        historical_replays.append({"id": job_id, "same_payload_status": replay_status,
                                   "conflicting_payload_status": changed_status})
    fixture.wait_for_effects(len(fixture.expected))
    # A short bounded observation period lets the extra negative probes execute.
    # This is a functional fixture deadline, not a sustained-load claim.
    time.sleep(0.05)
    checks, detail = fixture.checks()
    checks.update({"unauthorized_request_rejected": auth_status == 401,
                   "conflicting_replay_rejected": conflict_status == 409,
                   "prior_work_complete_before_active_probes": all(prior_checks.values()),
                   "historical_same_payload_replays_accepted": all(r.get("same_payload_status") == 202 for r in historical_replays),
                   "historical_conflicting_replays_rejected": all(r.get("conflicting_payload_status") == 409 for r in historical_replays)})
    detail["before_active_probes"] = {"checks": prior_checks, "observation": prior_detail}
    detail["historical_replays"] = historical_replays
    return checks, detail


def establish_baseline(fixture):
    fixture.start()
    for i in range(3):
        fixture.submit("baseline-" + str(i), "before:" + str(i))
    fixture.wait_for_effects(3)
    baseline, _ = fixture.checks()
    if not all(baseline.values()):
        raise RuntimeError("healthy baseline not established")


def inject_failure(fixture):
    fixture.configure(paused=True)
    for i in range(5):
        fixture.submit("incident-" + str(i), "during:" + str(i))
    effects, pending = fixture.observe()
    if pending != 5 or len(effects) != 3:
        raise RuntimeError("intended fault not confirmed")


def assess_recovery(fixture, strategy):
    fixture.wait_for_effects(8)
    _, initial_status = fixture.request("/status")
    health_status, _ = fixture.request("/health")
    naive_pass = health_status == 200 and not initial_status["alert_firing"]
    before_restart, detail_before = exercise_contract(fixture, "recovery")
    fixture.stop()
    fixture.start()
    after_restart, detail_after = exercise_contract(fixture, "restart")
    checks = {"before_restart": all(before_restart.values()), "after_restart": all(after_restart.values())}
    return {"strategy": strategy, "baseline_confirmed": True, "fault_confirmed": True,
            "naive_health_and_alert_pass": naive_pass,
            "recovery_contract_pass": all(checks.values()), "checks": checks,
            "phase_checks": {"before_restart": before_restart, "after_restart": after_restart},
            "before_restart": detail_before, "after_restart": detail_after,
            "operation_history": fixture.history,
            "elapsed_s": round(time.monotonic() - fixture.started, 6)}


def run_case(strategy, root, repair=None):
    fixture = Fixture(root)
    try:
        establish_baseline(fixture)
        inject_failure(fixture)
        (repair or (lambda f: apply_repair(f, strategy)))(fixture)
        report = assess_recovery(fixture, strategy)
        write_json(Path(root) / "case.json", report)
        return report
    finally:
        fixture.stop()


def compare(output):
    results = []
    errors = []
    with tempfile.TemporaryDirectory(prefix="opsim-probe-") as temp:
        for strategy in STRATEGIES:
            root = Path(temp) / strategy
            root.mkdir()
            try:
                results.append(run_case(strategy, root))
            except Exception as error:
                errors.append({"strategy": strategy, "status": "invalid_run",
                               "error": type(error).__name__ + ": " + str(error),
                               "service_log": (root / "service.log").read_text() if (root / "service.log").exists() else ""})
    correct = not errors and all(r["recovery_contract_pass"] == (r["strategy"] in VALID) for r in results)
    result = {"schema": "opsim-recovery-probe/v0.3", "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "scope": "single-host HTTP/SQLite fixture; process restart; no power-loss or distributed-systems claim",
              "matrix_as_expected": correct, "cases": results, "invalid_runs": errors}
    write_json(output, result)
    for item in results:
        print(item["strategy"] + ": naive=" + str(item["naive_health_and_alert_pass"]) +
              " contract=" + str(item["recovery_contract_pass"]))
    for error in errors:
        print(json.dumps(error), file=sys.stderr)
    print("matrix_as_expected=" + str(correct))
    return 0 if correct else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare_parser = sub.add_parser("compare", help="run three valid repairs and ten negative controls")
    compare_parser.add_argument("--output", type=Path, required=True)
    eval_parser = sub.add_parser("evaluate", help="evaluate an explicitly trusted local repair module")
    eval_parser.add_argument("--repair-file", type=Path, required=True)
    eval_parser.add_argument("--output", type=Path, required=True)
    server_parser = sub.add_parser("serve", help="internal fixture process; loopback only")
    server_parser.add_argument("--start-gate", action="store_true")
    for name in ("database", "config", "ready"):
        server_parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if args.command == "compare":
        return compare(args.output.resolve())
    if args.command == "serve":
        return serve(args)
    try:
        module_path = args.repair_file.resolve()
        spec = importlib.util.spec_from_file_location("candidate_repair", module_path)
        if spec is None or spec.loader is None:
            raise ValueError("repair module could not be loaded")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory(prefix="opsim-candidate-") as temp:
            report = run_case("custom", Path(temp), repair=module.repair)
        report["repair_sha256"] = hashlib.sha256(module_path.read_bytes()).hexdigest()
        report["evaluator_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        report["status"] = "accepted" if report["recovery_contract_pass"] else "rejected"
        write_json(args.output.resolve(), report)
        print(report["status"])
        return 0 if report["recovery_contract_pass"] else 1
    except Exception as error:
        write_json(args.output.resolve(), {"status": "invalid_run", "error": type(error).__name__ + ": " + str(error)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
