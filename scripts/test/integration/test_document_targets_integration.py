"""Registry-backed inventory and review compatibility on real temporary files."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.src.audit_documentation_evidence import audit_documentation
from scripts.src.document_targets import DOCUMENT_TARGETS, REVIEW_MODULES, registered_document_paths
from scripts.src import review_manager

ROOT = Path(__file__).resolve().parents[3]


class DocumentTargetsIntegrationTests(unittest.TestCase):
    def test_registered_paths_match_current_repository(self):
        for target in DOCUMENT_TARGETS.values():
            with self.subTest(target=target.target_id):
                self.assertTrue((ROOT / target.path).is_file())
        self.assertEqual(review_manager.MODULES, REVIEW_MODULES)

    def test_inventory_includes_registered_files_only_without_modifying_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registered = ('README.md', 'doc/HARNESS_ENVIRONMENT.md', 'doc/TEST_PROTOCOL.md',
                          'doc/modules/lexer.md', 'doc/thesis/09-harness.md')
            excluded = ('doc/modules/new.md', 'doc/thesis/99-draft.md', 'doc/notes.md',
                        '.opencode/agents/README.md', 'output/README.md')
            for name in registered + excluded:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('Run `./gradlew test`.\n', encoding='utf-8')
            before = {p: p.read_bytes() for p in root.rglob('*.md')}
            report = audit_documentation(root)
            self.assertEqual(report['sources'], sorted(registered))
            self.assertEqual({finding['path'] for finding in report['findings']}, set(registered))
            self.assertEqual({p: p.read_bytes() for p in root.rglob('*.md')}, before)

    def test_registered_file_and_directory_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'repo'
            root.mkdir()
            outside = Path(tmp) / 'external'
            outside.mkdir()
            secret = outside / 'README.md'
            secret.write_text('external content', encoding='utf-8')
            (root / 'README.md').symlink_to(secret)
            with self.assertRaisesRegex(ValueError, 'Unsafe document target symlink'):
                registered_document_paths(root)
            (root / 'README.md').unlink()
            (root / 'doc').symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'Unsafe document target symlink'):
                audit_documentation(root)

    def test_existing_review_specs_keep_same_path_and_reject_nonlegacy_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / 'doc/modules/parser.md'
            doc.parent.mkdir(parents=True)
            doc.write_text('# Parser\n', encoding='utf-8')
            proposal = root / 'output/proposed_patches/docs_update_parser.patch'
            proposal.parent.mkdir(parents=True)
            proposal.write_text('fixture\n', encoding='utf-8')
            specs = review_manager.specs(root, 'parser')
            self.assertEqual(specs, [
                dict(module='parser', kind='agent', path='doc/modules/parser.md',
                     patch='output/proposed_patches/docs_update_parser.patch', title='OpenCode proposal'),
                dict(module='parser', kind='document', path='doc/modules/parser.md', title='Current document'),
            ])
            for target in ('readme', 'compiler', '../parser'):
                with self.subTest(target=target), self.assertRaises(ValueError):
                    review_manager.specs(root, target)

    def test_inventory_imports_in_package_and_script_modes(self):
        for args in (('-m', 'scripts.src.audit_documentation_evidence', '--help'),
                     ('scripts/src/audit_documentation_evidence.py', '--help')):
            with self.subTest(args=args):
                proc = subprocess.run([sys.executable, '-E', *args], cwd=ROOT,
                                      capture_output=True, text=True, timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn('--check', proc.stdout)


if __name__ == '__main__':
    unittest.main()
