"""Cancellation crosses the orchestrator and review boundaries without AI."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import run_all_agents as harness
from scripts.src.process_runner import CANCEL_EXIT_CODE, ProcessCancelled
from scripts.src.run_cancellation import cancellation_requested, request_cancellation
from scripts.src.workspace_lock import workspace_busy, workspace_lock


class RunCancellationIntegrationTests(unittest.TestCase):
    def test_cancelled_turn_never_validates_and_blocks_downstream(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / 'output/state.json'
            specs = [harness.StepSpec('docs_update_lexer', 'test', ['opencode', 'run'], 'opencode', False),
                     harness.StepSpec('general_statistics', 'test', ['fixture'], 'script')]

            def runner(_command, **kwargs):
                manifest = json.loads(state.read_text())
                request_cancellation(root, state, manifest['run_id'])
                self.assertTrue(kwargs['cancel_requested']())
                raise ProcessCancelled('HARNESS_RESULT_JSON: {}', 'partial diagnostic')

            with patch.object(harness, 'ROOT', root), \
                 patch.object(harness, 'DEFAULT_LOGS_DIR', root / 'output/logs'), \
                 patch.object(harness, 'DEFAULT_PATCHES_DIR', root / 'output/patches'), \
                 patch.object(harness, 'build_pipeline', return_value=specs), \
                 patch.object(harness.shutil, 'which', return_value='/usr/bin/opencode'), \
                 patch.object(harness, 'run_bounded', side_effect=runner) as run, \
                 patch.object(harness, 'validate_agent_output') as validate, \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(harness.main(['--state-file', str(state), '--continue-on-error']), CANCEL_EXIT_CODE)
            run.assert_called_once()
            validate.assert_not_called()
            result = json.loads(state.read_text())
            self.assertEqual(result['run_status'], 'CANCELLED')
            self.assertEqual([step['state'] for step in result['steps']], ['CANCELLED', 'SKIPPED'])
            self.assertIsNone(result['current_step'])
            self.assertEqual(result, json.loads((root / result['archive_file']).read_text()))
            self.assertIn('partial diagnostic', (root / result['steps'][0]['log_file']).read_text())
            self.assertFalse((root / 'output/patches').exists())
            self.assertFalse(workspace_busy(root))

    def test_review_cancels_only_its_active_run_without_acquiring_lock(self):
        from scripts.src.review_ui import ReviewServer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / 'output/state.json'
            state.parent.mkdir()
            run_id = 'run-20261210T000000Z-' + 'a' * 32
            state.write_text(json.dumps({'run_id': run_id, 'run_status': 'RUNNING'}))
            server = ReviewServer(root, 0, None)
            try:
                server.process = Mock()
                server.process.poll.return_value = None
                server.run_info = {'manifest': 'output/state.json'}
                with workspace_lock(root):
                    with self.assertRaises(ValueError):
                        server.cancel_run('run-20261210T000000Z-' + 'b' * 32)
                    self.assertTrue(server.cancel_run(run_id)['cancel_requested'])
                    self.assertTrue(cancellation_requested(root, run_id))
                server.process.poll.return_value = 0
                with self.assertRaises(ValueError):
                    server.cancel_run(run_id)
            finally:
                server.server_close()

    def test_cancelled_repair_retains_diagnostics_without_returning_result(self):
        from scripts.src.agent_repair import repair_agent_turn
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event = json.dumps({'type': 'text', 'sessionID': 'ses_abc123456789',
                                'part': {'text': 'partial answer'}})
            failure = ProcessCancelled(event, 'partial diagnostic')
            check = lambda: False
            with patch('scripts.src.agent_repair.run_bounded', side_effect=failure) as runner, \
                 contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ProcessCancelled):
                repair_agent_turn(['opencode', 'run', '--agent', 'doc-writer', 'task'],
                                  'docs_update_lexer', root, 'ses_abc123456789', None,
                                  'invalid result', logs_dir=root / 'logs', capture_logs=True,
                                  cancel_requested=check)
            self.assertIs(runner.call_args.kwargs['cancel_requested'], check)
            log = (root / 'logs/docs_update_lexer.log').read_text()
            self.assertIn('REPAIR CANCELLED', log)
            self.assertIn('partial answer', log)
            self.assertIn('partial diagnostic', log)
