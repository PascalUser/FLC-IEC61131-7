"""Session checkpoints during a turn and fail-closed orchestrator recovery."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_all_agents as harness
from scripts.src.opencode_sessions import SessionStore
from scripts.src.process_runner import ProcessCancelled, ProcessTimedOut, run_bounded
from scripts.src.provider_errors import AgentTurnError

SID = 'ses_primary123456'
OTHER = 'ses_other123456'


def event(kind, sid=SID, **fields):
    return (json.dumps(dict(type=kind, sessionID=sid, **fields)) + '\n').encode()


class AgentRecoveryIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = SessionStore(self.root / 'sessions')
        self.spec = harness.StepSpec('docs_update_lexer', 'test',
                                     ['opencode', 'run', '--agent', 'writer', 'task'], 'opencode')

    def saved(self, digest='snapshot'):
        return self.store.load(self.spec.step_id, self.spec.command, digest)

    def execute(self, runner, *, repair=None, validate=None):
        rec = harness.StepRecord(self.spec.step_id, self.spec.description, self.spec.kind,
                                 self.spec.blocking, self.spec.command)
        with patch.object(harness, 'ROOT', self.root), \
             patch.object(harness, 'repository_digest', return_value='snapshot'), \
             patch.object(harness, 'run_bounded', side_effect=runner), \
             patch.object(harness, 'repair_agent_turn', side_effect=repair) as fix, \
             patch.object(harness, 'validate_agent_output', side_effect=validate) as check, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            harness.execute_step(self.spec, rec, logs_dir=self.root / 'logs',
                                 patches_dir=self.root / 'patches', capture_logs=True,
                                 session_store=self.store, repair_invalid_result=True)
        return rec, fix, check

    def test_early_checkpoint_survives_timeout_and_cancellation(self):
        for failure, state in ((ProcessTimedOut(1), harness.StepState.TIMED_OUT),
                               (ProcessCancelled(), harness.StepState.CANCELLED)):
            with self.subTest(state=state):
                self.store.invalidate(self.spec.step_id)
                raw = event('step_start')
                def runner(_command, **kwargs):
                    kwargs['on_output']('stdout', raw)
                    self.assertEqual(self.saved()['session_id'], SID)
                    self.assertTrue(self.saved()['provisional'])
                    failure.stdout = raw.decode()
                    raise failure
                rec, fix, check = self.execute(runner)
                self.assertEqual(rec.state, state)
                self.assertEqual(self.saved()['session_id'], SID)
                self.assertFalse(self.saved()['provisional'])
                fix.assert_not_called()
                check.assert_not_called()

    def test_ambiguous_resumed_session_invalidates_checkpoint_and_result(self):
        self.store.save(self.spec.step_id, self.spec.command, 'snapshot', SID, 'PAUSED', None)
        raw = event('step_start') + event('text', OTHER, part={'text': 'HARNESS_RESULT_JSON: {}'})
        def runner(command, **kwargs):
            self.assertIn('--session', command)
            kwargs['on_output']('stdout', raw)
            self.assertIsNone(self.saved())
            return subprocess.CompletedProcess(command, 0, raw.decode(), '')
        rec, fix, check = self.execute(runner)
        self.assertEqual(rec.state, harness.StepState.FAILED)
        self.assertEqual(rec.reason, 'opencode-session-conflict')
        self.assertIsNone(rec.opencode_session_id)
        self.assertIsNone(self.saved())
        fix.assert_not_called()
        check.assert_not_called()

    def test_stale_checkpoint_cannot_reappear_after_new_attempt(self):
        self.store.save(self.spec.step_id, self.spec.command, 'old', SID, 'PAUSED', None)
        def runner(command, **_kwargs):
            self.assertNotIn('--session', command)
            self.assertIsNone(self.saved('old'))
            return subprocess.CompletedProcess(command, 1, '', 'no session')
        rec, fix, check = self.execute(runner)
        self.assertEqual(rec.state, harness.StepState.FAILED)
        self.assertIsNone(self.saved('old'))
        fix.assert_not_called()
        check.assert_not_called()

    def test_error_event_with_zero_exit_code_never_validates_or_repairs(self):
        raw = (event('step_start') + event('text', part={'text': 'HARNESS_RESULT_JSON: {}'}) +
               event('error', error={'data': {'statusCode': 401}}))
        def runner(command, **_kwargs):
            return subprocess.CompletedProcess(command, 0, raw.decode(), '')
        rec, fix, check = self.execute(runner)
        self.assertEqual(rec.state, harness.StepState.FAILED)
        self.assertEqual(rec.reason, 'provider-authentication')
        self.assertEqual(rec.returncode, 1)
        self.assertIsNotNone(self.saved())
        fix.assert_not_called()
        check.assert_not_called()
        self.assertFalse((self.root / 'patches').exists())

    def test_repair_provider_failure_is_not_reported_as_contract_error(self):
        raw = event('text', part={'text': 'invalid result'})
        def runner(command, **_kwargs):
            return subprocess.CompletedProcess(command, 0, raw.decode(), '')
        rec, fix, check = self.execute(runner,
                                       repair=AgentTurnError('provider-rate-limit:daily-quota'),
                                       validate=ValueError('invalid contract'))
        self.assertEqual(rec.state, harness.StepState.FAILED)
        self.assertEqual(rec.reason, 'repair-provider-rate-limit:daily-quota')
        self.assertIsNotNone(self.saved())
        fix.assert_called_once()
        check.assert_called_once()

    def test_real_subprocess_observes_checkpoint_before_exiting(self):
        raw = event('step_start').decode().strip()
        checkpoint = self.root / 'sessions' / (self.spec.step_id + '.json')
        script = (
            'import json, pathlib, sys, time\n'
            'print(sys.argv[1], flush=True)\n'
            'path = pathlib.Path(sys.argv[2])\n'
            'deadline = time.monotonic() + 4\n'
            'while not path.exists() and time.monotonic() < deadline:\n'
            '    time.sleep(0.02)\n'
            'assert json.loads(path.read_text())["provisional"] is True\n'
            'sys.exit(7)\n'
        )

        def runner(_command, **kwargs):
            kwargs.update(timeout=6, terminate_grace=1)
            return run_bounded([sys.executable, '-u', '-c', script, raw, str(checkpoint)],
                               **kwargs)

        rec, fix, check = self.execute(runner)
        self.assertEqual(rec.state, harness.StepState.FAILED)
        self.assertEqual(rec.returncode, 7)
        self.assertEqual(self.saved()['session_id'], SID)
        self.assertFalse(self.saved()['provisional'])
        fix.assert_not_called()
        check.assert_not_called()
