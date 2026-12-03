#!/usr/bin/env python3
"""Read-only checker for finite, quiescent recovery evidence. No application imports."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

SCHEMA = 'opsim-recovery-evidence/v1'
CHECKPOINTS = ('after_repair', 'after_restart')
MAX_INPUT_BYTES = 16 * 1024 * 1024


class InvalidEvidence(ValueError):
    pass


def fields(value, expected, where):
    if type(value) is not dict or set(value) != set(expected):
        raise InvalidEvidence(where + ': expected exactly ' + ', '.join(expected))


def text(value, where):
    if type(value) is not str or not value:
        raise InvalidEvidence(where + ': expected a nonempty string')


def rows(value, where, *, operations=False):
    if type(value) is not list:
        raise InvalidEvidence(where + ': expected an array')
    for index, row in enumerate(value):
        label = where + '[' + str(index) + ']'
        fields(row, ('id', 'payload', 'acknowledged') if operations else ('id', 'payload'), label)
        text(row['id'], label + '.id')
        text(row['payload'], label + '.payload')
        if operations and type(row['acknowledged']) is not bool:
            raise InvalidEvidence(label + '.acknowledged: expected a boolean')


def validate(bundle):
    fields(bundle, ('schema', 'scope', 'operations', 'observations'), 'evidence')
    if bundle['schema'] != SCHEMA:
        raise InvalidEvidence('unsupported evidence schema')
    text(bundle['scope'], 'scope')
    rows(bundle['operations'], 'operations', operations=True)
    operations = {}
    for operation in bundle['operations']:
        if operation['id'] in operations:
            raise InvalidEvidence('duplicate witness id: ' + operation['id'])
        operations[operation['id']] = operation
    if not any(row['acknowledged'] for row in operations.values()):
        raise InvalidEvidence('at least one acknowledged operation is required')
    observations = bundle['observations']
    if type(observations) is not list or len(observations) != len(CHECKPOINTS):
        raise InvalidEvidence('both ordered observations are required: ' + ', '.join(CHECKPOINTS))
    for checkpoint, observation in zip(CHECKPOINTS, observations):
        fields(observation, ('checkpoint', 'effects', 'pending'), 'observation')
        if observation['checkpoint'] != checkpoint:
            raise InvalidEvidence('observations must be ordered: ' + ', '.join(CHECKPOINTS))
        rows(observation['effects'], checkpoint + '.effects')
        rows(observation['pending'], checkpoint + '.pending')
    return operations


def check(bundle):
    """Check only the declared data obligations; never replay or repair requests."""
    operations = validate(bundle)
    violations = []
    completed = set()
    for observation in bundle['observations']:
        checkpoint = observation['checkpoint']
        grouped = defaultdict(list)
        for effect in observation['effects']:
            grouped[effect['id']].append(effect['payload'])
        for operation_id in sorted(set(operations) | set(grouped)):
            observed = grouped.get(operation_id, [])
            expected = operations.get(operation_id)
            codes = []
            if expected is None:
                codes.append('unexpected_effect')
            else:
                if not observed and (expected['acknowledged'] or operation_id in completed):
                    codes.append('lost_acknowledged_work' if expected['acknowledged'] else 'lost_observed_completion')
                if any(payload != expected['payload'] for payload in observed):
                    codes.append('payload_mismatch')
            if len(observed) > 1:
                codes.append('duplicate_effect')
            for code in codes:
                violations.append({'checkpoint': checkpoint, 'code': code, 'id': operation_id,
                                   'expected_payload': expected['payload'] if expected else None,
                                   'observed_payloads': observed})
        for pending in observation['pending']:
            violations.append({'checkpoint': checkpoint, 'code': 'pending_work', 'id': pending['id'],
                               'observed_payload': pending['payload']})
        completed.update(grouped)
    return {'schema': 'opsim-recovery-check/v1', 'scope': bundle['scope'],
            'status': 'violated' if violations else 'satisfied',
            'contract_pass': not violations, 'violations': violations,
            'acknowledged_operations': sum(row['acknowledged'] for row in operations.values()),
            'indeterminate_operations': sum(not row['acknowledged'] for row in operations.values()),
            'checkpoints': list(CHECKPOINTS),
            'independence': 'unverified', 'outside_gate_closed': False,
            'limits': ['caller-supplied evidence; completeness, origin and snapshot consistency are unverified',
                       'finite quiescent scope; no load, timing, linearizability or physical durability claim',
                       'does not check authentication, retry HTTP behavior or operational readiness']}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidEvidence('duplicate JSON object key: ' + key)
        result[key] = value
    return result


def invalid_constant(value):
    raise InvalidEvidence('non-JSON numeric constant: ' + value)


def load(path):
    with path.open('rb') as handle:
        raw = handle.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise InvalidEvidence('input exceeds the declared 16 MiB limit')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object, parse_constant=invalid_constant)
    return value, hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--output', type=Path, help='new report file; existing files are refused')
    args = parser.parse_args()
    report = None
    try:
        bundle, digest = load(args.evidence)
        report = check(bundle)
        report.update(input_sha256=digest, checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        if args.output:
            with args.output.open('x', encoding='utf-8') as handle:
                handle.write(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        return 0 if report['contract_pass'] else 1
    except (OSError, ValueError, TypeError, RecursionError) as error:
        invalid = {'schema': 'opsim-recovery-check/v1', 'status': 'invalid_run',
                   'contract_pass': None, 'error': type(error).__name__ + ': ' + str(error),
                   'outside_gate_closed': False}
        if report is not None:
            invalid['computed_verdict_before_output_error'] = report['status']
        print(json.dumps(invalid, indent=2))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
