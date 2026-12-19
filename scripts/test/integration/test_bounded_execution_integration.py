"""Timeouts must fail closed at the orchestrator and repair boundaries."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from run_all_agents import StepRecord, StepSpec, StepState, execute_step
from scripts.src.agent_repair import repair_agent_turn
from scripts.src.process_runner import ProcessTimedOut, TIMEOUT_EXIT_CODE


class BoundedExecutionIntegrationTests(unittest.TestCase):
    def test_agent_timeout_does_not_validate_partial_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = StepSpec('docs_update_lexer', 'test', ['opencode', 'run'], 'opencode')
            rec = StepRecord(spec.step_id, spec.description, spec.kind, True, spec.command)
            event = json.dumps({'type': 'text', 'sessionID': 'ses_abc123456789',
                                'part': {'text': 'HARNESS_RESULT_JSON: {}'}})
            failure = ProcessTimedOut(2, event, 'partial diagnostic')
            with patch('run_all_agents.ROOT', root), \
                 patch('run_all_agents.run_bounded', side_effect=failure) as runner, \
                 patch('run_all_agents.validate_agent_output') as validate, \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                execute_step(spec, rec, logs_dir=root / 'logs', patches_dir=root / 'patches',
                             capture_logs=True, jsonl_output=True, agent_timeout=2)
            self.assertEqual(runner.call_args.kwargs['timeout'], 2)
            self.assertEqual(rec.state, StepState.TIMED_OUT)
            self.assertEqual(rec.returncode, TIMEOUT_EXIT_CODE)
            self.assertIn('process-timeout', rec.reason)
            validate.assert_not_called()
            self.assertFalse((root / 'patches').exists())
            self.assertIn('partial diagnostic', (root / rec.log_file).read_text())

    def test_repair_timeout_never_returns_partial_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event = json.dumps({'type': 'text', 'sessionID': 'ses_abc123456789',
                                'part': {'text': 'partial answer'}})
            with patch('scripts.src.agent_repair.run_bounded', side_effect=ProcessTimedOut(2, event, 'diagnostic')) as runner, \
                 contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ProcessTimedOut):
                repair_agent_turn(['opencode', 'run', '--agent', 'doc-writer', 'task'],
                                  'docs_update_lexer', root, 'ses_abc123456789', None,
                                  'invalid result', logs_dir=root / 'logs', capture_logs=True, timeout=2)
            self.assertEqual(runner.call_args.kwargs['timeout'], 2)
            self.assertIn('partial answer', (root / 'logs/docs_update_lexer.log').read_text())


if __name__ == '__main__':
    unittest.main()
