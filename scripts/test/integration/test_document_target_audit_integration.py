"""Independent audits in disposable repositories, with real Git and fake agents."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_all_agents as harness
from scripts.src import document_target_audit as audit
from scripts.src.document_evidence import build_document_evidence, report_path
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json


class DocumentTargetAuditIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.target = get_document_target('readme')
        self.original = '# Project\nRun `./gradlew test`.\n'
        self.put('README.md', self.original)
        self.put('pom.xml', '<project/>\n')
        self.put('doc/HARNESS.md', '# Harness\n')
        subprocess.run(['git', 'add', 'README.md', 'pom.xml', 'doc'], cwd=self.root, check=True)
        self.evidence = build_document_evidence(self.root, self.target)
        atomic_write_json(self.root / report_path(self.target), self.evidence)

    def put(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        return path

    @staticmethod
    def proposal(new='Run `mvn test`.'):
        return ('diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n'
                '@@ -2 +2 @@\n-Run `./gradlew test`.\n+' + new + '\n')

    def test_candidate_hash_and_original_preservation(self):
        diff = self.proposal()
        report = audit.audit_target_proposal(self.root, self.target, diff)
        self.assertEqual(report['status'], 'REVIEW_REQUIRED')
        self.assertEqual(report['findings'], [])
        self.assertEqual(report['base_sha256'], self.evidence['base_sha256'])
        self.assertEqual(report['source_snapshot_sha256'], self.evidence['source_snapshot_sha256'])
        self.assertEqual(report['patch_sha256'], hashlib.sha256(diff.encode()).hexdigest())
        self.assertEqual(report['candidate_sha256'], hashlib.sha256(b'# Project\nRun `mvn test`.\n').hexdigest())
        self.assertFalse(report['auto_applied'])
        self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_stale_evidence_and_cross_target_patch_fail_closed(self):
        wrong = self.proposal().replace('README.md', 'doc/HARNESS.md')
        with self.assertRaisesRegex(ValueError, 'exactly README.md'):
            audit.audit_target_proposal(self.root, self.target, wrong)
        self.put('pom.xml', '<project><changed/></project>\n')
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            audit.audit_target_proposal(self.root, self.target, self.proposal())

    def test_symlinked_reference_is_blocked(self):
        self.put('elsewhere.txt', 'not a Java source\n')
        directory = self.root / 'src/main/java/compiler'
        directory.mkdir(parents=True)
        (directory / 'Escaped.java').symlink_to(self.root / 'elsewhere.txt')
        report = audit.audit_target_proposal(self.root, self.target,
                                             self.proposal('Inspect `src/main/java/compiler/Escaped.java`.'))
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertEqual(report['findings'][0]['code'], 'unsafe_source_path')

    def test_check_mode_rejects_changed_patch_and_does_not_overwrite_report(self):
        self.put(audit.proposal_path(self.target), self.proposal())
        with patch.object(audit, 'ROOT', self.root), contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(audit.main(['--target', 'readme']), 0)
            stored = self.root / audit.audit_path(self.target)
            before = stored.read_bytes()
            self.assertEqual(audit.main(['--target', 'readme', '--check']), 0)
            self.put(audit.proposal_path(self.target), self.proposal('Use `mvn package`.'))
            self.assertEqual(audit.main(['--target', 'readme', '--check']), 2)
            self.assertEqual(stored.read_bytes(), before)

    def test_audit_blocks_agent_patch_before_storage_and_allows_valid_proposal(self):
        spec = harness.build_document_pipeline([self.target])[1]
        for new, status in [('Run `./gradlew build`.', 'BLOCKED'), ('Run `mvn test`.', 'REVIEW_REQUIRED')]:
            with self.subTest(status=status):
                rec = harness.StepRecord(spec.step_id, spec.description, spec.kind, spec.blocking, spec.command)
                result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Checked project',
                          'inspected_sources': ['README.md', 'pom.xml'],
                          'evidence': [{'path': 'pom.xml', 'detail': 'Maven configuration'}],
                          'metadata': {k: 'verified' for k in harness.PATCH_METADATA_FIELDS}}
                raw = json.dumps({'type': 'text', 'sessionID': 'ses_fixture123456',
                                  'part': {'text': 'HARNESS_RESULT_JSON: ' + json.dumps(result) + '\n' + self.proposal(new)}})
                proc = subprocess.CompletedProcess(spec.command, 0, raw + '\n', '')
                patches = self.root / 'output/proposed_patches'
                with patch.object(harness, 'ROOT', self.root), patch.object(harness, 'run_bounded', return_value=proc), \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    harness.execute_step(spec, rec, logs_dir=self.root / 'output/logs',
                                         patches_dir=patches, capture_logs=True)
                report = json.loads((self.root / audit.audit_path(self.target)).read_text())
                self.assertEqual(report['status'], status)
                self.assertEqual(rec.document_audit_status, status)
                self.assertEqual((self.root / audit.proposal_path(self.target)).exists(), status != 'BLOCKED')
                self.assertEqual(rec.state, harness.StepState.FAILED if status == 'BLOCKED' else harness.StepState.SUCCEEDED)
                if status == 'BLOCKED':
                    self.assertEqual(rec.reason, 'document-proposal-audit-blocked')
                self.assertEqual((self.root / 'README.md').read_text(), self.original)


if __name__ == '__main__':
    unittest.main()
