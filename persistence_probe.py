#!/usr/bin/env python3
"""Bounded sync-boundary persistence model; not a physical power-cut test."""
import argparse
import concurrent.futures
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import lab
from lab import Fixture, Service, write_json
from storage_probe import snapshot

NAMES = ('queue.sqlite', 'queue.sqlite-journal')
JOB = {'id': 'offered-1', 'payload': 'same payload across recovery'}
BASE = ('baseline-0', 'already completed')
ROOT = Path(__file__).resolve().parent
MODEL = {
    'version': 'sync-shadow/v1',
    'file_sync': 'successful fsync/fdatasync atomically persists all current file bytes and length',
    'directory_sync': 'successful directory fsync atomically persists the two tracked names',
    'unsynchronized_data': 'all changes since the last file sync are discarded',
    'unsynchronized_names': 'all name changes since the last directory sync are discarded',
    'cuts': 'after each intercepted mutation/sync, before transaction, and after observed completion',
    'initial_state': 'parent-provisioned durable database, no journal; one transaction per failed lifetime',
    'not_modeled': ['partial sync', 'torn sectors', 'background writeback', 'arbitrary write reordering',
                    'concurrent transactions', 'WAL', 'multiple journal generations',
                    'operator manifest persistence', 'physical hardware'],
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root, library):
    for name in ('live', 'shadow', 'metadata'):
        (root / name).mkdir()
    environment = {'LD_PRELOAD': str(library), 'OPSIM_PERSIST_LIVE': str(root / 'live'),
                   'OPSIM_PERSIST_SHADOW': str(root / 'shadow'),
                   'OPSIM_PERSIST_ARM': str(root / 'metadata' / 'armed'),
                   'OPSIM_PERSIST_AUDIT': str(root / 'metadata' / 'events.jsonl'),
                   'OPSIM_PERSIST_SETTINGS': str(root / 'metadata' / 'settings.json'),
                   'OPSIM_PERSIST_REACHED': str(root / 'metadata' / 'reached')}
    return environment


def seed_shadow(root):
    # Parent-owned initial state is durable by model definition, before workload.
    for name in NAMES:
        source = root / 'live' / name
        if source.exists():
            shutil.copyfile(source, root / 'shadow' / name)
    (root / 'shadow' / 'names').write_text(''.join(n + '\n' for n in NAMES if (root / 'live' / n).exists()))


def restore(root):
    recovered = root / 'recovered'
    recovered.mkdir()
    names = (root / 'shadow' / 'names').read_text().splitlines()
    if len(set(names)) != len(names) or any(n not in NAMES for n in names):
        raise RuntimeError('invalid shadow namespace')
    for name in names:
        source = root / 'shadow' / name
        if source.exists():
            shutil.copyfile(source, recovered / name)
        else:
            (recovered / name).write_bytes(b'')
    return recovered


