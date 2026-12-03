#!/usr/bin/env python3
"""Internal frozen-alpha check in a restricted filesystem/PID namespace.

Not a fresh OS, network sandbox, independent review or human usability result.
The host runner requires Linux, Git, bubblewrap and a complete Python runtime.
It preserves its fresh clone, logs and private session state under --output.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import sqlite3
import subprocess
import sys

TAG = 'v0.1.0-alpha.1'
COMMIT = 'b7c8b579029875c2a2d879276a0f0370d2c6846b'
REPOSITORY = 'https://github.com/EdwinJdevops/opsim.git'
SOURCES = ('lab.py', 'storage.py', 'opsim.py', 'trial_capture.py')


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def hashes(root):
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in SOURCES}


def execute(arguments, cwd, timeout=120):
    result = subprocess.run(arguments, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return {'arguments': arguments, 'exit_code': result.returncode,
            'stdout': result.stdout, 'stderr': result.stderr}


def inside():
    source, output = Path('/src'), Path('/results')
    before = hashes(source)
    record = {'schema': 'opsim-isolated-alpha-check/v1', 'internal_automation': True,
              'outside_pilot_completed': False, 'independent_review_completed': False,
              'fresh_operating_system': False, 'network_namespace_shared': True,
              'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'source_sha256': before, 'commands': [], 'passed': False,
              'environment': {'python': sys.version, 'sqlite': sqlite3.sqlite_version,
                              'kernel': platform.release(), 'architecture': platform.machine(),
                              'uid': os.getuid(), 'python_path': sys.path,
                              'pid_namespace': os.readlink('/proc/self/ns/pid'),
                              'home_initially_empty': not any(Path('/home/reviewer').iterdir()),
                              'runtime_site_packages_empty': not any(Path('/runtime/lib/python3.12/site-packages').iterdir()),
                              'host_workspace_visible': Path('/workspace').exists(),
                              'site_initialization_disabled': bool(sys.flags.no_site)}}
    sys.path.insert(0, str(source))
    from opsim import owned_pidfd, stop_owned
    session = None
    state = output / 'state'
    try:
        environment = record['environment']
        if (not environment['home_initially_empty'] or not environment['runtime_site_packages_empty']
                or environment['host_workspace_visible'] or not environment['site_initialization_disabled']):
            raise RuntimeError('isolation assertions failed')
        fd = os.pidfd_open(os.getpid())
        try:
            signal.pidfd_send_signal(fd, 0)
        finally:
            os.close(fd)
        tests = execute([sys.executable, '-S', '-m', 'unittest', '-v'], source)
        record['unit_tests'] = tests
        if tests['exit_code'] or not re.search(r'Ran 37 tests\b', tests['stderr']):
            raise RuntimeError('frozen alpha test suite did not pass all 37 tests')

        def cli(arguments, expected):
            entry = execute([sys.executable, '-S', str(source / 'opsim.py'),
                             '--state-dir', str(state), *arguments], source)
            entry.update(expected_exit=expected, matched=entry['exit_code'] == expected)
            record['commands'].append(entry)
            if not entry['matched']:
                raise RuntimeError('unexpected CLI result: ' + ' '.join(arguments))
            return json.loads(entry['stdout'])

        session = cli(['deploy', 'queue-backlog'], 0)['session']
        cli(['inspect', session], 0)
        cli(['verify', session], 1)
        cli(['configure', session, '--paused', 'false'], 0)
        cli(['restart', session], 0)
        cli(['verify', session], 0)
        cli(['debrief', session], 0)
        cli(['destroy', session], 0)
        cli(['destroy', session], 0)
        manifest = json.loads((state / session / 'session.json').read_text())
        record['participant_cleanup_automated'] = (manifest['state'] == 'destroyed'
                                                   and manifest['process'] is None)
        record['verification_reports'] = [json.loads(path.read_text()) for path in
                                           sorted((state / session).glob('verify-*.json'))]
        record['source_unchanged'] = hashes(source) == before
        record['passed'] = record['participant_cleanup_automated'] and record['source_unchanged']
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    finally:
        record['fallback_cleanup'] = []
        if state.exists():
            for path in state.glob('*/session.json'):
                try:
                    manifest = json.loads(path.read_text())
                    identity = manifest.get('process')
                    if identity:
                        with owned_pidfd(identity) as fd:
                            was_running = fd is not None
                        stop_owned(identity)
                        record['fallback_cleanup'].append({'session': path.parent.name,
                                                           'was_running': was_running, 'stopped': True})
                except Exception as error:
                    record['fallback_cleanup'].append({'session': path.parent.name,
                                                       'error': type(error).__name__ + ': ' + str(error)})
        if record['fallback_cleanup']:
            record['passed'] = False
        record['ended_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        write(output / 'validation.json', record)
    return 0 if record['passed'] else 1


def host(output):
    if sys.platform != 'linux' or sys.version_info[:2] != (3, 12):
        raise RuntimeError('this recorded harness is scoped to Linux and Python 3.12')
    output = output.resolve()
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    source = output / 'source'
    clone = execute(['git', 'clone', '--branch', TAG, '--depth', '1', REPOSITORY, str(source)], output)
    write(output / 'clone.json', clone)
    if clone['exit_code']:
        raise RuntimeError('clone failed; see clone.json')
    commit = execute(['git', 'rev-parse', 'HEAD'], source)
    status = execute(['git', 'status', '--porcelain'], source)
    if commit['exit_code'] or commit['stdout'].strip() != COMMIT or status['exit_code'] or status['stdout']:
        raise RuntimeError('fresh clone is not the clean frozen alpha commit')
    results = output / 'results'
    results.mkdir(mode=0o700)
    runtime = Path(sys.base_prefix).resolve()
    command = ['bwrap', '--unshare-user', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
               '--die-with-parent', '--new-session', '--ro-bind', '/usr', '/usr',
               '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
               '--ro-bind', str(runtime), '/runtime',
               '--tmpfs', '/runtime/lib/python3.12/site-packages',
               '--ro-bind', str(source), '/src', '--bind', str(results), '/results',
               '--ro-bind', str(Path(__file__).resolve()), '/check.py',
               '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--dir', '/home/reviewer',
               '--clearenv', '--setenv', 'HOME', '/home/reviewer',
               '--setenv', 'PATH', '/runtime/bin:/usr/bin',
               '--setenv', 'PYTHONDONTWRITEBYTECODE', '1', '--chdir', '/src',
               '--', '/runtime/bin/python3', '-S', '/check.py', '--inside']
    launch = {'schema': 'opsim-isolated-alpha-launch/v1', 'tag': TAG, 'commit': COMMIT,
              'checkout_clean_before': True, 'source_sha256': hashes(source),
              'harness_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'host_pid_namespace': os.readlink('/proc/self/ns/pid'),
              'bubblewrap_version': execute(['bwrap', '--version'], output),
              'limitations': ['host kernel and runtime reused; not a fresh OS',
                              'host network namespace shared; no network isolation claimed',
                              'host /usr and shared libraries mounted read-only',
                              'internally authored automation; not outside review'],
              'execution': execute(command, output, timeout=240)}
    launch['checkout_clean_after'] = not execute(['git', 'status', '--porcelain'], source)['stdout']
    if (results / 'validation.json').exists():
        result = json.loads((results / 'validation.json').read_text())
        launch['separate_pid_namespace'] = result['environment']['pid_namespace'] != launch['host_pid_namespace']
        launch['passed'] = (launch['execution']['exit_code'] == 0 and result['passed']
                            and launch['checkout_clean_after'] and launch['separate_pid_namespace']
                            and launch['source_sha256'] == result['source_sha256'])
    else:
        launch['passed'] = False
    write(results / 'launch.json', launch)
    print(json.dumps({'output': str(output), 'passed': launch['passed'],
                      'outside_pilot_completed': False, 'independent_review_completed': False}))
    return 0 if launch['passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inside', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not args.inside and args.output is None:
        parser.error('--output must name a new directory with an existing parent')
    raise SystemExit(inside() if args.inside else host(args.output))
