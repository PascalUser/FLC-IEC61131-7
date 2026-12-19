"""Real local subprocess cancellation, including silent and uncaptured runs."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

from scripts.src.process_runner import ProcessCancelled, run_bounded


@unittest.skipUnless(os.name == 'posix', 'POSIX process groups required')
class ProcessCancellationIntegrationTests(unittest.TestCase):
    def test_cancellation_before_spawn(self):
        with self.assertRaises(ProcessCancelled):
            run_bounded(['/no-such-executable'], cwd=str(Path.cwd()),
                        capture_output=True, timeout=10, terminate_grace=0.2,
                        cancel_requested=lambda: True)

    def test_cancel_silent_or_closed_pipes_and_uncaptured_process(self):
        for capture, close_pipes in ((True, False), (True, True), (False, False)):
            with self.subTest(capture=capture, close_pipes=close_pipes):
                start = time.monotonic()
                code = 'import os,time; ' + ('os.close(1); os.close(2); ' if close_pipes else '') + 'time.sleep(60)'
                with self.assertRaises(ProcessCancelled):
                    run_bounded([sys.executable, '-u', '-c', code], cwd=str(Path.cwd()),
                                capture_output=capture, timeout=15, terminate_grace=0.2,
                                cancel_requested=lambda: time.monotonic() - start > 0.5)
                self.assertLess(time.monotonic() - start, 5)

    def test_partial_diagnostics_and_term_ignoring_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = ('import signal,time,pathlib; signal.signal(signal.SIGTERM, signal.SIG_IGN); '
                     'pathlib.Path("ready").touch(); time.sleep(2); pathlib.Path("escaped").touch()')
            parent = ('import signal,subprocess,sys,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); '
                      'print("partial", flush=True); print("diagnostic", file=sys.stderr, flush=True); '
                      f'subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(60)')
            start = time.monotonic()
            with self.assertRaises(ProcessCancelled) as caught:
                run_bounded([sys.executable, '-u', '-c', parent], cwd=tmp,
                            capture_output=True, timeout=10, terminate_grace=0.2,
                            cancel_requested=lambda: (root / 'ready').exists())
            exc = caught.exception
            assert isinstance(exc, ProcessCancelled)
            self.assertIn('partial', exc.stdout)
            self.assertIn('diagnostic', exc.stderr)
            self.assertLess(time.monotonic() - start, 5)
            time.sleep(2.1)
            self.assertFalse((root / 'escaped').exists())
