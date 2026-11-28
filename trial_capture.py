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
import time

from lab import write_json

ROOT = Path(__file__).resolve().parent
SOURCES = ('lab.py', 'storage.py', 'opsim.py', 'trial_capture.py')


def digests():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--participant', required=True, help='self-reported alias; no private identity data needed')
    args = parser.parse_args()
    output = args.output.absolute()
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    state = output / 'state'
    record = {'schema': 'opsim-operator-capture/v1',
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
            if digests() != record['source_sha256']:
                record['error'] = 'source changed during trial; captured trial is invalid'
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
            start = time.monotonic()
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
            entry = {'arguments': arguments, 'exit_code': result.returncode,
                     'elapsed_seconds': time.monotonic() - start,
                     'stdout': result.stdout, 'stderr': result.stderr,
                     'at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
            record['commands'].append(entry)
            if arguments[0] == 'deploy' and result.returncode == 0:
                owned_sessions.add(json.loads(result.stdout)['session'])
            if arguments[0] == 'destroy' and result.returncode == 0 and len(arguments) > 1:
                owned_sessions.discard(arguments[1])
            write_json(report, record)
            print(json.dumps(entry), flush=True)
    except KeyboardInterrupt:
        record['interrupted'] = True
    except subprocess.TimeoutExpired as error:
        record['error'] = 'command deadline exceeded; invalid execution, not an engineer failure'
        record['timed_out_command'] = error.cmd
    finally:
        record['ended_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        record['source_unchanged_at_end'] = digests() == record['source_sha256']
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
            command = [sys.executable, str(ROOT / 'opsim.py'), '--state-dir', str(state), 'destroy', session]
            try:
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=15)
                record['recorder_cleanup'].append({'session': session, 'exit_code': result.returncode,
                                                   'stdout': result.stdout, 'stderr': result.stderr})
            except subprocess.TimeoutExpired:
                record['recorder_cleanup'].append({'session': session, 'exit_code': None, 'error': 'cleanup deadline exceeded'})
        write_json(report, record)
        print(json.dumps({'finished': record['finished'], 'record': str(report),
                          'outside_gate_closed': False,
                          'sessions_not_destroyed_by_participant': sorted(owned_sessions)}), flush=True)
    return 0 if record['finished'] and record['source_unchanged_at_end'] and not record.get('error') else 2


if __name__ == '__main__':
    raise SystemExit(main())
