"""Offline structural regressions; no provider calls or tracked writes."""
from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.src.document_proposal_audit import candidate_document, inspect_document
from scripts.src.diagram_evidence import (COMPOSITE_SOURCES, initialization_composite,
                                     package_imports, publication)


class StageCDiagramTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)

    def file(self, path, text):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding='utf-8')
        return f

    def test_inline_mermaid_old_labels_and_missing_diagram(self):
        self.file('src/main/java/compiler/repository/builders/Builder.java',
                  'package compiler.repository.builders; class Builder {}\n')
        self.file('src/main/java/compiler/parser/utils/Resolver.java',
                  'package compiler.parser.utils; class Resolver {}\n')
        content = ('| utils.builders | src/main/java/compiler/repository/builders/ |\n'
                   '`utils.SymbolTable`, `parser.utils.Resolver` and `parser.utils.Missing`\n'
                   '```mermaid\nflowchart LR\n```\n'
                   '[Missing](../diagram/missing.mmd)\n')
        codes = {f['code'] for f in inspect_document(self.root, content)}
        self.assertTrue({'inline_mermaid', 'package_label_mismatch', 'obsolete_package',
                         'missing_diagram', 'missing_java_type'} <= codes)
        clean = ('| repository.builders | src/main/java/compiler/repository/builders/ |\n'
                 '`parser.utils.Resolver`\n')
        self.assertEqual(inspect_document(self.root, clean), [])

    def test_isolated_post_patch_document_and_scope(self):
        doc = self.file('doc/modules/parser.md', 'Old\n')
        patch = ('diff --git a/doc/modules/parser.md b/doc/modules/parser.md\n'
                 '--- a/doc/modules/parser.md\n+++ b/doc/modules/parser.md\n'
                 '@@ -1 +1 @@\n-Old\n+New\n')
        self.assertEqual(candidate_document(self.root, 'parser', patch), 'New\n')
        self.assertEqual(doc.read_text(), 'Old\n')
        with self.assertRaises(ValueError):
            candidate_document(self.root, 'parser', patch.replace('parser.md', 'lexer.md'))

    def test_package_hierarchy_is_nested_and_labels_relative(self):
        evidence = {'production_files': [{'path': 'P', 'package': 'compiler.parser'}],
                    'packages': [{'name': 'compiler.parser'}, {'name': 'compiler.repository'},
                                 {'name': 'compiler.repository.builders'}, {'name': 'compiler.repository.enums'}],
                    'import_relations': [{'source_path': 'P', 'target_package': 'compiler.repository.builders'}]}
        diagram = package_imports(evidence)
        block = diagram.split('["repository"]', 1)[1].split('\n    end', 1)[0]
        self.assertIn('["builders"]', block)
        self.assertIn('["enums"]', block)
        self.assertNotIn('["compiler.repository.builders"]', diagram)
        self.assertEqual(diagram.count('-->'), 1)

    def test_composite_requires_current_declarations_and_containment(self):
        sources = (
            'interface Initialization { void find(); void copy(); }',
            'abstract class LeafInitialization implements Initialization {}',
            'abstract class NodeInitialization implements Initialization { void put() {} }',
            'class StructInitialization extends NodeInitialization { Map<String, Initialization> map; void f(){child.find();} }',
            'class RepeatedInitialization extends NodeInitialization { List<Interval> intervals; class Interval { Initialization initialization; } void f(){interval.initialization.find();} }',
        )
        records = []
        for path, source in zip(COMPOSITE_SOURCES, sources):
            file = self.file(path, source)
            records.append({'path': path, 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()})
        evidence = {'module': 'parser', 'production_files': records}
        diagram = initialization_composite(self.root, evidence)
        self.assertIn('StructInitialization --> Initialization', diagram)
        self.assertIn('Interval --> Initialization', diagram)
        # Existing exact bytes are reused, not duplicated under another name.
        self.file('doc/diagram/reviewed_composite.mmd', diagram)
        result = publication(self.root, 'parser', 'initialization_composite', diagram)
        self.assertEqual(result['path'], 'doc/diagram/reviewed_composite.mmd')
        self.assertEqual(result['status'], 'PUBLISHED_MATCH')
        self.file(COMPOSITE_SOURCES[3], sources[3].replace('Map<String, Initialization>', 'Map<String, Object>'))
        records[3]['sha256'] = hashlib.sha256((self.root / COMPOSITE_SOURCES[3]).read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, 'not verified'):
            initialization_composite(self.root, evidence)


if __name__ == '__main__':
    unittest.main()
