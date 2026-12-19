"""Incremental session identity and bounded provider diagnostics."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.src.agent_repair import repair_agent_turn
from scripts.src.opencode_sessions import (SessionCheckpointObserver, SessionIdentityError,
                                      SessionStore, extract_json_event_errors)
from scripts.src.provider_errors import AgentTurnError, classify_provider_failure

SID = 'ses_primary123456'
OTHER = 'ses_other123456'


def event(kind, sid=SID, **fields):
    return (json.dumps(dict(type=kind, sessionID=sid, **fields)) + '\n').encode()


class AgentRecoveryUnitTests(unittest.TestCase):
    def test_only_complete_start_record_checkpoints_and_conflict_invalidates(self):
        seen = []
        observer = SessionCheckpointObserver(seen.append)
        observer.observe('stderr', event('step_start', OTHER))
        observer.observe('stdout', event('tool_use', part={'output': OTHER}))
        raw = event('step_start')
        observer.observe('stdout', raw[:-1])
        self.assertEqual(seen, [])
        observer.observe('stdout', raw[-1:])
        self.assertEqual(seen, [SID])
        observer.observe('stdout', event('text') + event('step_start', OTHER))
        observer.observe('stdout', event('step_start'))
        self.assertEqual(seen, [SID, None])

    def test_oversized_or_invalid_record_disables_provisional_checkpoint(self):
        for raw in (b'x' * 65537, b'not-json\n'):
            with self.subTest(size=len(raw)):
                seen = []
                observer = SessionCheckpointObserver(seen.append)
                observer.observe('stdout', event('step_start'))
                observer.observe('stdout', raw)
                observer.observe('stdout', event('step_start'))
                self.assertEqual(seen, [SID, None])
                self.assertEqual(len(observer.pending), 0)

    def test_invalidation_removes_only_local_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp))
            for name in ('docs_update_lexer', 'docs_update_parser'):
                store.save(name, ['opencode', 'run'], 'snapshot', SID, 'PAUSED', None)
            store.invalidate('docs_update_lexer')
            store.invalidate('docs_update_lexer')
            self.assertIsNone(store.load('docs_update_lexer', ['opencode', 'run'], 'snapshot'))
            self.assertIsNotNone(store.load('docs_update_parser', ['opencode', 'run'], 'snapshot'))

    def test_provider_categories_from_numeric_json_error_status(self):
        cases = {401: 'provider-authentication', 403: 'provider-access-denied',
                 402: 'provider-insufficient-credits', 404: 'provider-resource-not-found',
                 429: 'provider-rate-limit:unknown-window', 503: 'provider-unavailable',
                 529: 'provider-overloaded'}
        for code, expected in cases.items():
            with self.subTest(code=code):
                raw = event('error', error={'name': 'APIError', 'data': {
                    'statusCode': code, 'responseHeaders': {'Authorization': 'private'}}})
                diagnostic = extract_json_event_errors(raw.decode())
                self.assertNotIn('private', diagnostic)
                self.assertEqual(classify_provider_failure(diagnostic), expected)
        self.assertEqual(classify_provider_failure('Model example not found'), 'provider-model-unavailable')
        self.assertIsNone(classify_provider_failure('Parser failed'))

    def test_repair_rejects_error_event_even_when_exit_code_is_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = event('error', error={'data': {'statusCode': 401}})
            proc = subprocess.CompletedProcess([], 0, raw.decode(), '')
            with patch('scripts.src.agent_repair.run_bounded', return_value=proc), \
                    self.assertRaises(AgentTurnError) as failure:
                repair_agent_turn(['opencode', 'run', '--agent', 'writer', 'task'],
                                  'docs_update_lexer', root, SID, None, 'invalid result',
                                  logs_dir=root / 'logs', capture_logs=False)
            exc = failure.exception
            assert isinstance(exc, AgentTurnError)
            self.assertEqual(exc.reason, 'provider-authentication')

    def test_repair_rejects_mixed_session_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = event('step_start') + event('text', OTHER, part={'text': 'answer'})
            proc = subprocess.CompletedProcess([], 0, raw.decode(), '')
            with patch('scripts.src.agent_repair.run_bounded', return_value=proc), \
                 self.assertRaises(SessionIdentityError):
                repair_agent_turn(['opencode', 'run', '--agent', 'writer', 'task'],
                                  'docs_update_lexer', root, SID, None, 'invalid result',
                                  logs_dir=root / 'logs', capture_logs=False)
