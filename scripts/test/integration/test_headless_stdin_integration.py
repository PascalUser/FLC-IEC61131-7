"""Bounded commands cannot inherit the launcher's open stdin pipe."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]


class HeadlessStdinIntegrationTests(unittest.TestCase):
    def run_with_open_stdin(self, capture):
        # An outer process retains an open pipe on fd 0, like a launcher with
        # an interactive Docker exec. The nested child must see immediate EOF.
        driver = f'''
import sys
from scripts.src.process_runner import run_bounded
child = "import sys; data = sys.stdin.read(); print('EOF' if not data else 'UNEXPECTED')"
result = run_bounded([sys.executable, '-c', child], cwd='.',
                     capture_output={capture!r}, timeout=2, terminate_grace=0.2)
if result.stdout is not None:
    print(result.stdout, end='')
sys.exit(result.returncode)
'''
        with subprocess.Popen([sys.executable, '-c', driver], cwd=ROOT,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as launcher:
            try:
                # Do not communicate() until after exit: it closes the pipe.
                launcher.wait(timeout=8)
            except subprocess.TimeoutExpired:
                launcher.kill()
                launcher.wait(timeout=3)
                raise
            stdout, stderr = launcher.communicate()
        self.assertEqual(launcher.returncode, 0, stderr)
        self.assertEqual(stdout.strip(), 'EOF')

    def test_captured_command_receives_eof(self):
        self.run_with_open_stdin(True)

    def test_uncaptured_command_receives_eof(self):
        self.run_with_open_stdin(False)


if __name__ == '__main__':
    unittest.main()
