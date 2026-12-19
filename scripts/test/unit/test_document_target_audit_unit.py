"""Isolated target audit rules and immutable registry boundaries."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from scripts.src.document_target_audit import (
    audit_path, audit_target_proposal, inspect_target_document, proposal_path,
)
from scripts.src.document_targets import DOCUMENT_TARGETS, get_document_target


class DocumentTargetAuditUnitTests(unittest.TestCase):
    def test_registered_artifact_paths_are_unique(self):
        targets = list(DOCUMENT_TARGETS.values())
        self.assertEqual(len({audit_path(t) for t in targets}), len(targets))
        self.assertEqual(len({proposal_path(t) for t in targets}), len(targets))
        self.assertEqual(audit_path(get_document_target('readme')).as_posix(),
                         'output/document_audits/targets/readme.json')

    def test_policy_and_forged_targets_cannot_submit_proposals(self):
        target = get_document_target('readme')
        for invalid in (get_document_target('patch-protocol'),
                        replace(target, path=Path('doc/HARNESS.md'))):
            with self.subTest(target=invalid.target_id), self.assertRaisesRegex(ValueError, 'eligible'):
                audit_target_proposal(Path('.'), invalid, '')

    def test_style_and_inline_mermaid_are_blockers(self):
        with tempfile.TemporaryDirectory() as tmp:
            findings = inspect_target_document(Path(tmp), get_document_target('readme'),
                                               'Run `./gradlew test`.\n```mermaid\nA --> B\n```\n')
        self.assertEqual({f['code'] for f in findings},
                         {'gradle-command-in-maven-repository', 'inline_mermaid'})
        self.assertTrue(all(f['severity'] == 'BLOCKER' for f in findings))

    def test_literal_references_are_checked_with_profile_and_wildcard_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            findings = inspect_target_document(root, get_document_target('harness'),
                                               '`scripts/src/missing.py`\n'
                                               '`src/main/java/compiler/Missing.java`\n'
                                               '`src/main/java/**/*.java`\n'
                                               '`scripts/.../example.py`\n')
            self.assertEqual([f['line'] for f in findings], [1, 2])
            self.assertTrue(all(f['code'] == 'missing_source_path' for f in findings))

    def test_diagram_links_resolve_relative_to_actual_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'doc/diagram').mkdir(parents=True)
            (root / 'doc/diagram/lexer.mmd').write_text('flowchart LR\n')
            findings = inspect_target_document(root, get_document_target('lexer'),
                                               '[Diagram](../diagram/lexer.mmd)\n'
                                               '[Missing](../diagram/missing.mmd)\n'
                                               '[Escape](../../../other.mmd)\n'
                                               '[External](https://example.test/diagram.mmd)\n')
            self.assertEqual([(f['code'], f['severity']) for f in findings],
                             [('diagram_semantic_review', 'REVIEW'), ('missing_diagram', 'BLOCKER'),
                              ('unsafe_diagram_path', 'BLOCKER')])


if __name__ == '__main__':
    unittest.main()
