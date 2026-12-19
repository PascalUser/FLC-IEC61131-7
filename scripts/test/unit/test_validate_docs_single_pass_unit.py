"""The documentation validator reports only the final status of each Mermaid."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str((Path(__file__).resolve().parents[2] / 'src')))
from scripts.src import validate_docs


class SinglePassDocsTests(unittest.TestCase):
    def test_unused_sources_exclude_module_and_readme_links_but_not_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            diagrams = root / 'doc/diagram'
            diagrams.mkdir(parents=True)
            module = root / 'doc/modules/parser.md'
            module.parent.mkdir()
            module.write_text('# Parser\n\n[Overview](../diagram/module.mmd)\n'
                              '\n~~~md\n[Example](../diagram/example.mmd)\n~~~\n')
            (root / 'README.md').write_text('[Index](doc/diagram/index.mmd)\n')
            for name in ('module', 'index', 'example'):
                (diagrams / f'{name}.mmd').write_text('graph TD\nA --> B\n')

            def inspect(on_result):
                for path in sorted(diagrams.glob('*.mmd')):
                    on_result(path.stem, 'OK', '')
                return []

            output = io.StringIO()
            with patch.object(validate_docs, 'ROOT', root), \
                 patch.object(validate_docs, 'DOC_DIR', root / 'doc'), \
                 patch.object(validate_docs, 'DIAGRAMS_SRC_DIR', diagrams), \
                 patch.object(validate_docs, 'inspect_diagrams', side_effect=inspect), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(validate_docs.main(), 0, output.getvalue())
            self.assertIn('example.mmd [UNREFERENCED]', output.getvalue())
            self.assertEqual(output.getvalue().count('[UNREFERENCED]'), 1)
            self.assertTrue((diagrams / 'example.mmd').is_file())

    def test_one_status_per_diagram_and_correct_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(validate_docs, 'ROOT', root), \
                 patch.object(validate_docs, 'find_markdown_files', return_value=[]), \
                 patch.object(validate_docs, 'find_mmd_files', return_value=[root / 'doc/diagram/a.mmd']):
                def inspect(on_result):
                    rows = [('a', 'OK', ''), ('b', 'FAILED', 'missing source')]
                    for row in rows:
                        on_result(*row)
                    return rows
                output = io.StringIO()
                with patch.object(validate_docs, 'inspect_diagrams', side_effect=inspect) as spy, \
                     contextlib.redirect_stdout(output):
                    result = validate_docs.main()
        text = output.getvalue()
        self.assertEqual(result, 1)
        self.assertEqual(text.count('doc/diagram/a.mmd'), 1)
        self.assertEqual(text.count('doc/diagram/b.mmd'), 1)
        self.assertIn('  FAILED: doc/diagram/b.mmd: missing source', text)
        self.assertIn('Total violations: 1', text)
        spy.assert_called_once()


if __name__ == '__main__':
    unittest.main()
