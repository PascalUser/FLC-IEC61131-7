"""Regression: Git-compatible document and Mermaid diffs with/without final LF."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.src.rebuild_module_documentation import _unified_patch

class UnifiedPatchEOFTests(unittest.TestCase):
    def roundtrip(self, previous, current, relative='doc/modules/parser.md'):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            target = root / relative
            target.parent.mkdir(parents=True)
            if previous is not None:
                target.write_bytes(previous.encode('utf-8'))
            patch = _unified_patch(Path(relative), previous, current)
            for args in (['--check', '--whitespace=error'], ['--whitespace=error']):
                result = subprocess.run(['git', 'apply', *args, '-'], cwd=root,
                                        input=patch.encode('utf-8'), capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(target.read_bytes(), current.encode('utf-8'))
            reverse = subprocess.run(['git', 'apply', '--reverse', '--check', '-'],
                                     cwd=root, input=patch.encode('utf-8'), capture_output=True)
            self.assertEqual(reverse.returncode, 0, reverse.stderr.decode())
            return patch

    def test_old_markdown_without_final_lf(self):
        patch = self.roundtrip('# Parser\n\n```\nold\n```', '# Parser\n\nNew draft\n')
        self.assertIn('-```\n\\ No newline at end of file\n', patch)

    def test_new_markdown_without_final_lf(self):
        patch = self.roundtrip('Old\n', 'New')
        self.assertIn('+New\n\\ No newline at end of file\n', patch)

    def test_both_sides_without_final_lf(self):
        patch = self.roundtrip('Old', 'New')
        self.assertEqual(patch.count('\\ No newline at end of file\n'), 2)

    def test_unchanged_eof_context_without_lf(self):
        patch = self.roundtrip('Old\nSame', 'New\nSame')
        self.assertIn(' Same\n\\ No newline at end of file\n', patch)

    def test_new_mermaid_without_final_lf(self):
        self.roundtrip(None, 'flowchart LR\n    A --> B', 'doc/diagram/example.mmd')

    def test_existing_mermaid_without_final_lf(self):
        self.roundtrip('flowchart LR\n    A --> B', 'flowchart LR\n    A --> C\n',
                       'doc/diagram/example.mmd')

    def test_normal_lf_and_unicode_separator(self):
        patch = self.roundtrip('Old\u2028text\n', 'New\u2028text\n')
        self.assertNotIn('\\ No newline at end of file', patch)

    def test_unchanged(self):
        self.assertEqual(_unified_patch(Path('doc/modules/parser.md'), 'Same', 'Same'), '')


if __name__ == '__main__':
    unittest.main()
