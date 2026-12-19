"""Source-bound proposal storage and revocation, with real Git and fake agents."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_all_agents as harness
from scripts.src import document_proposals as proposals
from scripts.src.document_evidence import build_document_evidence, report_path
from scripts.src.document_target_audit import audit_path, audit_target_proposal, proposal_path
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.process_runner import ProcessCancelled


class DocumentProposalsIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.target = get_document_target('readme')
        self.original = '# Project\nRun `./gradlew test`.\n'
        (self.root / 'README.md').write_text(self.original, encoding='utf-8')
        (self.root / 'pom.xml').write_text('<project/>\n', encoding='utf-8')
        subprocess.run(['git', 'add', 'README.md', 'pom.xml'], cwd=self.root, check=True)
        self.refresh_evidence()
        self.diff = ('diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n'
                     '@@ -2 +2 @@\n-Run `./gradlew test`.\n+Run `mvn test`.\n')
        self.result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Verified Maven configuration',
                       'inspected_sources': ['README.md', 'pom.xml'],
                       'evidence': [{'path': 'pom.xml', 'detail': 'Checked Maven configuration'}],
                       'metadata': {key: 'fixture claim' for key in proposals.METADATA_FIELDS},
                       'patch': self.diff}
        self.run_id = 'run-fixture-001'

    def refresh_evidence(self):
        self.evidence = build_document_evidence(self.root, self.target)
        atomic_write_json(self.root / report_path(self.target), self.evidence)

    def store(self, run_id=None):
        run_id = run_id or self.run_id
        proposals.begin_proposal_attempt(self.root, self.target, run_id)
        audit = audit_target_proposal(self.root, self.target, self.diff)
        return proposals.store_document_proposal(self.root, self.target, run_id,
                                                 self.result, self.evidence, audit)

    def current(self):
        return proposals.load_current_proposal(self.root, self.target)

    def test_bundle_binds_metadata_identity_and_current_mirrors(self):
        record = self.store()
        self.assertEqual(record, self.current())
        self.assertEqual(record['run_id'], self.run_id)
        self.assertEqual(record['step_id'], 'document_update_readme')
        self.assertEqual(record['agent_claims']['metadata'], self.result['metadata'])
        self.assertEqual(record['proposal_sha256'], record['audit']['patch_sha256'])
        self.assertEqual(record['candidate_sha256'], record['audit']['candidate_sha256'])
        self.assertEqual((self.root / 'README.md').read_text(), self.original)
        second = self.store('run-fixture-002')
        self.assertNotEqual(record['proposal_id'], second['proposal_id'])

    def test_new_attempt_revokes_previous_proposal_even_if_agent_never_runs(self):
        self.store()
        proposals.begin_proposal_attempt(self.root, self.target, 'run-failed-attempt')
        with self.assertRaisesRegex(ValueError, 'No active'):
            self.current()
        self.assertFalse((self.root / proposal_path(self.target)).exists())
        self.assertFalse((self.root / audit_path(self.target)).exists())
        audit = audit_target_proposal(self.root, self.target, self.diff)
        with self.assertRaisesRegex(ValueError, 'attempt is not current'):
            proposals.store_document_proposal(self.root, self.target, self.run_id,
                                               self.result, self.evidence, audit)

    def test_tampered_record_or_mirror_is_rejected(self):
        record = self.store()
        path = self.root / proposals.record_path(self.target)
        modified = {**record, 'proposal_id': '0' * 64}
        atomic_write_json(path, modified)
        with self.assertRaisesRegex(ValueError, 'stale or inconsistent'):
            self.current()
        atomic_write_json(path, record)
        (self.root / proposal_path(self.target)).write_text(self.diff + '\n')
        with self.assertRaisesRegex(ValueError, 'mirrors are inconsistent'):
            self.current()
        self.store()
        atomic_write_json(self.root / audit_path(self.target), {})
        with self.assertRaisesRegex(ValueError, 'mirrors are inconsistent'):
            self.current()

    def test_fresh_evidence_cannot_reauthorize_old_proposal(self):
        self.store()
        (self.root / 'pom.xml').write_text('<project><changed/></project>\n')
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            self.current()
        self.refresh_evidence()
        with self.assertRaisesRegex(ValueError, 'stale or inconsistent'):
            self.current()

    def test_partial_storage_does_not_activate_record(self):
        self.store()
        proposals.begin_proposal_attempt(self.root, self.target, self.run_id)
        audit = audit_target_proposal(self.root, self.target, self.diff)
        real_write = atomic_write_json

        def fail_record(path, value):
            if path == self.root / proposals.record_path(self.target):
                raise OSError('simulated record write failure')
            real_write(path, value)

        with patch.object(proposals, 'atomic_write_json', side_effect=fail_record), \
                self.assertRaisesRegex(OSError, 'simulated record'):
            proposals.store_document_proposal(self.root, self.target, self.run_id,
                                               self.result, self.evidence, audit)
        self.assertTrue((self.root / proposal_path(self.target)).is_file())
        with self.assertRaisesRegex(ValueError, 'No active'):
            self.current()

    def test_cancellation_before_record_commit_leaves_attempt_inactive(self):
        proposals.begin_proposal_attempt(self.root, self.target, self.run_id)
        audit = audit_target_proposal(self.root, self.target, self.diff)
        with self.assertRaises(ProcessCancelled):
            proposals.store_document_proposal(
                self.root, self.target, self.run_id, self.result, self.evidence, audit,
                cancel_requested=lambda: (self.root / proposal_path(self.target)).exists(),
            )
        with self.assertRaisesRegex(ValueError, 'No active'):
            self.current()

    def run_pipeline(self, args, *, outcome='PATCH_PROPOSED', evidence_fails=False):
        def fake_run(command, **_kwargs):
            if command[0] == 'opencode':
                result = {key: value for key, value in self.result.items() if key != 'patch'}
                result['outcome'] = outcome
                text = 'HARNESS_RESULT_JSON: ' + json.dumps(result) + '\n'
                if outcome == 'PATCH_PROPOSED':
                    text += self.diff
                raw = json.dumps({'type': 'text', 'sessionID': 'ses_fixture123456',
                                  'part': {'text': text}}) + '\n'
                return subprocess.CompletedProcess(command, 0, raw, '')
            if evidence_fails:
                return subprocess.CompletedProcess(command, 1, '', 'fixture evidence error')
            self.refresh_evidence()
            return subprocess.CompletedProcess(command, 0, '', '')

        state = self.root / 'output/state.json'
        with patch.object(harness, 'ROOT', self.root), \
                patch.object(harness, 'DEFAULT_LOGS_DIR', self.root / 'output/logs'), \
                patch.object(harness, 'DEFAULT_PATCHES_DIR', self.root / 'output/proposed_patches'), \
                patch.object(harness.shutil, 'which', return_value='/fake/opencode'), \
                patch.object(harness, 'run_bounded', side_effect=fake_run), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = harness.main(['--documents', 'readme', '--state-file', str(state), *args])
        return code, json.loads(state.read_text())

    def test_pipeline_run_identity_and_offline_or_no_changes(self):
        code, manifest = self.run_pipeline([])
        self.assertEqual(code, 0)
        record = self.current()
        self.assertEqual(record['run_id'], manifest['run_id'])
        step = manifest['steps'][1]
        self.assertEqual(step['document_proposal_id'], record['proposal_id'])
        self.assertEqual(step['document_proposal_file'], proposals.record_path(self.target).as_posix())
        for flags in (['--skip-opencode'], ['--dry-run'], ['--only', 'document_evidence_readme']):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_pipeline(flags)[0], 0)
                self.assertEqual(self.current(), record)
        self.assertEqual(self.run_pipeline([], outcome='NO_CHANGES')[0], 0)
        with self.assertRaisesRegex(ValueError, 'No active'):
            self.current()
        self.assertFalse((self.root / proposal_path(self.target)).exists())

    def test_failed_evidence_stage_revokes_selected_live_proposal(self):
        self.store()
        code, manifest = self.run_pipeline([], evidence_fails=True)
        self.assertEqual(code, 1)
        self.assertEqual(manifest['steps'][1]['state'], 'SKIPPED')
        with self.assertRaisesRegex(ValueError, 'No active'):
            self.current()
        self.assertFalse((self.root / proposal_path(self.target)).exists())


if __name__ == '__main__':
    unittest.main()
