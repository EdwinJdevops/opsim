"""CLI processes exit between commands; the owned service must survive them."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from opsim import SessionError, process_identity, session_lock, stop_owned
from lab import write_json
from storage import connect


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "state"
        self.base = [sys.executable, str(Path(__file__).with_name("opsim.py")), "--state-dir", str(self.root)]
        self.sessions = []
        self.addCleanup(self.cleanup_services)

    def cli(self, *args, expected=0):
        run = subprocess.run(self.base + list(args), capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return json.loads(run.stdout)

    def deploy(self):
        result = self.cli("deploy", "queue-backlog")
        self.sessions.append(result["session"])
        return result["session"]

    def cleanup_services(self):
        for session in self.sessions:
            # Test fallback uses the original captured identity if a test has
            # intentionally damaged the manifest. Never kill a raw saved PID.
            path = self.root / session / "session.json"
            if path.exists():
                manifest = json.loads(path.read_text())
                if manifest.get("process"):
                    stop_owned(manifest["process"])

    def test_operator_round_trip_and_repeat_verification(self):
        session = self.deploy()
        info = self.cli("inspect", session)
        self.assertTrue(info["process_running"])
        self.assertEqual(info["status"]["body"]["pending"], 5)
        self.cli("configure", session, "--paused", "false")
        for _ in range(2):
            self.assertEqual(self.cli("verify", session)["status"], "accepted")
        debrief = self.cli("debrief", session)
        self.assertEqual(debrief["violations"], [])
        self.assertEqual(debrief["status"], "accepted")
        self.cli("destroy", session)
        self.cli("destroy", session)
        self.assertFalse(self.cli("inspect", session)["process_running"])
        self.assertEqual(len(list((self.root / session).glob("verify-*.json"))), 2)

    def test_unrepaired_incident_is_rejected_then_can_be_repaired(self):
        session = self.deploy()
        self.assertEqual(self.cli("verify", session, expected=1)["status"], "rejected")
        self.cli("configure", session, "--paused", "false")
        self.assertEqual(self.cli("verify", session)["status"], "accepted")

    def test_missing_accepted_work_is_not_recreated_by_verifier(self):
        session = self.deploy()
        root = self.root / session
        with contextlib.closing(connect(root / "queue.sqlite")) as conn:
            with conn:
                conn.execute("DELETE FROM jobs WHERE done=0")
        self.cli("configure", session, "--paused", "false")
        result = self.cli("verify", session, expected=1)
        report = json.loads(Path(result["report"]).read_text())
        self.assertFalse(report["phase_checks"]["before_restart"]["prior_work_complete_before_active_probes"])
        with contextlib.closing(connect(root / "queue.sqlite")) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM effects WHERE job_id LIKE 'incident-%'").fetchone()[0], 0)

    def test_stale_identity_cannot_signal_an_unrelated_process(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"]) as unrelated:
            try:
                record = process_identity(unrelated.pid)
                record["start_ticks"] = "not-the-start-time"
                with self.assertRaises(SessionError):
                    stop_owned(record)
                self.assertIsNone(unrelated.poll())
            finally:
                unrelated.terminate()
                unrelated.wait(timeout=5)

    def test_concurrent_commands_refuse_session_lock(self):
        session = self.deploy()
        with session_lock(self.root / session):
            self.assertEqual(self.cli("inspect", session, expected=2)["status"], "invalid_run")

    def test_namespace_mismatch_refuses_before_pid_lookup(self):
        record = process_identity(os.getpid())
        record["pid_namespace"] = "a-different-namespace"
        with self.assertRaisesRegex(SessionError, "namespace changed"):
            stop_owned(record)

    def test_changed_revision_is_invalid(self):
        session = self.deploy()
        path = self.root / session / "session.json"
        manifest = json.loads(path.read_text())
        manifest["sources"]["lab.py"] = "changed"
        write_json(path, manifest)
        self.assertEqual(self.cli("verify", session, expected=2)["status"], "invalid_run")

    def test_interrupted_verification_is_never_scored_as_recovery(self):
        session = self.deploy()
        path = self.root / session / "session.json"
        manifest = json.loads(path.read_text())
        manifest["state"] = "verifying"
        write_json(path, manifest)
        for _ in range(2):
            self.assertEqual(self.cli("verify", session, expected=2)["status"], "invalid_run")

    def test_witness_mutation_is_invalid(self):
        session = self.deploy()
        write_json(self.root / session / "witness.json", {})
        self.assertEqual(self.cli("verify", session, expected=2)["status"], "invalid_run")

    def test_launch_gate_eof_exits_without_starting_service(self):
        root = Path(self.tmp.name)
        run = subprocess.run([sys.executable, str(Path(__file__).with_name("lab.py")), "serve",
                              "--database", str(root / "unused.sqlite"), "--config", str(root / "absent.json"),
                              "--ready", str(root / "unused-ready.json"), "--start-gate"],
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse((root / "unused-ready.json").exists())


if __name__ == "__main__":
    unittest.main()
