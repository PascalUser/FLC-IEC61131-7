"""Provider-free workspace preflight and atomic-replacement regression."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.src.document_targets import DOCUMENT_TARGETS
from scripts.test.system import verify_workspace_evidence as parity
from scripts.src.workspace_lock import WorkspaceBusyError, workspace_lock


class WorkspacePreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'host'
        self.root.mkdir()
        self.container = Path(tmp.name) / 'mounted'
        self.container.mkdir()
        for name in parity.ROOT_MOUNTS:
            path = self.root / name
            path.write_text(f'{name}\n', encoding='utf-8')
            # A hard link models the old inode retained by a single-file bind
            # mount. It is not a Docker execution or a mount syscall test.
            os.link(path, self.container / name)

    def test_all_registered_targets_are_collected(self):
        with patch.object(parity, 'build_document_evidence', side_effect=lambda root, target: target.target_id) as build:
            reports = parity.collect(self.root)
        self.assertEqual(set(reports), set(DOCUMENT_TARGETS))
        self.assertEqual(build.call_count, len(DOCUMENT_TARGETS))

    def test_atomic_replace_diverges_until_mount_is_refreshed(self):
        # Reproduce an editor replacing README rather than writing in place.
        replacement = self.root / 'README.tmp'
        replacement.write_text('# New README\n', encoding='utf-8')
        os.replace(replacement, self.root / 'README.md')
        self.assertNotEqual((self.root / 'README.md').stat().st_ino,
                            (self.container / 'README.md').stat().st_ino)
        def snap(root):
            return {'root_mounts': parity.root_mounts(root), 'documents': {}}
        with patch.object(parity, 'snapshot', side_effect=snap), \
                patch.object(parity, '_container_snapshot', side_effect=lambda root: snap(self.container)), \
                patch.object(parity.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'Different individual mounts: README.md'):
                parity.ensure_workspace(self.root)
            run.assert_not_called()
            def recreate(*args, **kwargs):
                self.assertEqual(args[0], parity.RECREATE)
                self.assertIn('--no-build', args[0])
                self.assertIn('--force-recreate', args[0])
                self.assertIs(kwargs['stdin'], subprocess.DEVNULL)
                with self.assertRaises(WorkspaceBusyError):
                    with workspace_lock(self.root):
                        pass
                (self.container / 'README.md').unlink()
                os.link(self.root / 'README.md', self.container / 'README.md')
                return subprocess.CompletedProcess(args[0], 0)
            run.side_effect = recreate
            self.assertTrue(parity.ensure_workspace(self.root, refresh=True))
            run.assert_called_once()
            self.assertFalse(parity.ensure_workspace(self.root, refresh=True))
            run.assert_called_once()

    def test_refresh_never_bypasses_remaining_mismatch(self):
        with patch.object(parity, 'check_workspace', return_value=(['README.md'], ['readme: changed'])) as check, \
                patch.object(parity.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            with self.assertRaisesRegex(ValueError, 'no Harness run launched'):
                parity.ensure_workspace(self.root, refresh=True)
            self.assertEqual(check.call_count, 2)
            run.assert_called_once()

    def test_no_refresh_for_report_only_mismatch_or_busy_workspace(self):
        with patch.object(parity, 'check_workspace', return_value=([], ['harness: changed'])) as check, \
                patch.object(parity.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'harness: changed'):
                parity.ensure_workspace(self.root, refresh=True)
            with workspace_lock(self.root), self.assertRaises(WorkspaceBusyError):
                parity.ensure_workspace(self.root, refresh=True)
            check.assert_called_once()
            run.assert_not_called()

    def test_statistics_mismatch_does_not_recommend_recreating_docs(self):
        issue = 'metrics: source now missing: "' + parity.STATISTICS_PATH + '"'
        with patch.object(parity, 'check_workspace', return_value=([], [issue])), \
                patch.object(parity.subprocess, 'run') as run:
            with self.assertRaises(ValueError) as error:
                parity.ensure_workspace(self.root, refresh=True)
            self.assertIn('generate_general_statistics.py --json-only', str(error.exception))
            self.assertNotIn('--refresh-stale-workspace', str(error.exception))
            run.assert_not_called()

    def test_concurrent_host_edit_prevents_launch(self):
        def snap(root):
            return {'root_mounts': parity.root_mounts(root), 'documents': {}}
        def remote(_root):
            (self.root / 'README.md').write_text('changed during preflight\n', encoding='utf-8')
            return snap(self.container)
        with patch.object(parity, 'snapshot', side_effect=snap), \
                patch.object(parity, '_container_snapshot', side_effect=remote):
            with self.assertRaisesRegex(ValueError, 'Host sources changed during workspace preflight'):
                parity.ensure_workspace(self.root, refresh=True)

    def test_missing_host_mount_blocks_before_docker(self):
        (self.root / 'README.md').unlink()
        with patch.object(parity, 'collect', return_value={}), \
                patch.object(parity, '_container_snapshot') as remote:
            with self.assertRaisesRegex(ValueError, 'Required host mount inputs missing: README.md'):
                parity.ensure_workspace(self.root, refresh=True)
            remote.assert_not_called()

    def test_root_input_scope_excludes_secret_and_git_metadata(self):
        self.assertNotIn('.env', parity.ROOT_MOUNTS)
        self.assertNotIn('.git', parity.ROOT_MOUNTS)
        self.assertEqual(len(parity.ROOT_MOUNTS), 11)
        (self.root / '.env').write_text('PRIVATE=ignored', encoding='utf-8')
        self.assertEqual(set(parity.root_mounts(self.root)), set(parity.ROOT_MOUNTS))


if __name__ == '__main__':
    unittest.main()
