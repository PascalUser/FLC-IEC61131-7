"""Check editable monochrome cover and exact logo embedding in actual Pandoc DOCX."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


@unittest.skipUnless(shutil.which('pandoc'), 'Pandoc unavailable')
class ThesisBrandingTest(unittest.TestCase):
    def test_logo_and_monochrome_cover(self):
        config = ROOT / 'config/pandoc'
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            subprocess.run(['python3', str(config/'build_reference.py')], cwd=work, check=True)
            chapter = work/'chapter.md'
            chapter.write_text('# Introducción\n\nTexto.\n', encoding='utf-8')
            target = work/'test.docx'
            result = subprocess.run(['pandoc', str(ROOT/'doc/thesis/00-portada.md'), str(chapter),
                                     '-d', 'defaults.yaml', '--reference-doc='+str(work/'reference.docx'),
                                     '--resource-path='+str(config)+':'+str(ROOT/'doc/thesis'),
                                     '-o', str(target)], cwd=config, check=True, capture_output=True, text=True)
            self.assertNotIn('Could not fetch resource', result.stderr)
            expected = hashlib.sha256((config/'unicen-logo.png').read_bytes()).hexdigest()
            with zipfile.ZipFile(target) as archive:
                doc = ET.fromstring(archive.read('word/document.xml'))
                styles = ET.fromstring(archive.read('word/styles.xml'))
                media = {hashlib.sha256(archive.read(n)).hexdigest() for n in archive.namelist()
                         if n.startswith('word/media/')}
            self.assertIn(expected, media)
            body = ' '.join(t.text or '' for t in doc.iter(W+'t'))
            self.assertIn('Universidad Nacional del Centro de la Provincia de Buenos Aires', body)
            self.assertNotIn('Índice de figuras', body)
            self.assertNotIn('Figura 1.', body)
            self.assertEqual(len(list(doc.iter(W+'drawing'))), 1)
            names = {s.find(W+'name').get(W+'val'): s for s in styles.findall(W+'style')
                     if s.find(W+'name') is not None}
            for name in ('Thesis Cover Title', 'Heading 1', 'Body Text'):
                style = next(s for n,s in names.items() if n.lower()==name.lower())
                self.assertEqual(style.find(W+'rPr/'+W+'color').get(W+'val'), '171717')
