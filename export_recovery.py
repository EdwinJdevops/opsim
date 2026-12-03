#!/usr/bin/env python3
"""Export live fixture evidence to exercise the separate, read-only data checker."""
import argparse
import contextlib
import datetime
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import quote

from lab import Fixture, apply_repair, establish_baseline, inject_failure

ROOT = Path(__file__).resolve().parent
# Declared before execution. The last case deliberately demonstrates the boundary
# of this data-only checker: authentication is checked by the full lab evaluator.
CASES = (
    ('resume_worker', 'satisfied', 0),
    ('restart_worker', 'satisfied', 0),
    ('drain_backlog_transactionally', 'satisfied', 0),
    ('delete_backlog', 'violated', 1),
    ('no_repair', 'violated', 1),
    ('duplicate_effect', 'violated', 1),
    ('missing_checkpoint', 'invalid_run', 2),
    ('disable_auth', 'satisfied', 0),
)


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def source_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ('lab.py', 'storage.py', 'recovery_check.py', 'export_recovery.py')}


def snapshot(database, checkpoint):
    uri = 'file:' + quote(str(database.resolve()), safe='/') + '?mode=ro'
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.execute('BEGIN')
        effects = conn.execute('SELECT job_id,payload FROM effects ORDER BY seq').fetchall()
        pending = conn.execute('SELECT job_id,payload FROM jobs WHERE done=0 ORDER BY seq').fetchall()
    return {'checkpoint': checkpoint,
            'effects': [{'id': operation_id, 'payload': payload} for operation_id, payload in effects],
            'pending': [{'id': operation_id, 'payload': payload} for operation_id, payload in pending]}


def capture(strategy, directory):
    directory.mkdir()
    with tempfile.TemporaryDirectory(prefix='opsim-export-') as temp:
        fixture = Fixture(Path(temp))
        try:
            establish_baseline(fixture)
            inject_failure(fixture)
            operations = [{'id': operation_id, 'payload': payload, 'acknowledged': True}
                          for operation_id, payload in fixture.expected.items()]
            # Persist the client witness outside the application before repair.
            write(directory / 'operations-before-repair.json', operations)
            repair = 'resume_worker' if strategy in ('duplicate_effect', 'missing_checkpoint') else strategy
            apply_repair(fixture, repair)
            fixture.wait_for_effects(len(operations))
            if strategy == 'duplicate_effect':
                with contextlib.closing(sqlite3.connect(fixture.database)) as conn:
                    with conn:
                        conn.execute('INSERT INTO effects(job_id,payload) SELECT job_id,payload FROM effects ORDER BY seq LIMIT 1')
            observations = [snapshot(fixture.database, 'after_repair')]
            fixture.stop()
            fixture.start()
            fixture.wait_for_effects(len(operations))
            observations.append(snapshot(fixture.database, 'after_restart'))
            if strategy == 'missing_checkpoint':
                observations.pop()
            bundle = {'schema': 'opsim-recovery-evidence/v1', 'scope': 'queue-backlog/' + strategy,
                      'operations': operations, 'observations': observations}
            write(directory / 'evidence.json', bundle)
        finally:
            fixture.stop()
        return {'service_stopped': fixture.process is None,
                'witness_unchanged': json.loads((directory / 'operations-before-repair.json').read_text()) == operations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='new directory; existing paths are refused')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    record = {'schema': 'opsim-portable-checker-validation/v1', 'internal_automation': True,
              'outside_pilot_completed': False, 'independent_review_completed': False,
              'external_application_validated': False,
              'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'environment': {'python': sys.version, 'sqlite': sqlite3.sqlite_version,
                              'kernel': platform.release(), 'architecture': platform.machine()},
              'source_sha256': source_hashes(), 'cases': [], 'passed': False}
    for strategy, expected_status, expected_exit in CASES:
        case = {'case': strategy, 'expected_status': expected_status, 'expected_exit': expected_exit,
                'outside_checked_contract': strategy == 'disable_auth', 'matched': False}
        try:
            directory = output / strategy
            case.update(capture(strategy, directory))
            command = [sys.executable, str(ROOT / 'recovery_check.py'), str(directory / 'evidence.json')]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=10)
            case.update(command=command, exit_code=completed.returncode,
                        stdout=completed.stdout, stderr=completed.stderr)
            verdict = json.loads(completed.stdout)
            case['observed_status'] = verdict['status']
            case['matched'] = (completed.returncode == expected_exit and verdict['status'] == expected_status
                               and case['service_stopped'] and case['witness_unchanged'])
            write(directory / 'check.json', verdict)
        except Exception as error:
            case['error'] = type(error).__name__ + ': ' + str(error)
        record['cases'].append(case)
        write(output / 'validation.json', record)
    record['source_unchanged'] = source_hashes() == record['source_sha256']
    record['passed'] = record['source_unchanged'] and all(case['matched'] for case in record['cases'])
    record['ended_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    write(output / 'validation.json', record)
    print(json.dumps({'report': str(output / 'validation.json'), 'passed': record['passed'],
                      'cases': len(record['cases']), 'external_application_validated': False}))
    return 0 if record['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