def events(root):
    p = root / 'metadata' / 'events.jsonl'
    result = [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []
    if [e['seq'] for e in result] != list(range(1, len(result) + 1)):
        raise RuntimeError('incomplete model event sequence')
    return result


def wait_for(predicate, process, seconds=5):
    deadline = time.monotonic() + seconds
    while not predicate():
        if process.poll() is not None:
            raise RuntimeError('helper exited before boundary: ' + str(process.returncode))
        if time.monotonic() >= deadline:
            raise RuntimeError('model boundary deadline exceeded')
        time.sleep(.005)


def kill(process):
    process.kill()
    if process.wait(timeout=5) != -signal.SIGKILL:
        raise RuntimeError('owned helper was not killed at boundary')


def image(directory):
    return {name: {'bytes': (directory / name).stat().st_size, 'sha256': digest(directory / name)}
            for name in NAMES if (directory / name).exists()}


def calibrate_child(action, root):
    database = root / 'live' / NAMES[0]
    journal = root / 'live' / NAMES[1]
    directory = os.open(root / 'live', os.O_RDONLY | os.O_DIRECTORY)
    try:
        if action in ('unsynced-write', 'synced-write', 'unsynced-truncate'):
            fd = os.open(database, os.O_RDWR)
            try:
                if action == 'unsynced-truncate':
                    os.ftruncate(fd, 1)
                else:
                    os.pwrite(fd, b'NEW', 0)
                if action == 'synced-write':
                    os.fsync(fd)
            finally:
                os.close(fd)
        elif action in ('new-file-without-directory-sync', 'new-file-with-directory-sync'):
            fd = os.open(journal, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            try:
                os.write(fd, b'journal')
                os.fsync(fd)
            finally:
                os.close(fd)
            if action.endswith('with-directory-sync'):
                os.fsync(directory)
        elif action in ('unlink-without-directory-sync', 'unlink-with-directory-sync'):
            database.unlink()
            if action.endswith('with-directory-sync'):
                os.fsync(directory)
        elif action == 'outside-scope':
            fd = os.open(root / 'metadata' / 'outside', os.O_CREAT | os.O_RDWR, 0o600)
            try:
                os.write(fd, b'outside')
                os.fsync(fd)
            finally:
                os.close(fd)
        else:
            raise ValueError(action)
    finally:
        os.close(directory)
    (root / 'metadata' / 'complete').touch()
    # Parent owns our lifetime. No cleanup/close operation can add durability.
    signal.pause()


def calibrate(root, library):
    cases = []
    expected = {
        'unsynced-write': {NAMES[0]: b'OLD'},
        'synced-write': {NAMES[0]: b'NEW'},
        'unsynced-truncate': {NAMES[0]: b'OLD'},
        'new-file-without-directory-sync': {NAMES[0]: b'OLD'},
        'new-file-with-directory-sync': {NAMES[0]: b'OLD', NAMES[1]: b'journal'},
        'unlink-without-directory-sync': {NAMES[0]: b'OLD'},
        'unlink-with-directory-sync': {},
        'outside-scope': {NAMES[0]: b'OLD'},
    }
    for action, wanted in expected.items():
        case_root = root / action
        case_root.mkdir()
        env = prepare(case_root, library)
        (case_root / 'live' / NAMES[0]).write_bytes(b'OLD')
        seed_shadow(case_root)
        (case_root / 'metadata' / 'armed').touch()
        with open(case_root / 'metadata' / 'child.log', 'w') as log:
            child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '_calibrate', action, str(case_root)],
                                     stdout=log, stderr=log, env={'PATH': os.defpath, **env})
            try:
                wait_for(lambda: (case_root / 'metadata' / 'complete').exists(), child)
                kill(child)
                live = {n: (case_root / 'live' / n).read_bytes() for n in NAMES if (case_root / 'live' / n).exists()}
                recovered = restore(case_root)
                actual = {n: (recovered / n).read_bytes() for n in NAMES if (recovered / n).exists()}
                trace = events(case_root)
                checks = {'declared_state_reconstructed': actual == wanted,
                          'interception_observed_or_outside_scope': bool(trace) if action != 'outside-scope' else not trace}
                if action in ('unsynced-write', 'unsynced-truncate', 'unlink-without-directory-sync'):
                    checks['model_differs_from_live_after_sigkill'] = live != actual
                cases.append({'name': action, 'status': 'executed', 'checks': checks,
                              'passed': all(checks.values()), 'live': {n: b.hex() for n, b in live.items()},
                              'reconstructed': {n: b.hex() for n, b in actual.items()}, 'events': trace})
            finally:
                if child.poll() is None:
                    kill(child)
    return cases


class PersistenceFixture(Fixture):
    def __init__(self, root, environment):
        super().__init__(root)
        self.environment = environment

    def start(self):
        original = subprocess.Popen

        def spawn(*args, **kwargs):
            command = list(args[0])
            command[1] = str(Path(__file__).resolve())
            kwargs['env'] = {**kwargs.get('env', {}), **self.environment}
            return original(command, *args[1:], **kwargs)

        with patch('lab.subprocess.Popen', side_effect=spawn):
            super().start()


