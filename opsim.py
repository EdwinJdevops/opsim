#!/usr/bin/env python3
"""Persistent, trusted-local incident exercise. Linux with pidfd support only."""
import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import signal
import stat
import sys
import time

from lab import Fixture, assess_recovery, establish_baseline, inject_failure, write_json


class SessionError(RuntimeError):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sources():
    return {name: digest(Path(__file__).with_name(name)) for name in ("lab.py", "storage.py", "opsim.py")}


def private_directory(path, create=False):
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SessionError("state directory must be owned by this user, private (0700), and not a symlink")


def process_identity(pid):
    root = Path("/proc") / str(pid)
    record = (root / "stat").read_text().rsplit(")", 1)[1].split()
    return {"pid": pid, "start_ticks": record[19],
            "command": (root / "cmdline").read_bytes().decode().rstrip("\0").split("\0"),
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "pid_namespace": os.readlink("/proc/self/ns/pid"),
            "state": record[0]}


@contextlib.contextmanager
def owned_pidfd(record):
    if not record:
        yield None
        return
    if type(record.get("pid")) is not int or record["pid"] <= 1:
        raise SessionError("invalid recorded process identity")
    if record.get("pid_namespace") != os.readlink("/proc/self/ns/pid"):
        raise SessionError("PID namespace changed; refusing to manage a service from another namespace")
    try:
        fd = os.pidfd_open(record["pid"])
    except ProcessLookupError:
        yield None
        return
    try:
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        if poller.poll(0):
            yield None
            return
        try:
            actual = process_identity(record["pid"])
        except FileNotFoundError:
            yield None
            return
        if any(actual[key] != record.get(key) for key in ("pid", "start_ticks", "command", "boot_id", "pid_namespace")):
            raise SessionError("recorded PID belongs to a different process; refusing to signal it")
        yield fd
    finally:
        os.close(fd)


def stop_owned(record):
    with owned_pidfd(record) as fd:
        if fd is None:
            return
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        try:
            signal.pidfd_send_signal(fd, signal.SIGTERM)
            if not poller.poll(4500):
                signal.pidfd_send_signal(fd, signal.SIGKILL)
                if not poller.poll(2000):
                    raise SessionError("owned process did not stop")
        except ProcessLookupError:
            pass


