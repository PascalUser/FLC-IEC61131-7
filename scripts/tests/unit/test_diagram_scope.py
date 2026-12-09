"""Scoped approval contracts; no model, Docker, or browser required."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.diagram_scope import java_digest, scope_evidence, PROFILES
from scripts.diagram_reviews import reviewed_diagrams
import json
import hashlib


class DiagramScopeTests(unittest.TestCase):
    def test_java_format_and_comments_do_not_change_tokens(self):
        self.assertEqual(java_digest(b'class A { void f(int x, int y) {} }'),
                         java_digest(b'/** note */ class A { void f(int x,\n int y) {} }'))

    def test_literals_and_token_boundaries_are_preserved(self):
        for a, b in [(b'a++', b'a+ +'), (b'1.2', b'1 . 2'),
                     (b'"a b"', b'"ab"'), (b'int x', b'intx'),
                     (b'1e+2', b'1e + 2'), (b'a/**/b', b'ab')]:
            with self.subTest(a=a, b=b):
                self.assertNotEqual(java_digest(a), java_digest(b))

    def test_unicode_escape_fails_closed(self):
        self.assertTrue(java_digest(bytes([47,47,32,92,117,48,48,48,97])).startswith('raw:'))

    def test_scope_preserves_approval_but_relevant_changes_invalidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = 'doc/diagrams/example.mmd'
            diagram = root / path
            diagram.parent.mkdir(parents=True)
            diagram.write_text('classDiagram\n    class A\n')
            digest = hashlib.sha256(diagram.read_bytes()).hexdigest()
            source = root / 'src/main/java/compiler/parser/initializations/A.java'
            source.parent.mkdir(parents=True)
            source.write_text('class A {}')
            review = root / 'doc/diagram_reviews/parser/example.mmd.json'
            review.parent.mkdir(parents=True)
            profile = {('parser', path, digest): ('test_v1', ('compiler/parser/initializations/',))}
            with patch.dict(PROFILES, profile, clear=True):
                scope = scope_evidence(root, 'parser', path, digest)
                row = dict(schema_version=2, module='parser', path=path, sha256=digest,
                           source_snapshot_sha256='a'*64, evidence_scope=scope,
                           decision='APPROVED', purpose='Test', reason='Reviewed', subject=None)
                review.write_text(json.dumps(row))
                source.write_text('/** doc */ class A {\n}')
                self.assertEqual(len(reviewed_diagrams(root, 'parser', 'b'*64)), 1)
                unrelated = root / 'src/test/java/Test.java'
                unrelated.parent.mkdir(parents=True)
                unrelated.write_text('class Test {}')
                self.assertEqual(len(reviewed_diagrams(root, 'parser', 'c'*64)), 1)
                source.write_text('class A extends B {}')
                self.assertEqual(reviewed_diagrams(root, 'parser', 'd'*64), [])
                source.write_text('class A {}')
                diagram.write_text('classDiagram\n    class B\n')
                self.assertEqual(reviewed_diagrams(root, 'parser', 'e'*64), [])

    def test_unknown_diagram_has_no_profile(self):
        self.assertIsNone(scope_evidence(Path('.'), 'parser', 'unknown', 'a'*64))