def serve_child(args):
    original = lab.storage_connect
    profile = os.environ['OPSIM_PERSIST_PROFILE']
    if profile not in ('EXTRA', 'FULL', 'OFF'):
        raise RuntimeError('unknown storage control')

    def connect(*a, **kw):
        conn = original(*a, **kw)
        # Force the declared modeled I/O surface; do not silently cover mmap/WAL.
        conn.execute('PRAGMA mmap_size=0')
        if conn.execute('PRAGMA mmap_size').fetchone()[0] != 0:
            raise RuntimeError('could not disable mmap for model')
        if profile != 'EXTRA':
            conn.execute('PRAGMA synchronous=' + profile)
        expected = {'EXTRA': 3, 'FULL': 2, 'OFF': 0}[profile]
        if conn.execute('PRAGMA synchronous').fetchone()[0] != expected:
            raise RuntimeError('unexpected synchronization policy')
        path = os.environ.get('OPSIM_PERSIST_SETTINGS')
        if path and not Path(path).exists():
            write_json(path, {name: conn.execute('PRAGMA ' + name).fetchone()[0]
                              for name in ('synchronous', 'journal_mode', 'mmap_size', 'page_size', 'busy_timeout')})
        return conn

    lab.storage_connect = connect
    lab.serve(args)


