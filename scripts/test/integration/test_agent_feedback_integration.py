"""Exercise real manifest files; never call Docker or a model provider."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from scripts.src.agent_feedback import LAUNCH_DIR, latest_agent_attempt, require_iteration_feedback


class AgentFeedbackManifestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / LAUNCH_DIR
        self.directory.mkdir(parents=True)
        self.step = 'document_update_readme'
        self.counter = 0

    def write(self, *, step=None, state='FAILED', reason='invalid-agent-result: missing marker',
              outcome=None, run_status=None):
        self.counter += 1
        run_id = 'run-20261216T210625Z-' + str(self.counter)
        path = self.directory / f'{self.counter}-aabbccdd.json'
        path.write_text(json.dumps({'run_id': run_id, 'run_status': run_status or state,
            'steps': [{'step_id': step or self.step, 'kind': 'opencode', 'state': state,
                       'reason': reason, 'agent_outcome': outcome, 'agent_reason': 'Reviewed sources',
                       'opencode_session_id': 'ses_example123', 'inspected_sources': ['README.md'],
                       'evidence': [{'path': 'README.md', 'detail': 'Checked current content'}]}]}))
        os.utime(path, ns=(self.counter * 10**9, self.counter * 10**9))
        return run_id

    def test_existing_failure_available_after_restart(self):
        run_id = self.write()
        result = require_iteration_feedback(self.root, self.step, run_id)
        self.assertEqual(result['reason'], 'invalid-agent-result: missing marker')
        self.assertTrue(result['can_iterate'])
        self.assertEqual(result['session_id'], 'ses_example123')
        self.assertEqual(result['inspected_sources'], ['README.md'])

    def test_unrelated_target_and_offline_skip_do_not_hide_failure(self):
        run_id = self.write()
        self.write(step='document_update_harness')
        self.write(state='SKIPPED', run_status='SUCCEEDED')
        self.assertEqual(require_iteration_feedback(self.root, self.step, run_id)['run_id'], run_id)
        self.assertIsNone(latest_agent_attempt(self.root, 'docs_update_parser'))

    def test_success_supersedes_failure_and_presents_no_changes(self):
        old = self.write()
        new = self.write(state='SUCCEEDED', outcome='NO_CHANGES', reason='agent-no_changes')
        result = latest_agent_attempt(self.root, self.step)
        self.assertEqual(result['run_id'], new)
        self.assertEqual(result['outcome'], 'NO_CHANGES')
        self.assertEqual(result['agent_reason'], 'Reviewed sources')
        self.assertFalse(result['can_iterate'])
        with self.assertRaisesRegex(ValueError, 'refresh'):
            require_iteration_feedback(self.root, self.step, old)

    def test_stale_run_id_and_provider_failures_rejected(self):
        old = self.write()
        new = self.write()
        with self.assertRaises(ValueError):
            require_iteration_feedback(self.root, self.step, old)
        self.assertEqual(require_iteration_feedback(self.root, self.step, new)['run_id'], new)
        provider = self.write(reason='provider-rate-limit')
        with self.assertRaises(ValueError):
            require_iteration_feedback(self.root, self.step, provider)

    def test_running_or_corrupt_newest_not_retryable(self):
        old = self.write()
        self.write(state='RUNNING')
        with self.assertRaises(ValueError):
            require_iteration_feedback(self.root, self.step, old)
        broken = self.directory / '999-aabbccdd.json'
        broken.write_text('{')
        self.assertIsNone(latest_agent_attempt(self.root, self.step))

    def test_symlink_manifest_directory_rejected(self):
        self.directory.rmdir()
        self.directory.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'Unsafe'):
            latest_agent_attempt(self.root, self.step)
