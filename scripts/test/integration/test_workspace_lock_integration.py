"""Real local file locks, process death and orchestrator entry-point exclusion."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.src.workspace_lock import (LOCK_NAME, WorkspaceBusyError,
                                    WorkspaceLockError, workspace_busy, workspace_lock)

ROOT = Path(__file__).resolve().parents[3]


class WorkspaceLockIntegrationTests(unittest.TestCase):
    def test_independent_owners_conflict_and_exceptions_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(RuntimeError, 'fixture failure'):
                with workspace_lock(root):
                    self.assertTrue(workspace_busy(root))
                    with self.assertRaises(WorkspaceBusyError):
                        with workspace_lock(root):
                            self.fail('second owner acquired lock')
                    raise RuntimeError('fixture failure')
            self.assertFalse(workspace_busy(root))
            inode = (root / 'output' / LOCK_NAME).stat().st_ino
            with workspace_lock(root):
                self.assertEqual((root / 'output' / LOCK_NAME).stat().st_ino, inode)
            self.assertTrue((root / 'output' / LOCK_NAME).is_file())

    def test_real_process_death_releases_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = ('import sys,time; from pathlib import Path; '
                    'from scripts.src.workspace_lock import workspace_lock\n'
                    'with workspace_lock(Path(sys.argv[1])):\n'
                    '    print("ready", flush=True)\n'
                    '    time.sleep(60)\n')
            with subprocess.Popen([sys.executable, '-u', '-c', code, str(root)],
                                  cwd=ROOT, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True) as child:
                try:
                    self.assertTrue(select.select([child.stdout], [], [], 10)[0])
                    self.assertEqual(child.stdout.readline().strip(), 'ready')
                    self.assertTrue(workspace_busy(root))
                    with self.assertRaises(WorkspaceBusyError):
                        with workspace_lock(root):
                            self.fail('child lock not respected')
                finally:
                    child.kill()
                    child.wait(timeout=10)

    def test_unsafe_lock_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / 'outside'
            outside.mkdir()
            output = root / 'output'
            output.symlink_to(outside, target_is_directory=True)
            with self.assertRaises(WorkspaceLockError):
                with workspace_lock(root):
                    self.fail('symlink directory accepted')
            output.unlink()
            output.mkdir()
            target = outside / 'target'
            target.write_text('untouched')
            (output / LOCK_NAME).symlink_to(target)
            with self.assertRaises(WorkspaceLockError):
                with workspace_lock(root):
                    self.fail('symlink lock accepted')
            self.assertEqual(target.read_text(), 'untouched')

    def test_cli_conflict_preserves_existing_state_and_does_not_spawn(self):
        import run_all_agents as harness

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / 'output' / 'state.json'
            state.parent.mkdir()
            state.write_text('{"previous": true}\n')
            spec = harness.StepSpec('general_statistics', 'fixture', ['fixture'], 'script')
            with patch.object(harness, 'ROOT', root), \
                 patch.object(harness, 'DEFAULT_LOGS_DIR', root / 'output/harness_logs'), \
                 patch.object(harness, 'build_pipeline', return_value=[spec]), \
                 patch.object(harness, 'run_bounded') as runner, \
                 contextlib.redirect_stdout(io.StringIO()), \
                 contextlib.redirect_stderr(io.StringIO()):
                with workspace_lock(root):
                    self.assertEqual(harness.main(['--state-file', str(state)]), 75)
                    self.assertEqual(state.read_text(), '{"previous": true}\n')
                    self.assertFalse((state.parent / 'harness_runs').exists())
                    self.assertEqual(harness.main(['--list-steps']), 0)
                self.assertEqual(harness.main(['--state-file', str(state), '--dry-run']), 0)
            runner.assert_not_called()
            self.assertFalse(workspace_busy(root))


if __name__ == '__main__':
    unittest.main()
