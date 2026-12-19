"""Safe live logging is independent of the captured agent-result contract."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts.src.live_process_log import LiveProcessLog


class LiveProcessLogUnitTests(unittest.TestCase):
    def test_fragmented_events_are_counted_without_disclosing_payloads(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as shown:
            directory = Path(tmp)
            live = LiveProcessLog('docs_update_parser', jsonl=True, logs_dir=directory)
            secret = 'private-token-and-tool-output'
            raw = (json.dumps({'type': 'tool_use', 'sessionID': secret,
                               'part': {'state': {'output': secret}}}) + '\n'
                   + json.dumps({'type': 'text', 'part': {'text': secret}}) + '\n').encode()
            live.observe('stdout', raw[:13])
            live.observe('stdout', raw[13:])
            live.observe('stderr', secret.encode())
            live.finish()
            text = (directory / 'docs_update_parser.live.log').read_text()
            self.assertEqual(text, shown.getvalue())
            self.assertNotIn(secret, text)
            self.assertIn('text:1,tool_use:1', text)
            self.assertIn(f'stdout={len(raw)}B stderr={len(secret)}B', text)

    def test_bounded_preview_recovers_after_large_and_invalid_events(self):
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            live = LiveProcessLog('agent', jsonl=True, logs_dir=None)
            live.observe('stdout', b'x' * 70000)
            live.observe('stdout', b'x\nnot-json\n{"type": []}\n{"type":"error"}\n{"type":"text"')
            live.finish()
            self.assertEqual(live.events, {'oversize': 1, 'invalid': 1, 'other': 1, 'error': 1})
            self.assertIn('error:1,invalid:1,other:1,oversize:1', shown.getvalue())
            self.assertLess(len(live.pending), 65536)

    def test_rate_limit_and_final_flush(self):
        now = [0.0]
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            live = LiveProcessLog('script', jsonl=False, logs_dir=None, clock=lambda: now[0])
            live.observe('stdout', b'a')
            live.observe('stdout', b'b')
            self.assertEqual(len(shown.getvalue().splitlines()), 1)
            now[0] = 1.1
            live.observe('stderr', b'c')
            live.observe('stdout', b'd')
            self.assertEqual(len(shown.getvalue().splitlines()), 2)
            live.finish()
            live.finish()
            self.assertEqual(len(shown.getvalue().splitlines()), 3)
            self.assertIn('stdout=3B stderr=1B', shown.getvalue())

    def test_initial_replaces_old_activity_and_repair_appends(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            target = root / 'agent.live.log'
            target.write_text('old activity\n')
            initial = LiveProcessLog('agent', jsonl=True, logs_dir=root)
            initial.observe('stdout', b'{"type":"step_start"}\n')
            initial.finish()
            repair = LiveProcessLog('agent', jsonl=True, logs_dir=root, phase='repair')
            repair.observe('stdout', b'{"type":"step_finish"}\n')
            repair.finish()
            text = target.read_text()
            self.assertNotIn('old activity', text)
            self.assertIn('(initial)', text)
            self.assertIn('(repair)', text)


if __name__ == '__main__':
    unittest.main()
