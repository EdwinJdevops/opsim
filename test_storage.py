"""Storage failures must preserve work and never manufacture acceptance."""
import contextlib
import errno
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from lab import Fixture, Service
from storage import connect


class StorageTests(unittest.TestCase):
    def test_receipt_retry_cannot_acknowledge_while_directory_sync_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            service = Service(str(fixture.database), fixture.config_path)
            job = {"id": "receipt", "payload": "same"}
            self.assertEqual(service.accept(job, fixture.cfg)[0], 202)
            with patch("storage.os.fsync", side_effect=OSError(errno.EIO, "injected directory sync failure")):
                status, body = service.accept(job, fixture.cfg)
            self.assertEqual(status, 503)
            self.assertEqual(body["outcome"], "indeterminate")
            self.assertEqual(body["storage_error"]["os_errno"], errno.EIO)
            self.assertEqual(service.accept(job, fixture.cfg)[0], 202)

    def test_explicit_profile_on_each_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.sqlite"
            for initialize in (True, False):
                with contextlib.closing(connect(path, initialize=initialize)) as conn:
                    self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "delete")
                    self.assertEqual(conn.execute("PRAGMA synchronous").fetchone()[0], 3)
                    self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 3000)
                    self.assertEqual(conn.isolation_level, "DEFERRED")
                    if hasattr(conn, "autocommit"):
                        self.assertEqual(conn.autocommit, sqlite3.LEGACY_TRANSACTION_CONTROL)

    def test_lock_timeout_is_visible_and_worker_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            fixture.configure(paused=True)
            try:
                fixture.start()
                fixture.submit("accepted", "preserved")
                with contextlib.closing(sqlite3.connect(fixture.database)) as holder:
                    holder.execute("BEGIN IMMEDIATE")
                    fixture.configure(paused=False)
                    deadline = time.monotonic() + 6
                    while True:
                        status, health = fixture.request("/health")
                        if health["worker"]["state"] == "blocked":
                            break
                        if time.monotonic() >= deadline:
                            self.fail("worker did not report its lock timeout")
                        time.sleep(0.05)
                    self.assertEqual(status, 200)
                    self.assertTrue(health["process_alive"])
                    self.assertEqual(health["worker"]["last_error"]["sqlite_name"], "SQLITE_BUSY")
                    holder.rollback()
                fixture.wait_for_effects(1, budget=3)
                self.assertTrue(all(fixture.checks()[0].values()))
                self.assertEqual(fixture.request("/health")[1]["worker"]["state"], "running")
            finally:
                fixture.stop()

    def test_capacity_full_returns_503_and_accepted_work_recovers(self):
        # max_page_count produces SQLite's actual SQLITE_FULL without filling
        # the host filesystem. This does not test physical-device ENOSPC.
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            fixture.configure(paused=True)
            try:
                fixture.start()
                with contextlib.closing(sqlite3.connect(fixture.database)) as conn:
                    pages = conn.execute("PRAGMA page_count").fetchone()[0]
                fixture.configure(max_pages=pages)
                accepted = []
                for index in range(100):
                    job = {"id": "capacity-" + str(index), "payload": "x" * 256}
                    status, body = fixture.request("/jobs", job)
                    if status == 503:
                        self.assertEqual(body["storage_error"]["sqlite_name"], "SQLITE_FULL")
                        failed_id = job["id"]
                        break
                    self.assertEqual(status, 202)
                    fixture.expected[job["id"]] = job["payload"]
                    accepted.append(job["id"])
                else:
                    self.fail("bounded capacity was not exhausted")
                self.assertTrue(accepted)
                with contextlib.closing(sqlite3.connect(fixture.database)) as conn:
                    self.assertIsNone(conn.execute("SELECT job_id FROM jobs WHERE job_id=?", (failed_id,)).fetchone())
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], len(accepted))
                fixture.configure(max_pages=None, paused=False)
                fixture.wait_for_effects(len(accepted), budget=3)
                self.assertTrue(all(fixture.checks()[0].values()))
                fixture.submit("after-capacity-release", "new work")
                fixture.wait_for_effects(len(accepted) + 1, budget=3)
                self.assertTrue(all(fixture.checks()[0].values()))
            finally:
                fixture.stop()


if __name__ == "__main__":
    unittest.main()
