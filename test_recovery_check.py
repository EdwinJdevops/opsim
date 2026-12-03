"""Adversarial evidence tests for the standalone data contract, not the lab oracle."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from recovery_check import InvalidEvidence, check, load

ROOT = Path(__file__).resolve().parent


def evidence():
    effect = {'id': 'receipt-a', 'payload': 'amount:17'}
    return {'schema': 'opsim-recovery-evidence/v1', 'scope': 'isolated-orders',
            'operations': [{**effect, 'acknowledged': True},
                           {'id': 'uncertain-b', 'payload': 'amount:23', 'acknowledged': False}],
            'observations': [{'checkpoint': checkpoint, 'effects': [dict(effect)], 'pending': []}
                             for checkpoint in ('after_repair', 'after_restart')]}


class RecoveryEvidenceTests(unittest.TestCase):
    def test_acknowledged_preserved_indeterminate_absent_is_allowed(self):
        bundle = evidence()
        original = copy.deepcopy(bundle)
        result = check(bundle)
        self.assertTrue(result['contract_pass'])
        self.assertEqual(bundle, original)
        self.assertFalse(result['outside_gate_closed'])

    def test_indeterminate_commit_is_allowed_once(self):
        bundle = evidence()
        for observation in bundle['observations']:
            observation['effects'].append({'id': 'uncertain-b', 'payload': 'amount:23'})
        self.assertTrue(check(bundle)['contract_pass'])

    def test_later_reappearance_cannot_hide_pre_restart_loss(self):
        bundle = evidence()
        bundle['observations'][0]['effects'] = []
        result = check(bundle)
        self.assertFalse(result['contract_pass'])
        self.assertEqual(result['violations'][0]['checkpoint'], 'after_repair')
        self.assertEqual(result['violations'][0]['code'], 'lost_acknowledged_work')

    def test_observed_indeterminate_completion_cannot_disappear_on_restart(self):
        bundle = evidence()
        bundle['observations'][0]['effects'].append({'id': 'uncertain-b', 'payload': 'amount:23'})
        self.assertEqual(check(bundle)['violations'][0]['code'], 'lost_observed_completion')

    def test_duplicate_is_preserved_instead_of_collapsed_into_a_map(self):
        bundle = evidence()
        bundle['observations'][1]['effects'] *= 2
        self.assertEqual(check(bundle)['violations'][0]['code'], 'duplicate_effect')

    def test_corrupt_payload_and_unissued_effect_are_reported(self):
        bundle = evidence()
        bundle['observations'][1]['effects'][0]['payload'] = 'amount:17000'
        bundle['observations'][1]['effects'].append({'id': 'unissued', 'payload': 'surprise'})
        self.assertEqual({v['code'] for v in check(bundle)['violations']},
                         {'payload_mismatch', 'unexpected_effect'})

    def test_pending_work_is_a_violation_even_when_effect_exists(self):
        bundle = evidence()
        bundle['observations'][0]['pending'].append({'id': 'receipt-a', 'payload': 'amount:17'})
        self.assertEqual(check(bundle)['violations'][0]['code'], 'pending_work')

    def test_reordered_observations_are_invalid(self):
        bundle = evidence()
        bundle['observations'].reverse()
        with self.assertRaises(InvalidEvidence):
            check(bundle)

    def test_missing_checkpoint_is_invalid_not_satisfied(self):
        bundle = evidence()
        bundle['observations'].pop()
        with self.assertRaises(InvalidEvidence):
            check(bundle)

    def test_conflicting_duplicate_witness_is_invalid(self):
        bundle = evidence()
        bundle['operations'].append({'id': 'receipt-a', 'payload': 'changed', 'acknowledged': True})
        with self.assertRaises(InvalidEvidence):
            check(bundle)

    def test_empty_or_unacknowledged_only_witness_cannot_pass_vacuously(self):
        for operations in ([], [{'id': 'uncertain', 'payload': 'x', 'acknowledged': False}]):
            with self.subTest(operations=operations):
                bundle = evidence()
                bundle['operations'] = operations
                with self.assertRaises(InvalidEvidence):
                    check(bundle)

    def test_unknown_fields_and_truthy_acknowledgement_are_invalid(self):
        for change in ('unknown', 'truthy'):
            bundle = evidence()
            if change == 'unknown':
                bundle['observations'][0]['effect'] = []
            else:
                bundle['operations'][0]['acknowledged'] = 'false'
            with self.subTest(change=change), self.assertRaises(InvalidEvidence):
                check(bundle)

    def test_duplicate_json_keys_and_nan_are_invalid(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'input.json'
            for content in ('{"operations":[],"operations":[]}', '{"scope":NaN}'):
                path.write_text(content)
                with self.subTest(content=content), self.assertRaises(InvalidEvidence):
                    load(path)

    def test_cli_exit_contract_and_input_is_never_modified(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'input.json'
            for expected in (0, 1, 2):
                bundle = evidence()
                if expected == 1:
                    bundle['observations'][1]['effects'] = []
                elif expected == 2:
                    bundle['observations'] = []
                original = json.dumps(bundle).encode()
                path.write_bytes(original)
                run = subprocess.run([sys.executable, str(ROOT / 'recovery_check.py'), str(path)],
                                     capture_output=True, text=True, timeout=5)
                self.assertEqual(run.returncode, expected, run.stderr + run.stdout)
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(json.loads(run.stdout)['status'], ('satisfied', 'violated', 'invalid_run')[expected])

    def test_existing_output_is_not_overwritten_or_reported_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            path, output = Path(temp) / 'input.json', Path(temp) / 'report.json'
            path.write_text(json.dumps(evidence()))
            output.write_text('retained original')
            run = subprocess.run([sys.executable, str(ROOT / 'recovery_check.py'), str(path), '--output', str(output)],
                                 capture_output=True, text=True, timeout=5)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(output.read_text(), 'retained original')
            self.assertEqual(json.loads(run.stdout)['status'], 'invalid_run')

    def test_standalone_copy_runs_without_lab_sources_or_site_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checker, path = root / 'recovery_check.py', root / 'orders data.json'
            shutil.copyfile(ROOT / 'recovery_check.py', checker)
            path.write_text(json.dumps(evidence()))
            run = subprocess.run([sys.executable, '-I', '-S', str(checker), str(path)],
                                 cwd=root, capture_output=True, text=True, timeout=5)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertEqual(json.loads(run.stdout)['status'], 'satisfied')
            self.assertFalse((root / 'lab.py').exists())

    def test_oversize_input_is_invalid_before_json_parsing(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'oversize.json'
            path.write_bytes(b' ' * (16 * 1024 * 1024 + 1))
            with self.assertRaisesRegex(InvalidEvidence, '16 MiB'):
                load(path)


if __name__ == '__main__':
    unittest.main()
