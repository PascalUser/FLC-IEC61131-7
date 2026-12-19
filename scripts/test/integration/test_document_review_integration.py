"""Registered document review lifecycle in a disposable Git repository."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.src import document_proposals, document_review as review
from scripts.src.document_evidence import build_document_evidence, report_path
from scripts.src.document_target_audit import audit_target_proposal
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.workspace_lock import workspace_lock


class DocumentReviewIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.target = get_document_target('readme')
        self.original = '# Project\nRun `./gradlew test`.\n'
        self.candidate = '# Project\nRun `mvn test`.\n'
        (self.root / 'README.md').write_text(self.original, encoding='utf-8')
        (self.root / 'pom.xml').write_text('<project/>\n', encoding='utf-8')
        subprocess.run(['git', 'add', 'README.md', 'pom.xml'], cwd=self.root, check=True)
        self.refresh()

    def refresh(self):
        self.evidence = build_document_evidence(self.root, self.target)
        atomic_write_json(self.root / report_path(self.target), self.evidence)

    def store(self, run_id='run-review-fixture'):
        diff = review.unified_patch(self.target, self.original, self.candidate)
        result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Checked Maven', 'patch': diff,
                  'metadata': {key: 'fixture' for key in document_proposals.METADATA_FIELDS},
                  'inspected_sources': ['README.md', 'pom.xml'],
                  'evidence': [{'path': 'pom.xml', 'detail': 'Maven config'}]}
        with workspace_lock(self.root):
            document_proposals.begin_proposal_attempt(self.root, self.target, run_id)
            audit = audit_target_proposal(self.root, self.target, diff)
            return document_proposals.store_document_proposal(self.root, self.target, run_id,
                                                               result, self.evidence, audit)

    def open(self, proposal=None):
        with workspace_lock(self.root):
            return review.open_review(self.root, 'readme', 'current' if proposal is None else 'proposal',
                                      None if proposal is None else proposal['proposal_id'])

    def mutate(self, row, action, **body):
        with workspace_lock(self.root):
            return review.mutate(self.root, 'readme', row['id'], action,
                                 {'revision': row['revision'], **body})

    def approve(self, row):
        return self.mutate(row, 'decide', decision='APPROVED', reason='Checked sources', attest=True)

    def test_current_document_manual_edit_approval_publication_and_history(self):
        row = self.open()
        self.assertEqual(row['status'], 'BLOCKED')
        row = self.mutate(row, 'edit', content=self.candidate)
        self.assertEqual(row['status'], 'EDITED')
        row = self.mutate(row, 'audit')
        self.assertEqual(row['status'], 'REVIEW_REQUIRED')
        row = self.approve(row)
        self.assertEqual((self.root / 'README.md').read_text(), self.original)
        with self.assertRaises(ValueError):
            self.mutate(row, 'publish', confirm=False)
        row = self.mutate(row, 'publish', confirm=True)
        self.assertEqual(row['status'], 'APPLIED')
        self.assertFalse(row['editable'])
        self.assertEqual((self.root / 'README.md').read_text(), self.candidate)
        history = review.overview(self.root, 'readme', row['id'])
        self.assertEqual(history['review']['status'], 'APPLIED')
        self.assertEqual(history['history'][0]['id'], row['id'])
        self.assertEqual(history['review']['events'][-1]['content_sha256'], review.sha(self.candidate))

    def test_agent_proposal_open_and_publish_only_exact_current_record(self):
        proposal = self.store()
        info = review.overview(self.root, 'readme')
        self.assertEqual(info['proposal']['proposal_id'], proposal['proposal_id'])
        row = self.open(proposal)
        self.assertEqual(row['content'], self.candidate)
        row = self.approve(row)
        self.assertEqual(self.mutate(row, 'publish', confirm=True)['status'], 'APPLIED')
        self.assertEqual((self.root / 'README.md').read_text(), self.candidate)
        self.assertIsNone(review.overview(self.root, 'readme')['proposal'])

    def test_superseded_proposal_never_publishes(self):
        first = self.store()
        row = self.approve(self.open(first))
        second = self.store('run-review-new')
        self.assertNotEqual(first['proposal_id'], second['proposal_id'])
        with self.assertRaises(ValueError):
            self.mutate(row, 'publish', confirm=True)
        self.assertFalse(review.overview(self.root, 'readme', row['id'])['review']['editable'])
        with self.assertRaises(ValueError):
            self.open(first)
        self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_edit_invalidates_approval_and_stale_browser_revision(self):
        row = self.approve(self.open(self.store()))
        changed = self.mutate(row, 'edit', content=self.candidate + '\nAdditional text.\n')
        self.assertIsNone(changed['approved_sha256'])
        with self.assertRaisesRegex(ValueError, 'another session'):
            self.mutate(row, 'decide', decision='APPROVED', reason='Old version', attest=True)
        with self.assertRaises(ValueError):
            self.mutate(changed, 'publish', confirm=True)
        self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_source_change_blocks_approval_even_after_evidence_refresh(self):
        row = self.open(self.store())
        (self.root / 'pom.xml').write_text('<project><changed/></project>\n')
        self.refresh()
        with self.assertRaises(ValueError):
            self.approve(row)
        self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_policy_read_only_and_unregistered_paths_rejected(self):
        self.assertEqual(len(review.targets()), 35)
        with self.assertRaisesRegex(ValueError, 'read-only'):
            review.open_review(self.root, 'patch-protocol', 'current')
        with self.assertRaises(ValueError):
            review.overview(self.root, '../README.md')
        with self.assertRaises(ValueError):
            review.overview(self.root, 'readme', '../escape')

    def test_no_final_newline_preserved(self):
        row = self.open()
        row = self.mutate(row, 'edit', content='# Exact text')
        row = self.approve(row)
        self.mutate(row, 'publish', confirm=True)
        self.assertEqual((self.root / 'README.md').read_bytes(), b'# Exact text')

    def test_structural_blocker_and_explicit_attestation_required(self):
        row = self.open()
        with self.assertRaises(ValueError):
            self.approve(row)
        row = self.mutate(row, 'edit', content=self.candidate)
        with self.assertRaises(ValueError):
            self.mutate(row, 'decide', decision='APPROVED', reason='Checked', attest=False)
        self.assertEqual((self.root / 'README.md').read_text(), self.original)


if __name__ == '__main__':
    unittest.main()
