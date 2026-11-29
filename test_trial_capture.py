"""Recorder failures must preserve evidence and respect process ownership."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from opsim import owned_pidfd, stop_owned
from trial_capture import run_command

ROOT = Path(__file__).resolve().parent


class TrialCaptureTests(unittest.TestCase):
    def run_trial(self, change=None, destroy=False):
        with tempfile.TemporaryDirectory(prefix='opsim-capture-test-') as temp:
            root = Path(temp)
            code = root / 'code'
            code.mkdir()
            for name in ('lab.py', 'storage.py', 'opsim.py', 'trial_capture.py'):
                shutil.copyfile(ROOT / name, code / name)
            output = root / 'capture'
            child = subprocess.Popen([sys.executable, str(code / 'trial_capture.py'),
                                      '--output', str(output), '--participant', 'INTERNAL REGRESSION'],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            identity = None
            try:
                json.loads(child.stdout.readline())
                child.stdin.write('deploy queue-backlog\n')
                child.stdin.flush()
                entry = json.loads(child.stdout.readline())
                self.assertEqual(entry['exit_code'], 0, entry)
                session = json.loads(entry['stdout'])['session']
                path = output / 'state' / session / 'session.json'
                manifest = json.loads(path.read_text())
                identity = dict(manifest['process'])
                if change == 'remove-source':
                    (code / 'storage.py').unlink()
                elif change == 'change-cli':
                    (code / 'opsim.py').write_text("raise RuntimeError('changed CLI must not run during cleanup')\n")
                elif change == 'stale-identity':
                    manifest['process']['start_ticks'] = 'not-the-original-start'
                    path.write_text(json.dumps(manifest))
                if destroy:
                    child.stdin.write('destroy ' + session + '\n')
                    child.stdin.flush()
                    result = json.loads(child.stdout.readline())
                    self.assertEqual(result['exit_code'], 0, result)
                child.stdin.write('finish\n')
                child.stdin.flush()
                child.stdin.close()
                stdout, stderr = child.stdout.read(), child.stderr.read()
                code_status = child.wait(timeout=20)
                report = json.loads((output / 'trial.json').read_text())
                with owned_pidfd(identity) as fd:
                    alive = fd is not None
                return code_status, report, alive, stdout, stderr
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream and not stream.closed:
                        stream.close()
                if identity:
                    stop_owned(identity)

    def test_missing_source_retains_invalid_record_and_cleans_up(self):
        status, record, alive, stdout, stderr = self.run_trial('remove-source')
        self.assertEqual(status, 2, stderr)
        self.assertEqual(record['status'], 'invalid_run')
        self.assertIn('storage.py', record['source_read_errors'])
        self.assertFalse(record['source_unchanged_at_end'])
        self.assertEqual(record['recorder_cleanup'][0]['exit_code'], 0)
        self.assertFalse(alive)
        self.assertFalse(record['outside_gate_closed'])

    def test_changed_cli_is_not_executed_for_cleanup(self):
        status, record, alive, stdout, stderr = self.run_trial('change-cli')
        self.assertEqual(status, 2, stderr)
        self.assertEqual(record['status'], 'invalid_run')
        self.assertFalse(record['source_unchanged_at_end'])
        self.assertEqual(record['recorder_cleanup'][0]['exit_code'], 0)
        self.assertNotIn('changed CLI must not run', stdout + stderr)
        self.assertFalse(alive)

    def test_stale_cleanup_identity_does_not_signal_process(self):
        status, record, alive, stdout, stderr = self.run_trial('stale-identity')
        self.assertEqual(status, 2, stderr)
        self.assertEqual(record['recorder_cleanup'][0]['exit_code'], 2)
        self.assertIn('different process', record['recorder_cleanup'][0]['error'])
        self.assertTrue(alive)
        self.assertEqual(record['status'], 'invalid_run')

    def test_participant_destroy_is_distinct_from_fallback(self):
        status, record, alive, stdout, stderr = self.run_trial(destroy=True)
        self.assertEqual(status, 0, stderr)
        self.assertEqual(record['status'], 'captured')
        self.assertEqual(record['recorder_cleanup'], [])
        self.assertEqual(record['sessions_not_destroyed_by_participant'], [])
        self.assertFalse(alive)
        self.assertFalse(record['outside_gate_closed'])

    def test_timeout_preserves_partial_stdout_and_stderr(self):
        command = [sys.executable, '-c',
                   "import os,time; os.write(1,b'partial-out\\xff'); os.write(2,b'partial-error'); time.sleep(20)"]
        result = run_command(command, timeout=.5)
        self.assertEqual(result['status'], 'invalid_run')
        self.assertIsNone(result['exit_code'])
        self.assertEqual(result['stdout'], 'partial-out\ufffd')
        self.assertEqual(result['stderr'], 'partial-error')
        self.assertEqual(result['stdout_sha256'], hashlib.sha256(b'partial-out\xff').hexdigest())
        self.assertEqual(result['stdout_bytes'], 12)

    def test_nonzero_command_exit_is_preserved(self):
        result = run_command([sys.executable, '-c', "print('failure-output'); raise SystemExit(7)"])
        self.assertEqual(result['status'], 'executed')
        self.assertEqual(result['exit_code'], 7)
        self.assertEqual(result['stdout'], 'failure-output\n')


if __name__ == '__main__':
    unittest.main()
