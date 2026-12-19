"""Real launcher files with independent resource identities; no Docker/provider."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from scripts.src.agent_feedback import LAUNCH_DIR
from scripts.src.review_run_history import resource_run_state


class ReviewRunHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / LAUNCH_DIR
        self.directory.mkdir(parents=True)
        self.index = 0

    def write(self, scope, *, document=True, status='SUCCEEDED', log=None, reason=None):
        self.index += 1
        step = ('document_evidence_' + scope.replace('-', '_').replace('.', '_')
                if document else 'module_evidence_' + scope)
        manifest = self.directory / f'{self.index}-aabbccdd.json'
        manifest.write_text(json.dumps({'run_id': f'run-test-{self.index}', 'run_status': status,
            'steps': [{'step_id': step, 'document_target_id': scope if document else None,
                       'state': status, 'reason': reason}]}))
        log_path = manifest.with_suffix('.log')
        log_path.write_text(log if log is not None else f'{scope} {self.index}')
        os.utime(manifest, ns=(self.index * 10**9,) * 2)
        os.utime(log_path, ns=(self.index * 10**9,) * 2)
        info = {'module': scope, 'manifest': manifest.relative_to(self.root).as_posix(),
                'log': log_path.relative_to(self.root).as_posix()}
        if document:
            info['target_id'] = scope
        return info

    def state(self, scope, *, document=True, info=None, running=False, external=False, reader=None):
        step = ('document_evidence_' + scope.replace('-', '_').replace('.', '_')
                if document else 'module_evidence_' + scope)
        return resource_run_state(self.root, scope, document=document, evidence_step=step,
                                  run_info=info, local_running=running, external_busy=external,
                                  current_state=reader or Mock(side_effect=AssertionError('wrong resource read')))

    def test_switch_between_documents_and_return_to_latest(self):
        self.write('readme')
        self.write('harness')
        self.write('readme', status='FAILED')
        self.assertEqual(self.state('readme')['log_tail'], 'readme 3')
        self.assertEqual(self.state('readme')['manifest_status'], 'FAILED')
        self.assertEqual(self.state('harness')['log_tail'], 'harness 2')
        self.assertEqual(self.state('readme')['recorded_run_id'], 'run-test-3')

    def test_registered_module_and_legacy_module_are_distinct(self):
        self.write('parser', document=False)
        self.write('parser')
        self.assertEqual(self.state('parser', document=False)['log_tail'], 'parser 1')
        self.assertEqual(self.state('parser')['log_tail'], 'parser 2')

    def test_missing_resource_does_not_fall_back(self):
        self.write('readme')
        result = self.state('harness')
        self.assertEqual(result['log_tail'], '')
        self.assertIsNone(result['run_id'])
        self.assertNotIn('manifest_status', result)

    def test_other_active_scope_keeps_global_lock_but_not_cancel_identity(self):
        self.write('readme')
        info = self.write('harness', status='RUNNING')
        reader = Mock(return_value={'running': True, 'run_id': 'run-active', 'log_tail': 'live'})
        result = self.state('readme', info=info, running=True, reader=reader)
        self.assertTrue(result['workspace_busy'])
        self.assertFalse(result['running'])
        self.assertIsNone(result['run_id'])
        self.assertEqual(result['log_tail'], 'readme 1')
        reader.assert_not_called()
        self.assertEqual(self.state('harness', info=info, running=True, reader=reader)['run_id'], 'run-active')
        reader.assert_called_once()

    def test_recovered_running_manifest_is_diagnostic_only(self):
        self.write('readme', status='RUNNING')
        result = self.state('readme', external=True)
        self.assertTrue(result['recovered'])
        self.assertTrue(result['workspace_busy'])
        self.assertFalse(result['running'])
        self.assertIsNone(result['run_id'])

    def test_newer_record_wins_over_finished_in_memory_launch(self):
        info = self.write('readme')
        self.write('readme')
        reader = Mock(return_value={'running': False, 'log_tail': 'old'})
        self.assertEqual(self.state('readme', info=info, reader=reader)['log_tail'], 'readme 2')
        reader.assert_not_called()

    def test_local_finished_launch_preserves_process_status(self):
        info = self.write('readme', status='FAILED')
        reader = Mock(return_value={'running': False, 'returncode': 1, 'log_tail': 'local failure'})
        result = self.state('readme', info=info, reader=reader)
        self.assertEqual(result['returncode'], 1)
        self.assertEqual(result['recorded_run_id'], 'run-test-1')

    def test_old_resource_not_hidden_by_250_unrelated_runs(self):
        self.write('readme')
        for _ in range(251):
            self.write('harness')
        self.assertEqual(self.state('readme')['log_tail'], 'readme 1')

    def test_log_tail_bounded_and_symlink_not_read(self):
        info = self.write('readme', log='a' * 25_000 + 'end')
        self.assertEqual(len(self.state('readme')['log_tail']), 24_000)
        log = self.root / info['log']
        log.unlink()
        log.symlink_to(self.root / info['manifest'])
        self.assertEqual(self.state('readme')['log_tail'], '')

    def test_corrupt_and_filtered_manifests_do_not_supply_wrong_log(self):
        self.write('parser', document=False)
        self.write('parser', document=False, status='SKIPPED', reason='filtered-by-only')
        broken = self.directory / '999-aabbccdd.json'
        broken.write_text('{')
        self.assertEqual(self.state('parser', document=False)['log_tail'], 'parser 1')


if __name__ == '__main__':
    unittest.main()