def run_case(root, library, phase, profile, cut):
    environment = prepare(root, library)
    environment['OPSIM_PERSIST_PROFILE'] = profile
    environment['OPSIM_PERSIST_CUT'] = str(cut) if isinstance(cut, int) else '0'
    fixture = PersistenceFixture(root / 'metadata', environment)
    fixture.database = root / 'live' / NAMES[0]
    fixture.configure(paused=True)
    Service(str(fixture.database), fixture.config_path)
    with contextlib.closing(sqlite3.connect(fixture.database)) as conn:
        conn.execute('INSERT INTO jobs(job_id,payload,done) VALUES (?,?,1)', BASE)
        conn.execute('INSERT INTO effects(job_id,payload) VALUES (?,?)', BASE)
        conn.commit()
    initial_ack = None
    if phase == 'worker':
        # Establish the pending operation through the actual HTTP interface,
        # before declaring its bytes/name durable as the model's initial state.
        fixture.start()
        try:
            status, body = fixture.request('/jobs', JOB)
            initial_ack = {'status': status, 'body': body}
            if status != 202:
                raise RuntimeError('initial pending operation was not acknowledged')
        finally:
            fixture.stop()
    seed_shadow(root)
    witness = {'baseline': {'id': BASE[0], 'payload': BASE[1]}, 'offered': JOB,
               'acknowledged_before_failure': phase == 'worker', 'initial_http_ack': initial_ack,
               'http_response': None}
    request_error = None
    executor = None
    try:
        fixture.start()
        (root / 'metadata' / 'armed').touch()
        if cut != 'before':
            if phase == 'acceptance':
                executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                future = executor.submit(fixture.request, '/jobs', JOB)
                if isinstance(cut, int):
                    wait_for(lambda: (root / 'metadata' / 'reached').exists(), fixture.process)
                else:
                    status, body = future.result(timeout=5)
                    witness['http_response'] = {'status': status, 'body': body}
                    witness['acknowledged_before_failure'] = status == 202
                    if status != 202:
                        raise RuntimeError('uninterrupted request did not return 202')
            else:
                fixture.configure(paused=False)
                if isinstance(cut, int):
                    wait_for(lambda: (root / 'metadata' / 'reached').exists(), fixture.process)
                else:
                    deadline = time.monotonic() + 5
                    while fixture.request('/status')[1]['pending']:
                        if time.monotonic() > deadline:
                            raise RuntimeError('worker completion deadline')
                        time.sleep(.005)
        # Witness belongs to the parent, outside the modeled failed directory.
        write_json(root / 'metadata' / 'witness.json', witness)
        kill(fixture.process)
        if executor:
            try:
                status, body = future.result(timeout=5)
                witness['http_response'] = {'status': status, 'body': body}
                witness['acknowledged_before_failure'] = status == 202
            except Exception as error:
                request_error = type(error).__name__ + ': ' + str(error)
            executor.shutdown(wait=True)
            executor = None
        write_json(root / 'metadata' / 'witness.json', witness)
        trace = events(root)
        settings = json.loads((root / 'metadata' / 'settings.json').read_text())
        if isinstance(cut, int) and (len(trace) != cut or not (root / 'metadata' / 'reached').exists()):
            raise RuntimeError('requested cut did not occur')
        fixture.stop()
        live_image = image(root / 'live')
        recovered = restore(root)
        reconstructed_image = image(recovered)
        before = snapshot(recovered / NAMES[0])  # SQLite hot-journal recovery BEFORE any replay.
        expected_base_job = [BASE[0], BASE[1], 1]
        expected_base_effect = list(BASE)
        target_jobs = [r for r in before['jobs'] if r[0] == JOB['id']]
        target_effects = [r for r in before['effects'] if r[0] == JOB['id']]
        expected_target = [JOB['id'], JOB['payload']]
        checks = {
            'integrity_before_replay': before['integrity_check'] == ['ok'],
            'historical_completed_work_preserved': expected_base_job in before['jobs'] and expected_base_effect in before['effects'],
            'acknowledged_work_present_before_replay': not witness['acknowledged_before_failure'] or bool(target_jobs),
            'target_atomic_before_replay': (not target_jobs and not target_effects) or
                (len(target_jobs) == 1 and target_jobs[0][:2] == expected_target and
                 ((target_jobs[0][2] == 0 and not target_effects) or
                  (target_jobs[0][2] == 1 and target_effects == [expected_target]))),
        }
        if phase == 'worker' and cut == 'after':
            checks['observed_completion_survives'] = target_jobs == [[JOB['id'], JOB['payload'], 1]] and target_effects == [expected_target]
        fixture.database = recovered / NAMES[0]
        # Recovery uses the real backend, not the shadow model. Its outcome is
        # separate from the pre-replay durability check above.
        fixture.environment = {'OPSIM_PERSIST_PROFILE': 'EXTRA'}
        fixture.configure(paused=False)
        fixture.start()
        retry, _ = fixture.request('/jobs', JOB)
        conflict, _ = fixture.request('/jobs', {'id': JOB['id'], 'payload': 'conflict'})
        fixture.wait_for_effects(2, budget=3)
        fixture.stop()
        after = snapshot(fixture.database)
        checks['same_id_retry_accepted'] = retry == 202
        checks['conflicting_retry_rejected'] = conflict == 409
        checks['exact_history_after_recovery'] = after == {
            'jobs': [expected_base_job, [JOB['id'], JOB['payload'], 1]],
            'effects': [expected_base_effect, expected_target], 'integrity_check': ['ok']}
        return {'status': 'executed', 'phase': phase, 'profile': profile, 'cut': cut,
                'storage_settings_readback': settings,
                'witness': witness, 'transport_error_at_cut': request_error, 'events': trace,
                'live_image_after_sigkill': live_image, 'reconstructed_image_before_sqlite_recovery': reconstructed_image,
                'before_any_replay': before, 'after_recovery_and_retry': after,
                'checks': checks, 'contract_pass': all(checks.values())}
    except Exception as error:
        return {'status': 'invalid_run', 'phase': phase, 'profile': profile, 'cut': cut,
                'error': type(error).__name__ + ': ' + str(error),
                'events': events(root), 'witness': witness,
                'logs': {p.name: p.read_text() for p in (root / 'metadata').glob('*.log')},
                'contract_pass': None}
    finally:
        if fixture.process is not None and fixture.process.poll() is None:
            kill(fixture.process)
        fixture.stop()
        if executor:
            executor.shutdown(wait=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    if output.exists():
        parser.error('output exists; choose a new filename')
    report = {'schema': 'opsim-persistence-model/v1', 'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'model': MODEL, 'physical_power_loss_tested': False, 'independent_review_completed': False,
              'environment': {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
                              'kernel': platform.release(), 'system': platform.system(), 'architecture': platform.machine()},
              'source_sha256': {n: digest(ROOT / n) for n in ('lab.py', 'storage.py', 'persistence_probe.py', 'faults/persistence_model.c')},
              'cases': []}
    try:
        if sys.platform != 'linux' or platform.machine() != 'x86_64':
            raise RuntimeError('this syscall interposer requires Linux x86_64')
        with tempfile.TemporaryDirectory(prefix='opsim-persist-') as temp:
            root = Path(temp)
            library = root / 'model.so'
            command = ['cc', '-shared', '-fPIC', '-O2', '-Wall', '-Wextra', '-Werror', '-pthread',
                       str(ROOT / 'faults/persistence_model.c'), '-o', str(library)]
            build = subprocess.run(command, capture_output=True, text=True, timeout=30)
            report['build'] = {'command': command, 'exit_code': build.returncode,
                               'stdout': build.stdout, 'stderr': build.stderr,
                               'compiler': subprocess.run(['cc', '--version'], capture_output=True, text=True, timeout=5).stdout}
            if build.returncode:
                raise RuntimeError('model compilation failed')
            report['interposer_sha256'] = digest(library)
            calibration_root = root / 'calibration'
            calibration_root.mkdir()
            report['calibration'] = calibrate(calibration_root, library)
            if not all(c['passed'] for c in report['calibration']):
                raise RuntimeError('persistence model calibration failed')
            for phase in ('acceptance', 'worker'):
                case_root = root / (phase + '-trace')
                case_root.mkdir()
                reference = run_case(case_root, library, phase, 'EXTRA', 'after')
                reference['expected_contract_pass'] = True
                report['cases'].append(reference)
                if reference['status'] != 'executed':
                    raise RuntimeError('reference execution invalid: ' + reference['error'])
                trace = reference['events']
                required = {('pwrite', NAMES[0]), ('pwrite', NAMES[1]),
                            ('file_sync', NAMES[0]), ('file_sync', NAMES[1]),
                            ('directory_sync', '.'), ('unlink', NAMES[1])}
                if not required <= {(e['op'], e['file']) for e in trace}:
                    raise RuntimeError('unsupported/unobserved SQLite I/O surface')
                for cut in ['before', *range(1, len(trace) + 1)]:
                    case_root = root / (phase + '-cut-' + str(cut))
                    case_root.mkdir()
                    case = run_case(case_root, library, phase, 'EXTRA', cut)
                    case['expected_contract_pass'] = True
                    report['cases'].append(case)
                    if case['status'] != 'executed':
                        raise RuntimeError('cut execution invalid: ' + case['error'])
                    if case['events'] != trace[:len(case['events'])]:
                        raise RuntimeError('event trace diverged from declared reference prefix')
                    print(phase, cut, case['contract_pass'], flush=True)
            # Prespecified controls: OFF loses unsynced data; FULL can resurrect
            # an unlinked journal because this model discards unsynced deletion.
            for profile in ('OFF', 'FULL'):
                case_root = root / ('unsafe-' + profile.lower() + '-after-ack')
                case_root.mkdir()
                control = run_case(case_root, library, 'acceptance', profile, 'after')
                control['expected_contract_pass'] = False
                report['cases'].append(control)
                if control['status'] != 'executed':
                    raise RuntimeError('control execution invalid: ' + control['error'])
                if profile == 'OFF' and any(e['op'] in ('file_sync', 'directory_sync') for e in control['events']):
                    raise RuntimeError('OFF control unexpectedly synchronized')
        report['status'] = 'executed'
        report['passed'] = all(c['status'] == 'executed' and c['contract_pass'] == c['expected_contract_pass']
                             for c in report['cases'])
    except Exception as error:
        report.update(status='invalid_run', passed=False, error=type(error).__name__ + ': ' + str(error))
    write_json(output, report)
    print(json.dumps({'status': report['status'], 'passed': report['passed'], 'cases': len(report['cases']),
                      'calibrations': len(report.get('calibration', [])), 'error': report.get('error'),
                      'physical_power_loss_tested': False}))
    return 0 if report['passed'] else (2 if report['status'] == 'invalid_run' else 1)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '_calibrate':
        calibrate_child(sys.argv[2], Path(sys.argv[3]))
    elif len(sys.argv) > 1 and sys.argv[1] == 'serve':
        p = argparse.ArgumentParser()
        p.add_argument('serve')
        p.add_argument('--database', required=True)
        p.add_argument('--config', required=True)
        p.add_argument('--ready', required=True)
        serve_child(p.parse_args())
    else:
        raise SystemExit(main())