@contextlib.contextmanager
def session_lock(root):
    fd = os.open(root / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SessionError("another command is operating on this session") from None
        yield
    finally:
        os.close(fd)


class SessionFixture(Fixture):
    def __init__(self, root, manifest):
        self.root = root
        self.manifest = manifest
        self.database = root / "queue.sqlite"
        self.config_path = root / "config.json"
        self.ready = root / "ready.json"
        self.process = None
        self.log = None
        self.cfg = json.loads(self.config_path.read_text())
        issued = root / "issued.json"
        self.expected = json.loads(issued.read_text()) if issued.exists() else {}
        self.history = []
        self.started = time.monotonic()
        if self.ready.exists():
            ready = json.loads(self.ready.read_text())
            self.url = "http://127.0.0.1:" + str(ready["port"])

    def save(self):
        write_json(self.root / "session.json", self.manifest)

    def start(self):
        with owned_pidfd(self.manifest.get("process")) as fd:
            if fd is not None:
                raise SessionError("session service is already running")
        self.ready.unlink(missing_ok=True)
        command = [sys.executable, str(Path(__file__).with_name("lab.py").resolve()), "serve",
                   "--database", str(self.database), "--config", str(self.config_path),
                   "--ready", str(self.ready), "--start-gate"]
        with open(self.root / "service.log", "a") as log:
            gate_read, gate_write = os.pipe()
            try:
                pid = os.fork()
                if pid == 0:
                    try:
                        os.setsid()
                        os.dup2(gate_read, 0)
                        os.dup2(log.fileno(), 1)
                        os.dup2(log.fileno(), 2)
                        os.close(gate_write)
                        if gate_read > 2:
                            os.close(gate_read)
                        os.execve(sys.executable, command, {"PATH": os.defpath, "PYTHONHASHSEED": "0"})
                    except BaseException:
                        os._exit(127)
            except BaseException:
                os.close(gate_write)
                raise
            finally:
                os.close(gate_read)
        try:
            deadline = time.monotonic() + 5
            while True:
                identity = process_identity(pid)
                if identity["command"] == command:
                    break
                if identity["state"] == "Z" or time.monotonic() >= deadline:
                    raise SessionError("service exec identity was not established")
                time.sleep(0.01)
            self.manifest["process"] = identity
            self.save()
            # The service cannot start before its ownership record is saved.
            # If the launcher dies earlier, EOF on this pipe makes the child exit.
            os.write(gate_write, b"G")
            os.close(gate_write)
            gate_write = None
            deadline = time.monotonic() + 5
            while not self.ready.exists():
                with owned_pidfd(self.manifest["process"]) as fd:
                    if fd is None:
                        raise SessionError("service exited before readiness; inspect service.log")
                if time.monotonic() >= deadline:
                    raise SessionError("service readiness deadline exceeded")
                time.sleep(0.01)
            ready = json.loads(self.ready.read_text())
            if ready.get("instance_id") != self.manifest["id"]:
                raise SessionError("service readiness identity does not match session")
            self.url = "http://127.0.0.1:" + str(ready["port"])
        except BaseException:
            if gate_write is not None:
                os.close(gate_write)
            self.stop()
            raise

    def stop(self):
        record = self.manifest.get("process")
        stop_owned(self.manifest.get("process"))
        if record:
            try:
                os.waitpid(record["pid"], os.WNOHANG)
            except ChildProcessError:
                pass
        self.manifest["process"] = None
        self.save()

    def persist_issued(self):
        write_json(self.root / "issued.json", self.expected)
        self.manifest["issued_sha256"] = digest(self.root / "issued.json")
        self.save()


def deploy(state_root):
    session_id = secrets.token_hex(8)
    root = state_root / session_id
    root.mkdir(mode=0o700)
    initial = Fixture(root)
    initial.configure(instance_id=session_id)
    manifest = {"schema": "opsim-session/v1", "id": session_id, "scenario": "queue-backlog/v1",
                "created_at": now(), "state": "deploying", "sources": sources(), "process": None,
                "attempts": []}
    fixture = SessionFixture(root, manifest)
    with session_lock(root):
        fixture.save()
        try:
            establish_baseline(fixture)
            inject_failure(fixture)
            write_json(root / "witness.json", fixture.expected)
            (root / "witness.json").chmod(0o400)
            manifest["witness_sha256"] = digest(root / "witness.json")
            fixture.persist_issued()
            manifest["state"] = "deployed"
            manifest["deployment_history"] = fixture.history
            fixture.save()
        except BaseException:
            fixture.stop()
            manifest["state"] = "deployment_failed"
            fixture.save()
            raise
    return {"session": session_id, "directory": str(root), "url": fixture.url,
            "incident": "Queue completion alert: accepted work is pending while the HTTP process is alive.",
            "config": str(fixture.config_path), "database": str(fixture.database),
            "log": str(root / "service.log"), "status": "deployed"}


def validate_witness(fixture):
    manifest, root = fixture.manifest, fixture.root
    if manifest["sources"] != sources():
        raise SessionError("source revision changed since deployment; deploy a new session")
    if digest(root / "witness.json") != manifest["witness_sha256"]:
        raise SessionError("original witness digest mismatch")
    if digest(root / "issued.json") != manifest["issued_sha256"]:
        raise SessionError("issued-operation witness digest mismatch")
    original = json.loads((root / "witness.json").read_text())
    if any(fixture.expected.get(key) != value for key, value in original.items()):
        raise SessionError("issued-operation witness no longer preserves original accepted work")


def verify(fixture):
    manifest, root = fixture.manifest, fixture.root
    attempt = str(len(manifest["attempts"]) + 1).zfill(3)
    path = root / ("verify-" + attempt + ".json")
    try:
        if manifest["state"] in ("verifying", "invalid", "destroyed", "deployment_failed"):
            raise SessionError("session is interrupted or inactive; retain evidence and deploy a new session")
        validate_witness(fixture)
        with owned_pidfd(manifest.get("process")) as fd:
            if fd is None:
                raise SessionError("service is not running; restart this session before verification")
        manifest["state"] = "verifying"
        fixture.save()
        try:
            report = assess_recovery(fixture, "operator")
        finally:
            fixture.persist_issued()
        report["status"] = "accepted" if report["recovery_contract_pass"] else "rejected"
        code = 0 if report["recovery_contract_pass"] else 1
    except Exception as error:
        report = {"status": "invalid_run", "error": type(error).__name__ + ": " + str(error)}
        code = 2
    report.update({"session": manifest["id"], "attempt": attempt, "created_at": now(),
                   "schema": "opsim-operator-verification/v1", "sources": sources()})
    write_json(path, report)
    manifest["attempts"].append({"path": path.name, "sha256": digest(path), "status": report["status"]})
    # An interrupted attempt never becomes resumable by merely retrying verify.
    if manifest["state"] not in ("destroyed", "deployment_failed"):
        manifest["state"] = "invalid" if code == 2 else report["status"]
    fixture.save()
    return {"status": report["status"], "report": str(path), "attempt": attempt}, code


def inspect(fixture):
    with owned_pidfd(fixture.manifest.get("process")) as fd:
        alive = fd is not None
    result = {"session": fixture.manifest["id"], "state": fixture.manifest["state"],
              "directory": str(fixture.root), "process_running": alive,
              "config": str(fixture.config_path), "database": str(fixture.database),
              "log": str(fixture.root / "service.log"), "attempts": fixture.manifest["attempts"]}
    if alive:
        result["url"] = fixture.url
        for route in ("health", "status"):
            try:
                status, body = fixture.request("/" + route)
                result[route] = {"http_status": status, "body": body}
            except Exception as error:
                result[route] = {"error": type(error).__name__ + ": " + str(error)}
    return result


def debrief(fixture):
    if not fixture.manifest["attempts"]:
        raise SessionError("run verify once before requesting the evidence-based debrief")
    attempt = fixture.manifest["attempts"][-1]
    path = fixture.root / attempt["path"]
    if path.name != attempt["path"] or digest(path) != attempt["sha256"]:
        raise SessionError("verification report path or digest mismatch")
    report = json.loads(path.read_text())
    violations = [phase + ":" + name for phase, checks in report.get("phase_checks", {}).items()
                  for name, passed in checks.items() if not passed]
    return {"session": fixture.manifest["id"], "status": report["status"], "report": str(path),
            "verified_at": report["created_at"],
            "violations": violations, "error": report.get("error"),
            "scenario_cause": "The queue worker was paused while the API continued accepting committed work.",
            "repair_tradeoff": "Resume processing or perform transactionally safe maintenance; deleting pending work or weakening auth/retry rules violates the contract.",
            "architectural_decision": "Accepted work and effect identity are obligations. Process liveness and a cleared alert alone do not establish recovery.",
            "limits": "One synthetic local exercise; no seniority score, host-power-loss guarantee or trusted attestation."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "opsim")
    sub = parser.add_subparsers(dest="command", required=True)
    deployment = sub.add_parser("deploy")
    deployment.add_argument("scenario", choices=("queue-backlog",))
    for name in ("inspect", "restart", "verify", "debrief", "destroy", "configure"):
        command = sub.add_parser(name)
        command.add_argument("session")
        if name == "configure":
            command.add_argument("--paused", choices=("true", "false"), required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "linux" or not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
            raise SessionError("persistent sessions require Linux /proc and working pidfd APIs")
        # Check kernel support before any persistent service can be launched.
        fd = os.pidfd_open(os.getpid())
        os.close(fd)
        state_root = args.state_dir.absolute()
        private_directory(state_root, create=True)
        if args.command == "deploy":
            result, code = deploy(state_root), 0
        else:
            if not re.fullmatch(r"[0-9a-f]{16}", args.session):
                raise SessionError("invalid session ID")
            root = state_root / args.session
            private_directory(root)
            with session_lock(root):
                manifest = json.loads((root / "session.json").read_text())
                if manifest.get("schema") != "opsim-session/v1" or manifest.get("id") != args.session:
                    raise SessionError("session manifest identity or schema mismatch")
                fixture = SessionFixture(root, manifest)
                code = 0
                if args.command == "inspect":
                    result = inspect(fixture)
                elif args.command == "verify":
                    result, code = verify(fixture)
                elif args.command == "debrief":
                    result = debrief(fixture)
                elif args.command == "destroy":
                    fixture.stop()
                    manifest["state"] = "destroyed"
                    fixture.save()
                    result = {"status": "destroyed", "evidence_retained": str(root)}
                elif manifest["state"] in ("destroyed", "deployment_failed", "verifying", "invalid"):
                    raise SessionError("inactive or interrupted session; deploy a new session")
                elif args.command == "restart":
                    fixture.stop()
                    fixture.start()
                    result = {"status": "restarted", "url": fixture.url}
                else:
                    fixture.configure(paused=args.paused == "true")
                    manifest["state"] = "modified"
                    fixture.save()
                    result = {"status": "configured", "paused": args.paused == "true"}
        print(json.dumps(result, indent=2))
        return code
    except Exception as error:
        print(json.dumps({"status": "invalid_run", "error": type(error).__name__ + ": " + str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
