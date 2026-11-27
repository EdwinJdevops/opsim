"""Independent mutations of the stored observations exercise the evaluator."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import urllib.error

from lab import Fixture, SCHEMA, apply_repair, run_case
from unittest.mock import patch


class ResponseCleanupTests(unittest.TestCase):
    def test_http_error_body_closed_after_parsing(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            fixture.url = "http://127.0.0.1:1"
            for status in (401, 409):
                with self.subTest(status=status):
                    body = io.BytesIO(b'{"error":"rejected"}')
                    error = urllib.error.HTTPError(fixture.url, status, "rejected", {}, body)
                    with patch("lab.urllib.request.urlopen", side_effect=error):
                        self.assertEqual(fixture.request("/jobs"), (status, {"error": "rejected"}))
                    self.assertTrue(body.closed)

    def test_http_error_body_closed_when_parsing_raises(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            fixture.url = "http://127.0.0.1:1"
            body = io.BytesIO(b'not-json')
            error = urllib.error.HTTPError(fixture.url, 401, "rejected", {}, body)
            with patch("lab.urllib.request.urlopen", side_effect=error):
                with self.assertRaises(json.JSONDecodeError):
                    fixture.request("/jobs")
            self.assertTrue(body.closed)


class OracleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.fixture = Fixture(Path(self.temp.name))
        self.fixture.expected = {"accepted-a": "payload-a", "accepted-b": "payload-b"}
        self.mutate(SCHEMA)
        with contextlib.closing(sqlite3.connect(self.fixture.database)) as conn:
            with conn:
                conn.executemany("INSERT INTO effects(job_id,payload) VALUES (?,?)", self.fixture.expected.items())

    def mutate(self, sql):
        with contextlib.closing(sqlite3.connect(self.fixture.database)) as conn:
            conn.executescript(sql)
            conn.commit()

    def test_complete_history_accepted(self):
        self.assertTrue(all(self.fixture.checks()[0].values()))

    def test_missing_acknowledged_work_rejected(self):
        self.mutate("DELETE FROM effects WHERE job_id='accepted-a';")
        checks, detail = self.fixture.checks()
        self.assertFalse(checks["acknowledged_work_preserved"])
        self.assertEqual(detail["missing_ids"], ["accepted-a"])

    def test_repeated_effect_rejected(self):
        self.mutate("INSERT INTO effects(job_id,payload) VALUES ('accepted-a','payload-a');")
        self.assertFalse(self.fixture.checks()[0]["at_most_one_effect_per_id"])

    def test_wrong_payload_rejected(self):
        self.mutate("UPDATE effects SET payload='corrupt' WHERE job_id='accepted-a';")
        self.assertFalse(self.fixture.checks()[0]["payloads_preserved"])

    def test_unexpected_effect_rejected(self):
        self.mutate("INSERT INTO effects(job_id,payload) VALUES ('unsubmitted','surprise');")
        self.assertFalse(self.fixture.checks()[0]["no_unexpected_effects"])

    def test_outstanding_work_rejected(self):
        self.mutate("INSERT INTO jobs(job_id,payload) VALUES ('pending','work');")
        self.assertFalse(self.fixture.checks()[0]["backlog_drained"])

    def test_missing_database_fails_closed(self):
        self.fixture.database.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            self.fixture.checks()


class LifecycleTests(unittest.TestCase):
    def test_probe_does_not_restore_deleted_accepted_work(self):
        with tempfile.TemporaryDirectory() as temp:
            report = run_case("delete_backlog", Path(temp))
        self.assertFalse(report["recovery_contract_pass"])
        self.assertFalse(report["phase_checks"]["before_restart"]["prior_work_complete_before_active_probes"])
        replays = report["before_restart"]["historical_replays"]
        incident = [r for r in replays if r["id"].startswith("incident-")]
        self.assertEqual(len(incident), 5)
        self.assertTrue(all("skipped" in r for r in incident))
        self.assertEqual(sum(bool(r["job"] and r["job"]["id"].startswith("incident-"))
                             for r in report["operation_history"]), 5)

    def test_erased_historical_receipts_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            report = run_case("erase_completed_receipts", Path(temp))
        self.assertFalse(report["recovery_contract_pass"])
        self.assertFalse(report["phase_checks"]["before_restart"]["at_most_one_effect_per_id"])
        self.assertIn("baseline-0", report["before_restart"]["duplicate_ids"])

    def test_rewritten_historical_receipts_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            report = run_case("rewrite_completed_receipts", Path(temp))
        self.assertFalse(report["recovery_contract_pass"])
        self.assertFalse(report["phase_checks"]["before_restart"]["historical_same_payload_replays_accepted"])

    def test_authentication_regression_after_restart_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            report = run_case("auth_regresses_on_restart", Path(temp))
        self.assertTrue(report["checks"]["before_restart"])
        self.assertFalse(report["phase_checks"]["after_restart"]["unauthorized_request_rejected"])
        self.assertFalse(report["recovery_contract_pass"])

    def test_replay_regression_after_restart_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            report = run_case("deduplication_regresses_on_restart", Path(temp))
        self.assertTrue(report["checks"]["before_restart"])
        self.assertFalse(report["phase_checks"]["after_restart"]["conflicting_replay_rejected"])
        self.assertFalse(report["recovery_contract_pass"])

    def test_alternate_transactional_repair_accepted(self):
        with tempfile.TemporaryDirectory() as temp:
            report = run_case("drain_backlog_transactionally", Path(temp))
        self.assertTrue(report["recovery_contract_pass"])

    def test_raising_repair_stops_owned_process(self):
        fixtures = []
        original = Fixture.start

        def record(fixture):
            fixtures.append(fixture)
            return original(fixture)

        def fail(_fixture):
            raise RuntimeError("intentional repair failure")

        with tempfile.TemporaryDirectory() as temp, patch.object(Fixture, "start", record):
            with self.assertRaisesRegex(RuntimeError, "intentional repair failure"):
                run_case("custom", Path(temp), repair=fail)
        self.assertTrue(fixtures)
        self.assertTrue(all(f.process is None for f in fixtures))

    def test_unknown_strategy_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown strategy"):
            apply_repair(None, "misspelled-repair")


if __name__ == "__main__":
    unittest.main()
