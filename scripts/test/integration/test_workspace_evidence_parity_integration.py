"""Regression for evidence disagreement in two real Git working trees."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts.src.document_evidence import (build_document_evidence, describe_evidence_difference,
                                       report_path, require_current_evidence)
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.test.system.verify_workspace_evidence import differences


class WorkspaceEvidenceParityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host = Path(tmp.name) / 'host'
        self.host.mkdir()
        subprocess.run(['git', 'init', '-q'], cwd=self.host, check=True)
        (self.host / 'README.md').write_text('# Project\n', encoding='utf-8')
        (self.host / 'entrypoint.sh').write_text('#!/bin/sh\n', encoding='utf-8')
        subprocess.run(['git', 'add', 'README.md', 'entrypoint.sh'], cwd=self.host, check=True)
        self.container = Path(tmp.name) / 'container'
        shutil.copytree(self.host, self.container)
        self.target = get_document_target('readme')

    def build(self, root):
        return build_document_evidence(root, self.target)

    def test_missing_mount_is_reported_and_never_accepted(self):
        (self.container / 'entrypoint.sh').unlink()
        old = self.build(self.container)
        report = self.host / report_path(self.target)
        atomic_write_json(report, old)
        before = report.read_bytes()
        host = self.build(self.host)
        self.assertIn('source now present: "entrypoint.sh"',
                      describe_evidence_difference(old, host))
        self.assertTrue(differences({'readme': host}, {'readme': old}))
        with self.assertRaisesRegex(ValueError, 'stale document evidence.*entrypoint.sh'):
            require_current_evidence(self.host, self.target)
        self.assertEqual(report.read_bytes(), before)
        shutil.copyfile(self.host / 'entrypoint.sh', self.container / 'entrypoint.sh')
        self.assertEqual(differences({'readme': host}, {'readme': self.build(self.container)}), [])
        # Restoring parity does not authorize the historical proposal/evidence.
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            require_current_evidence(self.host, self.target)

    def test_same_paths_different_bytes_are_rejected(self):
        (self.container / 'entrypoint.sh').write_text('#!/bin/sh\nexit 1\n', encoding='utf-8')
        self.assertIn('source modified: "entrypoint.sh"',
                      describe_evidence_difference(self.build(self.container), self.build(self.host)))

    def test_metadata_only_mismatch_fails_closed(self):
        old = self.build(self.host)
        new = {**old, 'schema_version': 99}
        self.assertTrue(differences({'readme': old}, {'readme': new}))
        self.assertTrue(differences({'readme': old}, {}))
        self.assertTrue(differences({'readme': old}, {'readme': None}))

    def test_entrypoint_source_mounted_read_only(self):
        root = Path(__file__).resolve().parents[3]
        self.assertIn('./entrypoint.sh:/workspace/entrypoint.sh:ro',
                      (root / 'docker-compose.yml').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
