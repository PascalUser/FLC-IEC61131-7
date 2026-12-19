"""0047j review workflow: real Git, local temporary repo, no provider calls."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.src import review_manager as rm
from scripts.src.diagram_evidence import publication, write_catalog
from scripts.src.diagram_reviews import reviewed_diagrams, review_index
from scripts.src.rebuild_module_documentation import _unified_patch, draft_document


class ReviewManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.java = self.put('src/main/java/compiler/parser/Parser.java', 'package compiler.parser; class Parser {}\n')
        self.doc = self.put('doc/modules/parser.md', '# Parser\n\n## Historical section\n\nText.\n')
        self.source = 'a' * 64
        # The existing extractor has its own tests. Explicitly mock snapshot here.
        self.extractor = patch('scripts.src.extract_module_evidence.build_module_evidence', side_effect=lambda *_: self.evidence())
        self.extractor.start(); self.addCleanup(self.extractor.stop)
        self.manager_extractor = patch('scripts.src.review_manager.build_module_evidence', side_effect=lambda *_: self.evidence())
        self.manager_extractor.start(); self.addCleanup(self.manager_extractor.stop)

    def evidence(self):
        return {'module': 'parser', 'snapshot': {'sha256': self.source}, 'source_root': 'src/main/java/compiler/parser',
                'production_files': [{'path': self.java.relative_to(self.root).as_posix(), 'package':'compiler.parser',
                                      'types': [], 'generated_by': None}],
                'packages': [{'name':'compiler.parser','source_files':[self.java.relative_to(self.root).as_posix()]}],
                'import_relations': [], 'related_tests': [], 'specifications': [], 'limitations': []}

    def put(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding='utf-8')
        return file

    def open(self, kind):
        # Legacy direct review operations remain compatible, even though
        # reference documents and rejected items no longer populate the inbox.
        spec = next(x for x in rm.specs(self.root, 'parser') if x['kind'] == kind)
        key, _, _ = rm.fingerprint(self.root, spec, self.source)
        return rm.open_item(self.root, 'parser', key)

    def rendered(self, row):
        # A successful render normally sets this hash through the local UI.
        row['rendered_sha256'] = hashlib.sha256(row['content'].encode()).hexdigest()
        return rm.save(self.root, row)

    def test_document_edit_approve_publish_separate(self):
        old = self.doc.read_text()
        row = self.open('document')
        row = rm.edit(self.root, row['id'], '# Parser\n\nRevised.\n', '', None)
        row = rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed the old section', True)
        self.assertEqual(self.doc.read_text(), old)
        self.assertTrue(any(f['code'] == 'possibly_lost_sections' for f in row['findings']))
        rm.publish(self.root, row['id'])
        self.assertEqual(self.doc.read_text(), '# Parser\n\nRevised.\n')
        self.assertEqual(rm.load(self.root, row['id'])['status'], 'APPLIED')

    def test_blocked_agent_rejected_and_persists(self):
        old = self.doc.read_text()
        new = old + '\n```mermaid\nflowchart LR\n```\n'
        self.put('output/proposed_patches/docs_update_parser.patch', _unified_patch(Path('doc/modules/parser.md'), old, new))
        row = self.open('agent')
        self.assertEqual(row['status'], 'BLOCKED')
        with self.assertRaisesRegex(ValueError, 'blockers'):
            rm.decide(self.root, row['id'], 'APPROVED', 'Review', True)
        rm.decide(self.root, row['id'], 'REJECTED', 'Inline Mermaid')
        self.assertEqual(self.open('agent')['status'], 'REJECTED')
        self.assertEqual(self.doc.read_text(), old)
        self.assertTrue(list((self.root / rm.STORE / 'versions').rglob('*.json')))

    def test_edited_diagram_becomes_referenciable_and_stale_on_change(self):
        file = self.put('doc/diagram/manual.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = rm.edit(self.root, row['id'], 'flowchart LR\nA --> C\n', 'Explicit dependencies', 'package_imports')
        with self.assertRaisesRegex(ValueError, 'Render'):
            rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed against imports', True)
        self.rendered(row)
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed against imports', True)
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> B\n')
        rm.publish(self.root, row['id'])
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> C\n')
        pub = publication(self.root, 'parser', 'package_imports', 'different generated content\n', self.source)
        self.assertEqual(pub['status'], 'PUBLISHED_REVIEWED')
        self.assertEqual(pub['path'], 'doc/diagram/manual.mmd')
        self.assertEqual(len(reviewed_diagrams(self.root, 'parser', self.source)), 1)
        catalog = write_catalog(self.root, self.evidence(), [])
        self.assertEqual(catalog['diagrams'][0]['status'], 'PUBLISHED_REVIEWED')
        self.assertIn('doc/diagram/manual.mmd', review_index(self.root)[0])
        draft = draft_document(self.evidence(), [{'report': {'type':'DIAGRAM_REQUEST','subject':'package_imports'}, 'publication':pub}])
        self.assertIn('../diagram/manual.mmd', draft)
        self.assertIn('author-reviewed external diagram', draft)
        result = rm.inspect_document(self.root, '[Diagram](../diagram/manual.mmd)', 'parser')
        self.assertFalse(any(f['code']=='diagram_semantic_review' for f in result))
        self.source = 'b' * 64
        self.assertEqual(reviewed_diagrams(self.root, 'parser', self.source), [])
        self.assertEqual(review_index(self.root)[1], {})
        self.source = 'a' * 64
        file.write_text('flowchart LR\nA --> D\n')
        self.assertEqual(reviewed_diagrams(self.root, 'parser', self.source), [])
        self.assertEqual(publication(self.root, 'parser', 'package_imports', 'different\n', self.source)['status'], 'PENDING_PUBLICATION')

    def test_external_changes_prevent_publication(self):
        row = self.open('document')
        rm.edit(self.root, row['id'], '# Parser\nUpdated.\n', '', None)
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
        self.doc.write_text('Changed externally\n')
        with self.assertRaisesRegex(ValueError, 'Target changed'):
            rm.publish(self.root, row['id'])
        self.assertEqual(self.doc.read_text(), 'Changed externally\n')

    def test_approval_invalidated_by_edit(self):
        row = self.open('document')
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
        rm.edit(self.root, row['id'], '# Parser\nMore edits\n', '', None)
        with self.assertRaisesRegex(ValueError, 'Approve'):
            rm.publish(self.root, row['id'])

    def test_scope_rejects_multi_file_patch(self):
        old = self.doc.read_text()
        first = _unified_patch(Path('doc/modules/parser.md'), old, '# New\n')
        second = _unified_patch(Path('src/main/java/compiler/parser/Parser.java'), self.java.read_text(), 'Bad\n')
        self.put('output/proposed_patches/docs_update_parser.patch', first + second)
        with self.assertRaisesRegex(ValueError, 'only'):
            self.open('agent')
        self.assertEqual(self.doc.read_text(), old)

    def test_generated_diagram_new_file_review_and_publish(self):
        path = 'doc/diagram/parser_evidence_package_imports.mmd'
        patch_path = 'output/proposed_patches/diagram_parser_package_imports.patch'
        self.put(patch_path, _unified_patch(Path(path), None, 'flowchart LR\nA --> B\n'))
        self.put('output/diagram_catalogs/parser.json', json.dumps({'source_snapshot_sha256': self.source,
                 'diagrams':[{'path':path,'subject':'package_imports','purpose':'Dependencies','proposed_patch':patch_path}]}))
        row = self.open('diagram_patch')
        self.assertIsNone(row['original'])
        self.rendered(row)
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
        self.assertFalse((self.root / path).exists())
        rm.publish(self.root, row['id'])
        self.assertTrue((self.root / path).is_file())

    def test_source_snapshot_change_prevents_approval(self):
        row = self.open('document')
        self.source = 'b' * 64
        with self.assertRaisesRegex(ValueError, 'Source snapshot changed'):
            rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)

    def test_existing_manual_diagram_without_generator_can_be_approved(self):
        file = self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = rm.edit(self.root, row['id'], file.read_text(), 'Architecture', None)
        self.rendered(row)
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
        rm.publish(self.root, row['id'])
        catalog = write_catalog(self.root, self.evidence(), [])
        self.assertEqual(catalog['diagrams'][0]['status'], 'PUBLISHED_REVIEWED')
        self.assertEqual(catalog['diagrams'][0]['subject'], None)


    def test_unchanged_current_file_can_be_reviewed_again(self):
        file = self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = rm.edit(self.root, row['id'], file.read_text(), 'Architecture', None)
        self.rendered(row)
        rm.decide(self.root, row['id'], 'APPROVED', 'First review', True)
        rm.publish(self.root, row['id'])
        row = rm.reopen(self.root, row['id'])
        self.assertEqual(row['status'], 'REVIEW_REQUIRED')
        self.assertIn('APPROVED', [event['status'] for event in row['events']])
        rm.edit(self.root, row['id'], 'flowchart LR\nA --> C\n', 'New view', None)
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> B\n')

    def test_evidence_is_read_only_and_current_document_hidden(self):
        self.put('output/document_drafts/parser.md', '# Deterministic draft\n')
        self.put('output/evidence/modules/parser.json', json.dumps(self.evidence()))
        self.put('output/proposed_patches/docs_rebuild_parser.patch',
                 _unified_patch(Path('doc/modules/parser.md'), self.doc.read_text(), '# Draft\n'))
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'], [])
        self.assertEqual({r['id'] for r in listing['evidence']}, {'draft', 'inventory'})
        self.assertEqual(rm.open_evidence(self.root, 'parser', 'draft')['content'], '# Deterministic draft\n')
        self.assertEqual(rm.inventory(self.root, 'parser')['history'], [])
        with self.assertRaises(ValueError):
            rm.open_evidence(self.root, 'parser', '../doc/modules/parser.md')

    def test_diagram_approval_moves_and_publication_deduplicates(self):
        # Exercise both a new diagram and an update to an existing diagram.
        for name, base in [('package_imports', None),
                           ('initialization_composite', 'classDiagram\nclass Old\n')]:
            with self.subTest(subject=name):
                path = f'doc/diagram/parser_evidence_{name}.mmd'
                if base is not None:
                    self.put(path, base)
                patch_path = f'output/proposed_patches/diagram_parser_{name}.patch'
                self.put(patch_path, _unified_patch(Path(path), base, 'classDiagram\nclass New\n'))
                self.put('output/diagram_catalogs/parser.json', json.dumps({
                    'source_snapshot_sha256': self.source,
                    'diagrams': [{'path': path, 'subject': name, 'purpose': 'Architecture',
                                  'proposed_patch': patch_path}]}))
                def entries():
                    return [i for i in rm.inventory(self.root, 'parser')['items'] if i['path'] == path]
                item = next(i for i in entries() if i['view'] == 'proposals')
                row = rm.open_item(self.root, 'parser', item['id'])
                self.rendered(row)
                rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
                self.assertEqual([(i['view'], i['status']) for i in entries()], [('diagrams', 'APPROVED')])
                self.assertEqual(rm.optional(self.root, path), None if base is None else base.encode())
                rm.publish(self.root, row['id'])
                # No offline run: the catalog and old patch remain unchanged.
                self.assertEqual([(i['view'], i['status']) for i in entries()], [('diagrams', 'PUBLISHED_REVIEWED')])
                self.assertEqual(entries()[0]['kind'], 'diagram')
                self.assertEqual((self.root / path).read_text(), 'classDiagram\nclass New\n')
                self.assertTrue((self.root / patch_path).is_file())
                published = rm.open_item(self.root, 'parser', entries()[0]['id'])
                self.assertEqual(published['status'], 'APPLIED')
                self.assertEqual(entries()[0]['status'], 'PUBLISHED_REVIEWED')
                # Direct edits invalidate the attestation, but must not revive
                # the already-consumed patch against a different base.
                self.put(path, 'classDiagram\nclass Edited\n')
                self.assertEqual(len(entries()), 1)
                self.assertEqual(entries()[0]['kind'], 'diagram')
                self.assertNotEqual(entries()[0]['status'], 'PUBLISHED_REVIEWED')

    def test_agent_decisions_leave_proposals(self):
        old = self.doc.read_text()
        self.put('output/proposed_patches/docs_update_parser.patch',
                 _unified_patch(Path('doc/modules/parser.md'), old, '# Approved draft\n'))
        row = self.open('agent')
        rm.decide(self.root, row['id'], 'REJECTED', 'Needs refinement')
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'], [])
        self.assertEqual(listing['history'][0]['status'], 'REJECTED')
        rm.decide(self.root, row['id'], 'APPROVED', 'Reconsidered', True)
        self.assertEqual(rm.inventory(self.root, 'parser')['items'][0]['view'], 'approved')
        rm.publish(self.root, row['id'])
        self.assertEqual(rm.inventory(self.root, 'parser')['items'], [])
        self.assertEqual(self.doc.read_text(), '# Approved draft\n')

    def test_history_excludes_opened_audited_and_edited_diagrams(self):
        self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        self.assertEqual(row['status'], 'REVIEW_REQUIRED')
        self.assertEqual(rm.inventory(self.root, 'parser')['history'], [])
        rm.edit(self.root, row['id'], 'flowchart LR\nA --> C\n', 'Purpose', None)
        rm.audit(self.root, row['id'])
        self.assertEqual(rm.inventory(self.root, 'parser')['history'], [])

    def test_history_exact_versions_and_resume_rejected(self):
        self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = rm.edit(self.root, row['id'], 'flowchart LR\nA --> C\n', 'Purpose', None)
        rm.decide(self.root, row['id'], 'REJECTED', 'Incorrect relation')
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'][0]['status'], 'REJECTED')
        rejected = listing['history'][0]
        self.assertTrue(rejected['current'])
        self.assertTrue(rejected['can_resume'])
        self.assertEqual(rejected['active_view'], 'diagrams')
        rm.reopen(self.root, row['id'])
        rm.edit(self.root, row['id'], 'flowchart LR\nA --> D\n', 'Revised purpose', None)
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'][0]['status'], 'EDITED')
        self.assertFalse(listing['history'][0]['current'])
        old = rm.open_history(self.root, 'parser', row['id'], rejected['version'])
        self.assertEqual(old['content'], 'flowchart LR\nA --> C\n')
        self.assertEqual(old['status'], 'REJECTED')
        self.assertEqual(old['reason'], 'Incorrect relation')
        row = self.rendered(rm.load(self.root, row['id']))
        rm.decide(self.root, row['id'], 'APPROVED', 'Corrected relation', True)
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual([i['status'] for i in listing['history']], ['APPROVED', 'REJECTED'])
        self.assertEqual(listing['items'][0]['status'], 'APPROVED')
        self.assertTrue(listing['history'][0]['current'])
        rm.publish(self.root, row['id'])
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'][0]['status'], 'PUBLISHED_REVIEWED')
        self.assertEqual(listing['history'][0]['status'], 'APPLIED')
        self.assertTrue(listing['history'][0]['current'])
        self.assertEqual(listing['history'][0]['active_id'], listing['items'][0]['id'])
        rm.open_item(self.root, 'parser', listing['items'][0]['id'])
        self.assertEqual(len(rm.inventory(self.root, 'parser')['history']), 2)
        self.source = 'b' * 64
        listing = rm.inventory(self.root, 'parser')
        self.assertFalse(any(i['current'] for i in listing['history']))
        self.assertEqual(listing['items'][0]['status'], 'PENDING')

    def test_rejected_generated_update_is_visible_on_existing_diagram(self):
        path = 'doc/diagram/parser_evidence_package_imports.mmd'
        base = 'flowchart LR\nA --> B\n'
        self.put(path, base)
        patch_path = 'output/proposed_patches/diagram_parser_package_imports.patch'
        self.put(patch_path, _unified_patch(Path(path), base, 'flowchart LR\nA --> C\n'))
        self.put('output/diagram_catalogs/parser.json', json.dumps({
            'source_snapshot_sha256': self.source, 'diagrams': [{'path': path,
            'subject':'package_imports','purpose':'Dependencies','proposed_patch':patch_path}]}))
        row = self.open('diagram_patch')
        rm.decide(self.root, row['id'], 'REJECTED', 'Keep original')
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual([(i['view'], i['kind']) for i in listing['items']], [('diagrams','diagram')])
        self.assertEqual(listing['items'][0]['related_decision']['reason'], 'Keep original')
        self.assertTrue(listing['history'][0]['can_resume'])
        self.assertEqual(listing['history'][0]['active_id'], listing['items'][0]['id'])
        rm.reopen(self.root, row['id'])
        listing = rm.inventory(self.root, 'parser')
        self.assertTrue(any(i['view'] == 'proposals' for i in listing['items']))
        self.assertFalse(listing['history'][0]['current'])

    def test_opened_existing_row_cannot_mask_new_publication(self):
        path = 'doc/diagram/parser_evidence_package_imports.mmd'
        base = 'flowchart LR\nA --> B\n'
        self.put(path, base)
        old = self.open('diagram')
        self.assertEqual(old['status'], 'REVIEW_REQUIRED')
        patch_path = 'output/proposed_patches/diagram_parser_package_imports.patch'
        self.put(patch_path, _unified_patch(Path(path), base, 'flowchart LR\nA --> C\n'))
        self.put('output/diagram_catalogs/parser.json', json.dumps({
            'source_snapshot_sha256':self.source,'diagrams':[{'path':path,
            'subject':'package_imports','purpose':'Dependencies','proposed_patch':patch_path}]}))
        row = self.open('diagram_patch')
        row = rm.edit(self.root, row['id'], base, 'Keep existing', 'package_imports')
        self.rendered(row)
        rm.decide(self.root, row['id'], 'APPROVED', 'Confirmed', True)
        rm.publish(self.root, row['id'])
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual([(i['kind'],i['status']) for i in listing['items']], [('diagram','PUBLISHED_REVIEWED')])
        opened = rm.open_item(self.root, 'parser', old['id'])
        self.assertEqual(opened['status'], 'APPLIED')
        self.assertEqual(len(rm.inventory(self.root, 'parser')['history']), 1)

    def test_reset_archives_all_generated_state_and_optionally_attestations(self):
        path = 'doc/diagram/architecture.mmd'
        file = self.put(path, 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = rm.edit(self.root, row['id'], file.read_text(), 'Purpose', None)
        self.rendered(row)
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
        rm.publish(self.root, row['id'])
        approval = self.root / 'doc/reviews/parser/architecture.mmd.json'
        evidence = self.put('output/evidence/modules/parser.json', '{}')
        checkpoint = self.put('output/agent_sessions/review_ui_parser/checkpoint.json', '{}')
        proposal = self.put('output/proposed_patches/docs_update_parser.patch', 'old patch')
        requests = self.put('output/requests/registry/example.json', '{}')
        old_inventory = self.put('output/documentation_evidence.json', '{}')
        with self.assertRaises(ValueError):
            rm.reset_workspace(self.root, 'wrong')
        self.assertTrue(evidence.exists())
        result = rm.reset_workspace(self.root, 'RESET')
        archive = self.root / result['archive']
        for target in [evidence, checkpoint, proposal, requests, old_inventory, self.root / rm.STORE]:
            self.assertFalse(target.exists())
            self.assertTrue((archive / target.relative_to(self.root)).exists())
        self.assertTrue(approval.exists())
        self.assertTrue(self.doc.exists())
        self.assertTrue(self.java.exists())
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> B\n')
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['history'], [])
        self.assertEqual(listing['evidence'], [])
        self.assertEqual(listing['items'][0]['status'], 'PUBLISHED_REVIEWED')
        self.assertTrue((archive / 'reset.json').exists())
        result = rm.reset_workspace(self.root, 'RESET', True)
        self.assertFalse(approval.exists())
        self.assertTrue((self.root / result['archive'] / approval.relative_to(self.root)).exists())
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> B\n')
        self.assertEqual(rm.inventory(self.root, 'parser')['items'][0]['status'], 'PENDING')
        self.assertTrue(archive.exists())

    def test_reset_preflight_rejects_symlink_without_archiving(self):
        evidence = self.put('output/evidence/modules/parser.json', '{}')
        outside = self.root / 'doc'
        (self.root / 'output/requests').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            rm.reset_workspace(self.root, 'RESET')
        self.assertTrue(evidence.exists())
        self.assertTrue(self.doc.exists())

    def test_reset_rolls_back_already_moved_directories_on_failure(self):
        evidence = self.put('output/evidence/modules/parser.json', '{}')
        state = self.put(rm.STORE + '/records/test.json', '{}')
        original_replace = rm.os.replace
        def failing_replace(src, dst):
            if src == evidence.parent:
                raise OSError('Injected move failure')
            return original_replace(src, dst)
        with patch('scripts.src.review_manager.os.replace', side_effect=failing_replace):
            with self.assertRaisesRegex(ValueError, 'Reset failed'):
                rm.reset_workspace(self.root, 'RESET')
        self.assertTrue(evidence.exists())
        self.assertTrue(state.exists())
        self.assertTrue(self.doc.exists())

    def test_existing_diagram_label_and_metadata_only_registration(self):
        file = self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        original = file.read_bytes()
        before = file.stat().st_mtime_ns
        item = rm.inventory(self.root, 'parser')['items'][0]
        self.assertEqual(item['display_status'], 'EXISTING_NOT_REVIEWED')
        row = self.open('diagram')
        self.assertEqual(rm.inventory(self.root, 'parser')['items'][0]['display_status'],
                         'EXISTING_NOT_REVIEWED')
        row = rm.edit(self.root, row['id'], row['content'], 'Architecture', None)
        with self.assertRaisesRegex(ValueError, 'Render'):
            rm.register_approval(self.root, row['id'], 'Reviewed', True)
        self.rendered(row)
        with self.assertRaisesRegex(ValueError, 'attestation'):
            rm.register_approval(self.root, row['id'], 'Reviewed', False)
        result = rm.register_approval(self.root, row['id'], 'Reviewed', True)
        self.assertEqual(result['status'], 'APPLIED')
        self.assertEqual(file.read_bytes(), original)
        self.assertEqual(file.stat().st_mtime_ns, before)
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(len(listing['items']), 1)
        self.assertEqual(listing['items'][0]['display_status'], 'PUBLISHED_REVIEWED')
        self.assertEqual(len(listing['history']), 1)
        self.assertEqual(listing['history'][0]['display_status'], 'APPROVAL_REGISTERED')
        self.assertTrue(listing['history'][0]['current'])
        self.assertEqual(len(reviewed_diagrams(self.root, 'parser', self.source)), 1)
        self.assertEqual(write_catalog(self.root, self.evidence(), [])['diagrams'][0]['status'],
                         'PUBLISHED_REVIEWED')

    def test_changed_diagram_requires_explicit_publication(self):
        file = self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = rm.edit(self.root, row['id'], 'flowchart LR\nA --> C\n', 'Architecture', None)
        self.rendered(row)
        self.assertEqual(rm.inventory(self.root, 'parser')['items'][0]['display_status'],
                         'CHANGES_REVIEW_REQUIRED')
        with self.assertRaisesRegex(ValueError, 'publish changes'):
            rm.register_approval(self.root, row['id'], 'Reviewed', True)
        rm.decide(self.root, row['id'], 'APPROVED', 'Reviewed', True)
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> B\n')
        rm.publish(self.root, row['id'])
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> C\n')

    def test_metadata_edit_preserves_exact_render_but_content_edit_invalidates(self):
        self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.rendered(self.open('diagram'))
        rendered = row['rendered_sha256']
        row = rm.edit(self.root, row['id'], row['content'], 'New purpose', None)
        self.assertEqual(row['rendered_sha256'], rendered)
        row = rm.edit(self.root, row['id'], 'flowchart LR\nA --> C\n', 'New purpose', None)
        self.assertIsNone(row['rendered_sha256'])

    def test_assets_are_read_only_and_exclude_symlinks_and_non_raster(self):
        import base64
        paths = ['doc/assets/chart.png', 'doc/assets/rendered_diagrams/diagram.png']
        # Minimal PNG fixture: this tests safe byte transport, not a renderer.
        image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jr1sAAAAASUVORK5CYII=')
        for path in paths:
            file = self.put(path, '')
            file.write_bytes(image)
        self.put('doc/assets/unsafe.svg', '<svg/>')
        (self.root / 'doc/assets/link.png').symlink_to(self.java)
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'], [])
        self.assertEqual(listing['history'], [])
        self.assertEqual({i['path']: i['status'] for i in listing['assets']},
                         {paths[0]: 'EXISTING_IMAGE', paths[1]: 'DERIVED_IMAGE'})
        opened = rm.open_asset(self.root, paths[1])
        self.assertEqual(base64.b64decode(opened['image']), image)
        self.assertEqual(opened['mime'], 'image/png')
        for invalid in ['doc/assets/link.png', 'doc/assets/unsafe.svg', '../chart.png', self.java.as_posix()]:
            with self.assertRaises(ValueError):
                rm.open_asset(self.root, invalid)
        self.assertFalse((self.root / rm.STORE).exists())

    def test_generated_charts_are_read_only_and_other_output_is_private(self):
        chart = 'output/charts/general_statistics.png'
        self.put(chart, '').write_bytes(b'\x89PNG\r\n\x1a\n')
        self.put('output/agent_sessions/private.png', 'private')
        items = {item['path']: item['status'] for item in rm.asset_items(self.root)}
        self.assertEqual(items[chart], 'DERIVED_IMAGE')
        self.assertNotIn('output/agent_sessions/private.png', items)
        self.assertEqual(rm.open_asset(self.root, chart)['mime'], 'image/png')
        with self.assertRaises(ValueError):
            rm.open_asset(self.root, 'output/agent_sessions/private.png')

    def test_existing_approval_becomes_unreviewed_when_snapshot_changes(self):
        self.put('doc/diagram/architecture.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = self.rendered(rm.edit(self.root, row['id'], row['content'], 'Architecture', None))
        rm.register_approval(self.root, row['id'], 'Reviewed', True)
        self.source = 'b' * 64
        listing = rm.inventory(self.root, 'parser')
        self.assertEqual(listing['items'][0]['display_status'], 'EXISTING_NOT_REVIEWED')
        self.assertFalse(listing['history'][0]['current'])

    def test_local_http_token_and_explicit_publish(self):
        import threading
        import urllib.error
        import urllib.request
        from scripts.src.review_ui import ReviewServer
        server = ReviewServer(self.root, 0, None)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(path, value=None, valid=True):
            headers = {'Origin': base, 'X-Review-Token': server.token if valid else 'bad',
                       'Content-Type': 'application/json'}
            req = urllib.request.Request(
                base + path,
                data=json.dumps(value).encode() if value is not None else None,
                headers=headers,
                )
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.read()

        def assert_http_error(expected_code: int, path: str, value=None, valid: bool = True) -> None:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                call(path, value, valid)
            err = ctx.exception
            assert isinstance(err, urllib.error.HTTPError)
            self.assertEqual(err.code, expected_code)

        self.assertIn(b'Harness Review', call('/'))
        self.put('doc/assets/rendered_diagrams/diagram.png', '').write_bytes(b'\x89PNG\r\n\x1a\n')
        self.assertEqual(json.loads(call('/api/asset?name=doc/assets/rendered_diagrams/diagram.png'))['status'],
                         'DERIVED_IMAGE')
        assert_http_error(400, '/api/asset?name=../.env')
        self.put('output/document_drafts/parser.md', '# Read-only draft\n')
        self.assertEqual(json.loads(call('/api/evidence?module=parser&name=draft'))['content'], '# Read-only draft\n')
        self.assertEqual(json.loads(call('/api/items?module=parser'))['history'], [])
        old = self.doc.read_text()
        self.put('output/proposed_patches/docs_update_parser.patch',
                 _unified_patch(Path('doc/modules/parser.md'), old, '# Parser\nReviewed.\n'))
        item = next(i for i in json.loads(call('/api/items?module=parser'))['items'] if i['kind'] == 'agent')
        key = item['id']
        assert_http_error(403, '/api/open', {'module': 'parser', 'id': key}, False)
        call('/api/open', {'module': 'parser', 'id': key})
        call('/api/edit', {'id': key, 'content': '# Parser\nReviewed.\n', 'purpose': '', 'subject': None})
        call('/api/decide', {'id': key, 'decision': 'APPROVED', 'reason': 'Reviewed', 'attest': True})
        self.assertIn('Historical section', self.doc.read_text())
        call('/api/publish', {'id': key, 'confirm': True})
        self.assertEqual(self.doc.read_text(), '# Parser\nReviewed.\n')
        history = json.loads(call('/api/items?module=parser'))['history']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['status'], 'APPLIED')
        saved = json.loads(call('/api/history?module=parser&id=' + key + '&version=' + history[0]['version']))
        self.assertEqual(saved['content'], '# Parser\nReviewed.\n')
        assert_http_error(403, '/api/reset', {'confirmation': 'RESET'}, False)
        assert_http_error(400, '/api/reset', {'confirmation': 'wrong'})
        with patch.object(server, 'running', return_value=True):
            assert_http_error(400, '/api/reset', {'confirmation': 'RESET'})
        from scripts.src.workspace_lock import workspace_lock
        with workspace_lock(self.root):
            self.assertTrue(json.loads(call('/api/run'))['workspace_busy'])
            assert_http_error(409, '/api/run', {'module': 'parser', 'live': False})
            assert_http_error(409, '/api/reset', {'confirmation': 'RESET'})
            assert_http_error(409, '/api/publish', {'id': key, 'confirm': True})
            self.assertEqual(self.doc.read_text(), '# Parser\nReviewed.\n')
        self.assertFalse(json.loads(call('/api/run'))['workspace_busy'])
        file = self.put('doc/diagram/existing.mmd', 'flowchart LR\nA --> B\n')
        row = self.open('diagram')
        row = self.rendered(rm.edit(self.root, row['id'], row['content'], 'Architecture', None))
        payload = {'id': row['id'], 'reason': 'Reviewed', 'attest': True, 'confirm': True}
        assert_http_error(400, '/api/register_approval', {**payload, 'confirm': False})
        assert_http_error(403, '/api/register_approval', payload, False)
        self.assertEqual(json.loads(call('/api/register_approval', payload))['status'], 'APPLIED')
        self.assertEqual(file.read_text(), 'flowchart LR\nA --> B\n')
        archive = json.loads(call('/api/reset', {'confirmation': 'RESET'}))['archive']
        self.assertTrue((self.root / archive).is_dir())
        self.assertEqual(json.loads(call('/api/items?module=parser'))['history'], [])
        self.assertEqual(self.doc.read_text(), '# Parser\nReviewed.\n')

if __name__ == '__main__':
    unittest.main()
