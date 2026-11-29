#!/usr/bin/env python3
"""Reproduce frozen recorder cleanup failures and compare the current recorder."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from lab import write_json
from opsim import owned_pidfd, stop_owned

ROOT = Path(__file__).resolve().parent
SOURCES = ('lab.py', 'storage.py', 'opsim.py', 'trial_capture.py')


def case(revision, mutation):
    with tempfile.TemporaryDirectory(prefix='opsim-recorder-compare-') as temp:
        root = Path(temp)
        code = root / 'code'
        code.mkdir()
        for name in SOURCES:
            source = ROOT / name
            if revision == 'frozen' and name == 'trial_capture.py':
                source = ROOT / 'audit' / 'trial-capture-v1' / name
            shutil.copyfile(source, code / name)
        captured_hashes = {name: hashlib.sha256((code / name).read_bytes()).hexdigest() for name in SOURCES}
        output = root / 'capture'
        command = [sys.executable, str(code / 'trial_capture.py'), '--output', str(output),
                   '--participant', 'INTERNAL CLEANUP AUDIT - NOT OUTSIDE HUMAN']
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        identity = None
        try:
            initial = json.loads(child.stdout.readline())
            child.stdin.write('deploy queue-backlog\n')
            child.stdin.flush()
            deployment = json.loads(child.stdout.readline())
            if deployment['exit_code'] != 0:
                raise RuntimeError('deployment invalid: ' + str(deployment))
            session = json.loads(deployment['stdout'])['session']
            path = output / 'state' / session / 'session.json'
            identity = dict(json.loads(path.read_text())['process'])
            if mutation == 'remove-storage-source':
                (code / 'storage.py').unlink()
            elif mutation == 'changed-cli-source':
                (code / 'opsim.py').write_text("raise RuntimeError('controlled changed-source test')\n")
            else:
                raise ValueError(mutation)
            child.stdin.write('finish\n')
            child.stdin.flush()
            child.stdin.close()
            # communicate handles the deadline while the child owns a service;
            # close stdin above, then detach it to avoid flushing a closed pipe.
            child.stdin = None
            stdout, stderr = child.communicate(timeout=20)
            trial = json.loads((output / 'trial.json').read_text())
            with owned_pidfd(identity) as fd:
                alive = fd is not None
            final = json.loads(path.read_text())
            fixed = (child.returncode == 2 and trial.get('status') == 'invalid_run'
                     and trial.get('source_unchanged_at_end') is False
                     and bool(trial.get('error')) and trial.get('outside_gate_closed') is False
                     and trial.get('recorder_cleanup', [{}])[0].get('exit_code') == 0
                     and not alive and final['process'] is None and final['state'] == 'destroyed')
            if mutation == 'remove-storage-source':
                fixed = fixed and 'storage.py' in trial.get('source_read_errors', {})
            expected_fixed = revision == 'current'
            expected_matched = fixed if expected_fixed else alive and not fixed
            return {'revision': revision, 'mutation': mutation, 'status': 'executed',
                    'source_sha256': captured_hashes, 'command': command,
                    'initial_output': initial, 'deployment': deployment,
                    'recorder_exit_code': child.returncode, 'stdout': stdout, 'stderr': stderr,
                    'trial_report': trial, 'owned_service_alive_after_recorder_exit': alive,
                    'expected_cleanup_contract_pass': expected_fixed, 'observed_cleanup_contract_pass': fixed,
                    'expectation_matched': expected_matched,
                    'audit_driver_final_cleanup': 'stop_owned with original captured identity'}
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
            if identity:
                stop_owned(identity)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output exists; preserve it and choose a new report filename')
    cases = []
    for revision in ('frozen', 'current'):
        for mutation in ('remove-storage-source', 'changed-cli-source'):
            try:
                result = case(revision, mutation)
            except Exception as error:
                result = {'revision': revision, 'mutation': mutation, 'status': 'invalid_run',
                          'expectation_matched': False, 'error': type(error).__name__ + ': ' + str(error)}
            cases.append(result)
            print(revision, mutation, result['status'], result['expectation_matched'], flush=True)
    report = {'schema': 'opsim-recorder-cleanup-audit/v1',
              'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'scope': 'trusted-local source mutation during an internally scripted pilot; no independent human result',
              'cases': cases, 'passed': all(c['status'] == 'executed' and c['expectation_matched'] for c in cases),
              'outside_gate_closed': False}
    write_json(args.output, report)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
