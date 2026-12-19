"""Exercise the actual Markdown filter, figure anchors, and DOCX sections."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Cm
from scripts.src.layout_thesis_sheets import layout

ROOT = Path(__file__).resolve().parents[3]


@unittest.skipUnless(shutil.which('pandoc'), 'Pandoc unavailable')
class ReadingPlateTests(unittest.TestCase):
    def test_landscape_plate_between_two_portrait_sections(self):
        config = ROOT / 'config/pandoc'
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            subprocess.run(['python3', str(config/'build_reference.py')], cwd=work, check=True)
            source = work/'plate.md'
            source.write_text('Before\n\n::: {#thesis-contents}\n:::\n\n::: {.figure-sheet}\n\n'
                              '# Detail\n\n![Example](unicen-logo.png){#fig-detail}\n\n'
                              'Interpretation.\n\n:::\n\nAfter.\n', encoding='utf-8')
            raw = work/'raw.docx'
            final = work/'result.docx'
            subprocess.run(['pandoc', str(source), '-d', 'defaults.yaml',
                            '--reference-doc='+str(work/'reference.docx'), '-o', str(raw)],
                           cwd=config, check=True)
            self.assertEqual(layout(raw, final), 1)
            doc = Document(final)
            self.assertEqual([s.orientation for s in doc.sections],
                             [WD_ORIENT.PORTRAIT, WD_ORIENT.LANDSCAPE, WD_ORIENT.PORTRAIT])
            self.assertEqual([s.different_first_page_header_footer for s in doc.sections],
                             [True, False, False])
            self.assertAlmostEqual(doc.sections[1].page_width.cm, 42, places=2)
            self.assertLessEqual(doc.inline_shapes[0].height, Cm(17.8))
            self.assertEqual(len(doc.inline_shapes), 1)
            with zipfile.ZipFile(final) as archive:
                xml = archive.read('word/document.xml').decode()
            for token in ['Figura 1.', 'Índice de figuras', 'Índice general', 'w:anchor="fig-detail"',
                          'w:name="fig-detail"', 'Interpretation.', 'After.']:
                self.assertIn(token, xml)
