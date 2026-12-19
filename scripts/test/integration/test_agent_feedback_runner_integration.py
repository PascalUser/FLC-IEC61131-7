"""Exercise the real runner and checkpoint, substituting only the provider process."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from run_all_agents import StepRecord, StepSpec, StepState, execute_step
from scripts.src.opencode_sessions import SessionStore, repository_digest


class AgentFeedbackRunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        (self.root / 'README.md').write_text('# Example\n')
        subprocess.run(['git', 'add', 'README.md'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'user.email=test@example.invalid', '-c', 'user.name=Test',
                        'commit', '-qm', 'baseline'], cwd=self.root, check=True)
        self.store = SessionStore(self.root / 'output/sessions')
        self.spec = StepSpec('docs_update_parser', 'Review parser',
                             ['opencode', 'run', '--agent', 'doc-writer', 'Original task'], 'opencode')
        self.sid = 'ses_feedback123'
        self.payload = {'outcome': 'NO_CHANGES', 'reason': 'Reviewed current source',
                        'inspected_sources': ['README.md'],
                        'evidence': [{'path': 'README.md', 'detail': 'Checked current content'}]}

    def execute(self, text, *, iteration=None, session=None):
        rec = StepRecord(self.spec.step_id, self.spec.description, self.spec.kind, True, self.spec.command)
        raw = json.dumps({'type': 'text', 'sessionID': session or self.sid,
                          'part': {'text': text}}) + '\n'
        result = subprocess.CompletedProcess(self.spec.command, 0, stdout=raw, stderr='')
        with patch('run_all_agents.ROOT', self.root), patch('run_all_agents.run_bounded', return_value=result) as run:
            execute_step(self.spec, rec, logs_dir=self.root / 'logs', patches_dir=self.root / 'patches',
                         capture_logs=False, session_store=self.store, iteration_feedback=iteration)
        run.assert_called_once()
        return rec, run.call_args.args[0]

    def test_invalid_result_checkpoint_feeds_normal_resume(self):
        first, _ = self.execute(json.dumps(self.payload))
        self.assertEqual(first.state, StepState.FAILED)
        self.assertIn('found 0; assistant returned a bare JSON object', first.reason)
        saved = self.store.load(self.spec.step_id, self.spec.command, repository_digest(self.root))
        self.assertEqual(saved['validation_failure'], first.reason)
        second, argv = self.execute('HARNESS_RESULT_JSON: ' + json.dumps(self.payload))
        self.assertEqual(second.state, StepState.SUCCEEDED)
        self.assertTrue(second.resumed_session)
        self.assertEqual(second.agent_reason, self.payload['reason'])
        self.assertIn(first.reason, argv[-1])
        self.assertNotIn(json.dumps(self.payload), argv[-1])
        self.assertIsNone(self.store.load(self.spec.step_id, self.spec.command, repository_digest(self.root)))

    def test_explicit_iteration_uses_new_session_when_checkpoint_is_stale(self):
        first, _ = self.execute(json.dumps(self.payload))
        (self.root / 'README.md').write_text('# New version\n')
        iteration = {'reason': first.reason, 'session_id': self.sid}
        second, argv = self.execute('HARNESS_RESULT_JSON: ' + json.dumps(self.payload),
                                    iteration=iteration, session='ses_newfeedback123')
        self.assertEqual(second.state, StepState.SUCCEEDED)
        self.assertFalse(second.resumed_session)
        self.assertNotIn('--session', argv)
        self.assertIn('Original task', argv[-1])
        self.assertIn(first.reason, argv[-1])
        self.assertEqual(second.opencode_session_id, 'ses_newfeedback123')
