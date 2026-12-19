"""Historical bundles and author-assisted revalidation in real Git workspaces."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.src import document_proposals as proposals, document_review as review
from scripts.src.document_evidence import build_document_evidence, report_path
from scripts.src.document_target_audit import audit_target_proposal, proposal_path
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.workspace_lock import workspace_lock


class DocumentRevalidationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.target = get_document_target('harness')
        self.original = '# Harness\nOld text.\n'
        self.candidate = '# Harness\nRevised text.\n'
        self.write(self.target.path, self.original)
        self.write('README.md', '# Project\n')
        self.write('pom.xml', '<project/>\n')
        self.write('scripts/src/validate_docs.py', '# Validator\n')
        self.write('doc/PATCH_PROTOCOL.md', '# Policy\n')
        self.write('doc/reviews/parser/example.mmd.json', '{}\n')
        subprocess.run(['git', 'add', '.'], cwd=self.root, check=True)

    def write(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def refresh(self):
        evidence = build_document_evidence(self.root, self.target)
        atomic_write_json(self.root / report_path(self.target), evidence)
        return evidence

    def store(self, *, inspect_readme=False, run_id='run-initial'):
        evidence = self.refresh()
        sources = [self.target.path.as_posix(), report_path(self.target).as_posix(), 'pom.xml']
        if inspect_readme:
            sources.append('README.md')
        result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Fixture',
                  'patch': review.unified_patch(self.target, self.original, self.candidate),
                  'metadata': {k: 'fixture' for k in proposals.METADATA_FIELDS},
                  'inspected_sources': sources,
                  'evidence': [{'path': sources[1], 'detail': 'Original evidence report'}]}
        with workspace_lock(self.root):
            proposals.begin_proposal_attempt(self.root, self.target, run_id)
            audit = audit_target_proposal(self.root, self.target, result['patch'])
            return proposals.store_document_proposal(self.root, self.target, run_id, result, evidence, audit)

    def preview(self, record):
        return proposals.revalidation_preview(self.root, self.target, record['proposal_id'])

    def revalidate(self, record, *, preview=None, confirm=True):
        if preview is None:
            preview = self.preview(record)
        with workspace_lock(self.root):
            return review.revalidate_proposal(self.root, self.target.target_id, {
                'proposal_id': record['proposal_id'], 'confirm': confirm,
                'reason': 'Reviewed the independent README wording change.',
                'source_snapshot_sha256': preview.get('source_snapshot_sha256')})

    def test_revalidation_creates_new_identity_and_never_transfers_approval(self):
        first = self.store()
        with workspace_lock(self.root):
            row = review.open_review(self.root, 'harness', 'proposal', first['proposal_id'])
            row = review.mutate(self.root, 'harness', row['id'], 'decide', {
                'revision': row['revision'], 'decision': 'APPROVED', 'attest': True, 'reason': 'Checked'})
        self.write('README.md', '# Project\nEditorial change.\n')
        # Even after an offline evidence refresh, retain the original snapshot.
        self.refresh()
        info = review.overview(self.root, 'harness', row['id'])
        self.assertIsNone(info['proposal'])
        self.assertFalse(info['review']['editable'])
        self.assertEqual(info['revalidation']['changed_paths'], ['README.md'])
        with self.assertRaisesRegex(ValueError, 'attestation'):
            self.revalidate(first, confirm=False)
        updated = self.revalidate(first)
        second = proposals.load_current_proposal(self.root, self.target)
        self.assertEqual(updated['proposal_id'], second['proposal_id'])
        self.assertNotEqual(first['proposal_id'], second['proposal_id'])
        self.assertEqual(first['run_id'], second['run_id'])
        self.assertEqual(first['patch'], second['patch'])
        self.assertEqual(first['candidate_sha256'], second['candidate_sha256'])
        self.assertEqual(first['proposal_id'], second['revalidation']['parent_id'])
        info = review.overview(self.root, 'harness')
        report = next(s for s in info['proposal']['consulted_sources'] if s['kind'] == 'evidence-report')
        self.assertEqual(report['source_snapshot_sha256'], first['source_snapshot_sha256'])
        with workspace_lock(self.root):
            with self.assertRaises(ValueError):
                review.mutate(self.root, 'harness', row['id'], 'publish', {
                    'revision': row['revision'], 'confirm': True})
            fresh = review.open_review(self.root, 'harness', 'proposal', second['proposal_id'])
            self.assertEqual(fresh['status'], 'REVIEW_REQUIRED')
            self.assertIsNone(fresh['approved_sha256'])
        self.assertEqual((self.root / self.target.path).read_text(), self.original)
        self.assertEqual(review.inspect_proposal(self.root, 'harness', first['proposal_id'])['record'], first)

    def test_declared_peer_is_mandatory(self):
        record = self.store(inspect_readme=True)
        self.write('README.md', '# Changed\n')
        self.assertIn('README.md', self.preview(record)['reason'])
        with self.assertRaisesRegex(ValueError, 'Mandatory or declared'):
            self.revalidate(record)

    def test_mandatory_files_and_target_changes_are_blocked(self):
        record = self.store()
        for path in ('pom.xml', 'scripts/src/validate_docs.py', 'doc/PATCH_PROTOCOL.md',
                     'doc/reviews/parser/example.mmd.json', self.target.path):
            with self.subTest(path=path):
                original = (self.root / path).read_text()
                self.write(path, original + '\nChanged.\n')
                self.assertFalse(self.preview(record)['eligible'])
                self.write(path, original)
        self.write('README.md', '# Changed\n')
        (self.root / 'pom.xml').unlink()
        self.assertFalse(self.preview(record)['eligible'])

    def test_membership_changes_and_preview_race_are_blocked(self):
        record = self.store()
        self.write('README.md', '# Changed\n')
        preview = self.preview(record)
        self.assertTrue(preview['eligible'])
        self.write('README.md', '# Changed again\n')
        with self.assertRaisesRegex(ValueError, 'since revalidation preview'):
            self.revalidate(record, preview=preview)
        self.write('scripts/src/new.py', '# New\n')
        subprocess.run(['git', 'add', 'scripts/src/new.py'], cwd=self.root, check=True)
        self.assertIn('membership changed', self.preview(record)['reason'])

    def test_failed_attempt_preserves_history_but_cannot_reactivate(self):
        record = self.store()
        with workspace_lock(self.root):
            proposals.begin_proposal_attempt(self.root, self.target, 'run-new')
        info = review.overview(self.root, 'harness')
        self.assertIsNone(info['proposal'])
        self.assertIsNone(info['proposal_history']['latest_id'])
        self.assertIn(record['proposal_id'], info['proposal_history']['ids'])
        old = review.inspect_proposal(self.root, 'harness', record['proposal_id'])
        self.assertFalse(old['editable'])
        self.assertEqual(old['record'], record)
        self.assertEqual(old['evidence']['source_snapshot_sha256'], record['source_snapshot_sha256'])
        with self.assertRaises(ValueError):
            self.revalidate(record)
        with self.assertRaises(ValueError):
            review.open_review(self.root, 'harness', 'proposal', record['proposal_id'])

    def test_legacy_record_without_snapshot_is_read_only(self):
        record = self.store()
        archive = proposals._archive_path(self.root, self.target, record['proposal_id'])
        archive.unlink()  # Simulate a proposal from before the history schema.
        self.write('README.md', '# Changed\n')
        self.refresh()  # The original report has already been overwritten.
        self.assertIn('snapshot unavailable', self.preview(record)['reason'])
        self.assertEqual(review.inspect_proposal(self.root, 'harness', record['proposal_id'])['record'], record)
        with workspace_lock(self.root):
            proposals.begin_proposal_attempt(self.root, self.target, 'run-new')
        self.assertIsNone(review.inspect_proposal(self.root, 'harness', record['proposal_id'])['evidence'])

    def test_legacy_snapshot_can_be_recovered_before_overwrite(self):
        record = self.store()
        proposals._archive_path(self.root, self.target, record['proposal_id']).unlink()
        self.write('README.md', '# Changed\n')
        self.assertTrue(self.preview(record)['eligible'])
        self.revalidate(record)
        self.assertIsNotNone(review.inspect_proposal(self.root, 'harness', record['proposal_id'])['evidence'])

    def test_tampered_archive_or_mirror_is_rejected(self):
        record = self.store()
        self.write('README.md', '# Changed\n')
        path = self.root / proposal_path(self.target)
        patch_text = path.read_text()
        path.write_text('tampered')
        self.assertIn('mirrors', self.preview(record)['reason'])
        path.write_text(patch_text)
        archive = proposals._archive_path(self.root, self.target, record['proposal_id'])
        data = json.loads(archive.read_text())
        data['evidence']['sources'][0]['sha256'] = '0' * 64
        atomic_write_json(archive, data)
        self.assertIn('digest mismatch', self.preview(record)['reason'])
        with self.assertRaises(ValueError):
            review.inspect_proposal(self.root, 'harness', record['proposal_id'])
        with self.assertRaises(ValueError):
            review.inspect_proposal(self.root, 'harness', '../invalid')

    def test_interrupted_revalidation_never_activates_partial_record(self):
        record = self.store()
        self.write('README.md', '# Changed\n')
        preview = self.preview(record)
        with patch.object(proposals, '_atomic_patch', side_effect=OSError('fixture failure')):
            with self.assertRaisesRegex(OSError, 'fixture failure'):
                self.revalidate(record, preview=preview)
        with self.assertRaisesRegex(ValueError, 'No active'):
            proposals.load_current_proposal(self.root, self.target)
        self.assertEqual(review.inspect_proposal(self.root, 'harness', record['proposal_id'])['record'], record)

    def test_full_inventory_not_truncated_to_display_diagnostics(self):
        self.target = get_document_target('readme')
        self.original = '# Project\n'
        self.candidate = '# Project\nRevised text.\n'
        from scripts.src.document_targets import DOCUMENT_TARGETS
        peers = [t.path for t in DOCUMENT_TARGETS.values() if t.category == 'module']
        for peer in peers:
            self.write(peer, '# Module\n')
        java = 'src/main/java/compiler/Example.java'
        self.write(java, 'class Example {}\n')
        subprocess.run(['git', 'add', '.'], cwd=self.root, check=True)
        record = self.store()
        for peer in peers:
            self.write(peer, '# Changed\n')
        self.assertGreater(len(self.preview(record)['changed_paths']), 8)
        self.write(java, 'class Changed {}\n')
        self.assertIn(java, self.preview(record)['reason'])

    def test_repeated_revalidation_preserves_original_agent_digest(self):
        first = self.store()
        self.write('README.md', '# Changed\n')
        self.revalidate(first)
        second = proposals.load_current_proposal(self.root, self.target)
        self.write('README.md', '# Project\n')
        self.revalidate(second)
        third = proposals.load_current_proposal(self.root, self.target)
        self.assertNotEqual(third['proposal_id'], first['proposal_id'])
        self.assertEqual(third['source_snapshot_sha256'], first['source_snapshot_sha256'])
        self.assertEqual(third['revalidation']['agent_source_snapshot_sha256'], first['source_snapshot_sha256'])
        self.assertEqual(third['revalidation']['parent_id'], second['proposal_id'])


if __name__ == '__main__':
    unittest.main()
