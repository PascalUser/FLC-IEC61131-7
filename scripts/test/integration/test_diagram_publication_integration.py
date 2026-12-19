"""Publication boundaries: real Git, temporary trees, no model or browser."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str((Path(__file__).resolve().parents[2] / 'src')))
from scripts.src import generate_diagrams as gd
from scripts.src import validate_mermaid_integrity as vm
from scripts.src import validate_docs as vd


class DiagramPublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.directory = self.root / 'doc/diagram'
        self.directory.mkdir(parents=True)
        self.target = self.directory / 'example.mmd'
        self.old = 'flowchart LR\nA --> B\n'
        self.new = 'flowchart LR\nA --> C\n'

    def generate(self, protected=None, reviewed=None):
        with patch.object(gd, 'ROOT', self.root), \
             patch.object(gd, 'DIAGRAMS', {'example': lambda: self.new}), \
             patch('scripts.src.diagram_reviews.review_index', return_value=(protected or set(), reviewed or {})), \
             patch.object(sys, 'argv', ['generate_diagrams.py', 'example']):
            self.assertEqual(gd.main(), 0)
        reports = list((self.root / 'output/diagram_candidates').glob('run-*/report.json'))
        self.assertEqual(len(reports), 1)
        return json.loads(reports[0].read_text())['results'][0]

    def test_changed_diagram_is_candidate_only(self):
        self.target.write_text(self.old)
        row = self.generate()
        self.assertEqual(row['status'], 'REVIEW_REQUIRED')
        self.assertEqual(self.target.read_text(), self.old)
        self.assertEqual((self.root / row['candidate']).read_text(), self.new)
        subprocess.run(['git', 'apply', '--check', '--whitespace=error', row['patch']], cwd=self.root, check=True)

    def test_missing_target_is_not_published(self):
        row = self.generate()
        self.assertFalse(self.target.exists())
        subprocess.run(['git', 'apply', '--check', '--whitespace=error', row['patch']], cwd=self.root, check=True)

    def test_author_owned_diagram_is_never_replaced(self):
        self.target.write_text(self.old)
        relative = 'doc/diagram/example.mmd'
        row = self.generate({relative}, {relative: {'decision': 'APPROVED'}})
        self.assertEqual(row['status'], 'PUBLISHED_REVIEWED')
        self.assertNotIn('patch', row)
        self.assertEqual(self.target.read_text(), self.old)

    def test_stale_author_review_does_not_create_replacement(self):
        self.target.write_text(self.old)
        relative = 'doc/diagram/example.mmd'
        row = self.generate({relative}, {})
        self.assertEqual(row['status'], 'REVIEW_REQUIRED')
        self.assertNotIn('patch', row)
        self.assertEqual(self.target.read_text(), self.old)

    def test_stale_attestation_remains_blocking(self):
        self.target.write_text(self.old)
        with patch.object(vm, 'review_index', return_value=({'doc/diagram/example.mmd'}, {})), \
             patch.object(vm, '_render_mermaid') as render:
            result = vm.validate_diagrams(self.root, {}, cli='mmdc', chrome='chrome')
        self.assertTrue(any('STALE' in error for error in result))
        render.assert_not_called()

    def test_orphan_attestation_is_explicit(self):
        with patch.object(vm, 'review_index', return_value=({'doc/diagram/example.mmd'}, {})):
            result = vm.inspect_diagrams(self.root, {}, cli='mmdc', chrome='chrome')
        self.assertEqual(result[0][1], 'ORPHANED_APPROVAL')

    def test_unregistered_diagram_is_rendered_and_review_pending(self):
        self.target.write_text(self.old)
        with patch.object(vm, 'review_index', return_value=(set(), {})), \
             patch.object(vm, '_render_mermaid', return_value=None) as render:
            result = vm.inspect_diagrams(self.root, {}, cli='mmdc', chrome='chrome')
        self.assertEqual(result[0][1], 'REVIEW_REQUIRED')
        render.assert_called_once()

    def test_missing_reference_blocks_without_requiring_generator(self):
        chapter = self.root / 'doc/modules/parser.md'
        chapter.parent.mkdir()
        with patch.object(vd, 'ROOT', self.root):
            self.assertTrue(vd.validate_mermaid_refs(chapter, '[Diagram](../diagram/example.mmd)'))
            self.target.write_text(self.old)
            self.assertFalse(vd.validate_mermaid_refs(chapter, '[Diagram](../diagram/example.mmd)'))
            self.assertFalse(vd.validate_mermaid_refs(chapter, '```md\n[Example](../diagram/missing.mmd)\n```'))
