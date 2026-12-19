"""Pure target selection and evidence profile boundaries."""
import unittest

from scripts.src.document_evidence import _selected, report_path, resolve_targets, step_token
from scripts.src.document_targets import DOCUMENT_TARGETS, get_document_target


class DocumentEvidenceUnitTests(unittest.TestCase):
    def test_resolves_exact_ids_and_rejects_invalid_selection(self):
        self.assertEqual([t.target_id for t in resolve_targets('readme, harness')],
                         ['readme', 'harness'])
        for value in ('', 'README.md', '../readme', 'readme,', 'readme,readme'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                resolve_targets(value)

    def test_profile_boundaries_and_excluded_paths(self):
        harness = get_document_target('harness')
        module = get_document_target('lexer')
        thesis = get_document_target('thesis-05-analisis-lexico')
        readme = get_document_target('readme')
        self.assertTrue(_selected('scripts/src/process_runner.py', harness))
        self.assertFalse(_selected('src/main/java/compiler/lexer/Lexer.flex', harness))
        self.assertTrue(_selected('src/main/java/compiler/lexer/Lexer.flex', module))
        self.assertFalse(_selected('scripts/src/process_runner.py', module))
        self.assertTrue(_selected('doc/thesis/12-bibliografia.md', thesis))
        self.assertTrue(_selected('pom.xml', readme))
        for target in DOCUMENT_TARGETS.values():
            for path in ('.env', 'output/secret.json', 'handoff/draft.md', '.git/config',
                         'doc/unregistered.md', 'doc/thesis/Tesis.docx'):
                self.assertFalse(_selected(path, target), (target.target_id, path))

    def test_step_tokens_and_report_paths_are_unique(self):
        tokens = [step_token(t) for t in DOCUMENT_TARGETS.values()]
        self.assertEqual(len(tokens), len(set(tokens)))
        for target in DOCUMENT_TARGETS.values():
            self.assertRegex(step_token(target), r'^[a-z][a-z0-9_]*$')
            self.assertEqual(report_path(target).as_posix(),
                             f'output/document_evidence/{target.target_id}.json')


if __name__ == '__main__':
    unittest.main()
