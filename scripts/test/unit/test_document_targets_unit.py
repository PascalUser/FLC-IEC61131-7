"""Pure registry and legacy-scope contracts."""
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from scripts.src.document_targets import (
    DOCUMENT_TARGETS, REVIEW_MODULES, get_document_target, module_document_path,
)


class DocumentTargetsUnitTests(unittest.TestCase):
    def test_registry_contains_unique_stable_ids_and_safe_paths(self):
        self.assertEqual(len(DOCUMENT_TARGETS), 35)
        paths = [target.path for target in DOCUMENT_TARGETS.values()]
        self.assertEqual(len(paths), len(set(paths)))
        for key, target in DOCUMENT_TARGETS.items():
            self.assertEqual(key, target.target_id)
            self.assertFalse(target.path.is_absolute())
            self.assertNotIn('..', target.path.parts)
            self.assertEqual(target.path.suffix, '.md')
        self.assertEqual(get_document_target('readme').path, Path('README.md'))
        self.assertEqual(get_document_target('thesis-04.1-arbol-sintaxis-ruleblock').category, 'thesis')

    def test_legacy_module_scope_and_rebuild_support_are_unchanged(self):
        self.assertEqual(REVIEW_MODULES, ('parser', 'lexer', 'ast', 'generator', 'repository'))
        self.assertEqual({t.target_id for t in DOCUMENT_TARGETS.values() if t.supports_rebuild},
                         set(REVIEW_MODULES))
        for module in REVIEW_MODULES:
            self.assertEqual(module_document_path(module), f'doc/modules/{module}.md')
        for unsupported in ('readme', 'compiler', 'simulation', '../parser', 'thesis-09-harness'):
            with self.subTest(unsupported=unsupported), self.assertRaises(ValueError):
                module_document_path(unsupported)

    def test_unknown_ids_and_path_aliases_are_rejected(self):
        for value in ('README.md', 'doc/modules/parser.md', '../README.md', '', 'Parser', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                get_document_target(value)

    def test_policy_and_editorial_targets_do_not_declare_an_agent(self):
        for key in ('patch-protocol', 'test-protocol', 'thesis-00-portada', 'thesis-12-bibliografia'):
            self.assertIsNone(get_document_target(key).agent)
        self.assertEqual(get_document_target('readme').agent, 'readme-writer')

    def test_registry_and_records_are_immutable(self):
        with self.assertRaises(TypeError):
            DOCUMENT_TARGETS['alias'] = get_document_target('readme')
        with self.assertRaises(FrozenInstanceError):
            setattr(get_document_target('readme'), 'path', Path('other.md'))


if __name__ == '__main__':
    unittest.main()
