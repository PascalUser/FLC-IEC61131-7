"""Supervisor heartbeat regressions with real local processes, no provider."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts.src.live_process_log import LiveProcessLog
from scripts.src.process_runner import ProcessCancelled, ProcessTimedOut, run_bounded


class AgentHeartbeatIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.metrics = []
        self.activity = []
        self.live = LiveProcessLog('agent', jsonl=True, logs_dir=self.root,
                                   on_activity=lambda: self.activity.append(time.monotonic()))
        # Exercise the real polling loop without a five-second test delay.
        interval = patch('scripts.src.live_process_log.HEARTBEAT_SECONDS', 0.05)
        interval.start()
        self.addCleanup(interval.stop)

    def execute(self, program, *, timeout: float = 3, cancel=None, capture=True):
        with contextlib.redirect_stdout(io.StringIO()):
            return run_bounded([sys.executable, '-u', '-c', program], cwd=str(self.root),
                               capture_output=capture, timeout=timeout, terminate_grace=0.2,
                               cancel_requested=cancel, on_output=self.live.observe,
                               on_tick=lambda remaining: self.live.heartbeat(
                                   remaining, timeout, self.metrics.append))

    def test_silent_process_reports_supervision_not_agent_activity(self):
        result = self.execute('import time; time.sleep(0.65)')
        self.assertEqual(result.returncode, 0)
        self.assertEqual((result.stdout, result.stderr), ('', ''))
        self.assertGreaterEqual(len(self.metrics), 2)
        self.assertEqual(self.activity, [])
        self.assertTrue(all(m['stdout_bytes'] == m['stderr_bytes'] == 0 and not m['events']
                            for m in self.metrics))
        self.assertGreater(self.metrics[-1]['idle_sec'], 0)
        self.assertLess(self.metrics[-1]['remaining_sec'], self.metrics[0]['remaining_sec'])
        self.assertIn('[HEARTBEAT]', (self.root / 'agent.live.log').read_text())

    def test_heartbeat_continues_after_both_pipes_close(self):
        self.execute('import os,time; os.close(1); os.close(2); time.sleep(0.65)')
        self.assertGreaterEqual(len(self.metrics), 2)
        self.assertEqual(self.activity, [])

    def test_timeout_preserves_partial_output_without_disclosing_payload(self):
        payload = '{"type":"text","part":{"text":"private fixture"}}\n'
        with self.assertRaises(ProcessTimedOut) as caught:
            self.execute(f'import time; print({payload!r}, end=""); time.sleep(10)', timeout=0.8)
        exc = caught.exception
        assert isinstance(exc, ProcessTimedOut)
        self.assertEqual(exc.stdout, payload)
        self.assertTrue(self.activity)
        self.assertTrue(any(m['events'].get('text') == 1 for m in self.metrics))
        self.assertNotIn('private fixture', (self.root / 'agent.live.log').read_text())

    def test_cancellation_still_stops_silent_process(self):
        start = time.monotonic()
        with self.assertRaises(ProcessCancelled):
            self.execute('import time; time.sleep(10)', cancel=lambda: time.monotonic() - start > 0.4)
        self.assertGreaterEqual(len(self.metrics), 2)
        self.assertEqual(self.activity, [])

    def test_tick_callback_failure_terminates_child(self):
        def fail(_remaining):
            raise RuntimeError('fixture observer failure')
        start = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, 'observer failure'):
            run_bounded([sys.executable, '-c', 'import time; time.sleep(10)'],
                        cwd=str(self.root), capture_output=True, timeout=5,
                        terminate_grace=0.2, on_tick=fail)
        self.assertLess(time.monotonic() - start, 3)

    def test_uncaptured_supervision_does_not_invent_output(self):
        result = self.execute('import time; time.sleep(0.45)', capture=False)
        self.assertEqual(result.returncode, 0)
        self.assertIsNone(result.stdout)
        self.assertGreaterEqual(len(self.metrics), 2)
        self.assertFalse(self.activity)


if __name__ == '__main__':
    unittest.main()
