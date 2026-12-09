"""Real local subprocess tests: no Docker, network or provider calls."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from scripts.process_runner import ProcessTimedOut, run_bounded  # noqa: E402


@unittest.skipUnless(os.name == 'posix', 'POSIX process groups required')
class ProcessRunnerTests(unittest.TestCase):
    def run_code(self, code, *, timeout=5, capture=True, cwd=ROOT):
        return run_bounded([sys.executable, '-u', '-c', code], cwd=str(cwd),
                           capture_output=capture, timeout=timeout, terminate_grace=0.25)

    def test_success_and_nonzero_preserve_separate_streams(self):
        for status in (0, 7):
            with self.subTest(status=status):
                result = self.run_code(f'import sys; print("out"); print("err", file=sys.stderr); sys.exit({status})')
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (status, 'out\n', 'err\n'))

    def test_timeout_retains_partial_output_and_is_bounded(self):
        start = time.monotonic()
        with self.assertRaises(ProcessTimedOut) as caught:
            self.run_code('import sys,time; print("partial"); print("diagnostic", file=sys.stderr); time.sleep(60)', timeout=2)
        self.assertIn('partial', caught.exception.stdout)
        self.assertIn('diagnostic', caught.exception.stderr)
        self.assertLess(time.monotonic() - start, 8)

    def test_large_output_does_not_deadlock(self):
        result = self.run_code('import sys; sys.stdout.write("a"*200000); sys.stderr.write("b"*200000)')
        self.assertEqual(len(result.stdout), 200000)
        self.assertEqual(len(result.stderr), 200000)

    def test_timeout_kills_term_ignoring_descendant(self):
        # A live descendant would create a marker after the timeout. Both parent
        # and child ignore TERM to exercise escalation, including no capture.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = ('import signal,time,pathlib; signal.signal(signal.SIGTERM, signal.SIG_IGN); '
                     'pathlib.Path("ready").touch(); time.sleep(5); pathlib.Path("escaped").touch()')
            parent = ('import signal,subprocess,sys,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); '
                      f'subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(60)')
            with self.assertRaises(ProcessTimedOut):
                self.run_code(parent, timeout=3, capture=False, cwd=root)
            self.assertTrue((root / 'ready').exists())
            time.sleep(3)
            self.assertFalse((root / 'escaped').exists())

    def test_missing_executable_and_invalid_timeout(self):
        with self.assertRaises(FileNotFoundError):
            run_bounded(['/nonexistent/flc-executable'], cwd=str(ROOT), capture_output=True,
                        timeout=1, terminate_grace=1)
        for timeout in (0, -1, float('nan'), float('inf')):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                run_bounded([sys.executable], cwd=str(ROOT), capture_output=True,
                            timeout=timeout, terminate_grace=1)


if __name__ == '__main__':
    unittest.main()
