#!/usr/bin/env python3
"""Capture an operator's chosen opsim commands; never certify independence."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time

from lab import write_json
from opsim import private_directory, session_lock, stop_owned

ROOT = Path(__file__).resolve().parent
SOURCES = ('lab.py', 'storage.py', 'opsim.py', 'trial_capture.py')


def digests():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def source_state():
    hashes, errors = {}, {}
    for name in SOURCES:
        try:
            hashes[name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        except OSError as error:
            errors[name] = type(error).__name__ + ': ' + str(error)
    return hashes, errors


def run_command(command, *, timeout=120):
    """Retain partial output even if a command times out or is interrupted."""
    start = time.monotonic()
    result = {'exit_code': None, 'status': 'invalid_run'}
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            completed = subprocess.run(command, cwd=ROOT, stdout=stdout, stderr=stderr, timeout=timeout)
            result.update(exit_code=completed.returncode, status='executed')
        except subprocess.TimeoutExpired:
            result['error'] = 'command deadline exceeded; invalid execution, not an engineer failure'
        except KeyboardInterrupt:
            result.update(error='command interrupted; invalid execution', interrupted=True)
        except OSError as error:
            result['error'] = type(error).__name__ + ': ' + str(error)
        stdout.seek(0)
        stderr.seek(0)
        for key, stream in (('stdout', stdout), ('stderr', stderr)):
            data = stream.read()
            result[key] = data.decode('utf-8', errors='replace')
            result[key + '_sha256'] = hashlib.sha256(data).hexdigest()
            result[key + '_bytes'] = len(data)
    result['elapsed_seconds'] = time.monotonic() - start
    return result


def cleanup_session(state, session):
    """Use startup-loaded ownership checks; never execute changed CLI source."""
    private_directory(state)
    root = state / session
    private_directory(root)
    with session_lock(root):
        path = root / 'session.json'
        manifest = json.loads(path.read_text())
        if manifest.get('schema') != 'opsim-session/v1' or manifest.get('id') != session:
            raise ValueError('cleanup manifest identity or schema mismatch')
        stop_owned(manifest.get('process'))
        manifest['process'] = None
        manifest['state'] = 'destroyed'
        write_json(path, manifest)
    return {'session': session, 'exit_code': 0, 'method': 'startup-loaded pidfd ownership checks',
            'status': 'destroyed', 'evidence_retained': str(root)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--participant', required=True, help='self-reported alias; no private identity data needed')
    args = parser.parse_args()
    output = args.output.absolute()
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    state = output / 'state'
    record = {'schema': 'opsim-operator-capture/v2',
              'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'participant_alias_self_reported': args.participant,
              'input_is_terminal': sys.stdin.isatty(), 'independence': 'unverified',
              'outside_gate_closed': False, 'source_sha256': digests(),
              'source_git_commit': None, 'commands': [], 'notes': [], 'finished': False}
    if (ROOT / '.git').exists():
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            record['source_git_commit'] = result.stdout.strip()
    report = output / 'trial.json'
    write_json(report, record)
    print(json.dumps({'record': str(report), 'state': str(state),
                      'input': 'opsim arguments, note TEXT, or finish; choose commands using the operator guide',
                      'outside_gate_closed': False}), flush=True)
    owned_sessions = set()
    try:
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            if line == 'finish':
                record['finished'] = True
                break
            if line.startswith('note '):
                record['notes'].append({'at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'text': line[5:]})
                write_json(report, record)
                print(json.dumps({'note_recorded': True}), flush=True)
                continue
            current, errors = source_state()
            if errors or current != record['source_sha256']:
                record['error'] = 'source changed or became unreadable during trial; captured trial is invalid'
                record['source_read_errors'] = errors
                break
            try:
                arguments = shlex.split(line)
                if not arguments or arguments[0] not in ('deploy', 'inspect', 'configure', 'restart', 'verify', 'debrief', 'destroy'):
                    raise ValueError('enter opsim subcommand arguments; shell commands are not executed')
                if any(arg in ('--state-dir', '--help', '-h') or arg.startswith('--state-dir=') for arg in arguments):
                    raise ValueError('capture owns the state directory; record separate help/setup actions in a note')
            except ValueError as error:
                record['notes'].append({'input_rejected': line, 'reason': str(error)})
                write_json(report, record)
                print(json.dumps({'input_error': str(error)}), flush=True)
                continue
            command = [sys.executable, str(ROOT / 'opsim.py'), '--state-dir', str(state), *arguments]
            entry = {'arguments': arguments, 'exit_code': None, 'status': 'running',
                     'at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
            record['commands'].append(entry)
            write_json(report, record)
            entry.update(run_command(command))
            write_json(report, record)
            print(json.dumps(entry), flush=True)
            if entry['status'] == 'invalid_run':
                record['error'] = entry['error']
                break
            if arguments[0] == 'deploy' and entry['exit_code'] == 0:
                owned_sessions.add(json.loads(entry['stdout'])['session'])
            if arguments[0] == 'destroy' and entry['exit_code'] == 0 and len(arguments) > 1:
                owned_sessions.discard(arguments[1])
    except KeyboardInterrupt:
        record['interrupted'] = True
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    finally:
        record['ended_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        final, errors = source_state()
        record['source_sha256_at_end'] = final
        record['source_read_errors'] = errors
        record['source_unchanged_at_end'] = not errors and final == record['source_sha256']
        if not record['source_unchanged_at_end']:
            record.setdefault('error', 'source changed or became unreadable; captured trial is invalid')
        # A deploy can finish just as the recorder is interrupted, before its
        # stdout is parsed. Discover only this fresh private root's sessions.
        if state.exists():
            for directory in state.iterdir():
                if directory.is_symlink() or not directory.is_dir() or not re.fullmatch('[0-9a-f]{16}', directory.name):
                    continue
                try:
                    manifest = json.loads((directory / 'session.json').read_text())
                    if manifest.get('schema') == 'opsim-session/v1' and manifest.get('id') == directory.name:
                        if manifest.get('process') and manifest.get('state') != 'destroyed':
                            owned_sessions.add(directory.name)
                except (OSError, ValueError) as error:
                    record['notes'].append({'cleanup_discovery_error': str(error), 'session': directory.name})
        record['sessions_not_destroyed_by_participant'] = sorted(owned_sessions)
        record['recorder_cleanup'] = []
        # Participant cleanup remains assessable: this fallback does not count
        # as a participant completing destroy. Never signal by bare PID.
        for session in sorted(owned_sessions):
            try:
                record['recorder_cleanup'].append(cleanup_session(state, session))
            except Exception as error:
                record['recorder_cleanup'].append({'session': session, 'exit_code': 2,
                                                   'error': type(error).__name__ + ': ' + str(error)})
        if any(item['exit_code'] != 0 for item in record['recorder_cleanup']):
            record.setdefault('error', 'owned cleanup could not be completed; captured trial is invalid')
        record['status'] = ('captured' if record['finished'] and record['source_unchanged_at_end']
                            and not record.get('error') else 'invalid_run')
        write_json(report, record)
        print(json.dumps({'finished': record['finished'], 'record': str(report),
                          'outside_gate_closed': False,
                          'sessions_not_destroyed_by_participant': sorted(owned_sessions)}), flush=True)
    return 0 if record['status'] == 'captured' else 2


if __name__ == '__main__':
    raise SystemExit(main())
