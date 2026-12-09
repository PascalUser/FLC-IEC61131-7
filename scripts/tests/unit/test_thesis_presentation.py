"""Validate the generated reference styles and actual Pandoc front matter."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as et

ROOT = Path(__file__).resolve().parents[3]
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


@unittest.skipUnless(shutil.which('pandoc'), 'Pandoc unavailable')
class ThesisPresentationTest(unittest.TestCase):
    def test_cover_summary_and_contents_have_separate_roles(self):
        config = ROOT / 'config/pandoc'
        cover = ROOT / 'doc/thesis/00-portada.md'
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            subprocess.run(['python3', str(config/'build_reference.py')], cwd=work, check=True)
            chapter = work/'chapter.md'
            chapter.write_text('# Primer capítulo\n\nContenido.\n', encoding='utf-8')
            target = work/'thesis.docx'
            subprocess.run(['pandoc', str(cover), str(chapter), '-d', 'defaults.yaml',
                            '--reference-doc='+str(work/'reference.docx'), '-o', str(target)],
                           cwd=config, check=True)
            with zipfile.ZipFile(target) as archive:
                doc = et.fromstring(archive.read('word/document.xml'))
                styles = et.fromstring(archive.read('word/styles.xml'))
            paras = doc.findall('.//'+W+'p')
            text = lambda p: ''.join(t.text or '' for t in p.iter(W+'t'))
            names = {s.get(W+'styleId'):s.find(W+'name').get(W+'val')
                     for s in styles.findall(W+'style') if s.find(W+'name') is not None}
            def style(p):
                x = p.find(W+'pPr/'+W+'pStyle')
                return names.get(x.get(W+'val'), '') if x is not None else ''
            self.assertTrue(any(style(p) == 'Thesis Cover Title' for p in paras))
            self.assertTrue(any(style(p) == 'Thesis Abstract Heading' and text(p) == 'Resumen' for p in paras))
            self.assertTrue(any(text(p) == 'Índice general' for p in paras))
            self.assertTrue(any('TOC ' in (t.text or '') for t in doc.iter(W+'instrText')))
            heading_texts = [text(p) for p in paras if style(p).lower() == 'heading 1']
            self.assertEqual(heading_texts, ['1Primer capítulo'])
            for name in ('Thesis Abstract Heading', 'TOC Heading'):
                matching = [s for s in styles.findall(W+'style')
                            if names.get(s.get(W+'styleId'), '').lower() == name.lower()]
                self.assertEqual(len(matching),1)
                self.assertIsNotNone(matching[0].find(W+'pPr/'+W+'pageBreakBefore'))

    def test_rebuilt_styles_and_cover_parts_are_reproducible(self):
        generator = ROOT / 'config/pandoc/build_reference.py'
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            snapshots = []
            for _ in range(2):
                subprocess.run(['python3', str(generator)], cwd=work, check=True)
                with zipfile.ZipFile(work/'reference.docx') as package:
                    snapshots.append(package.read('word/styles.xml'))
            self.assertEqual(*snapshots)
            styles = {s.get(W+'styleId'): s for s in et.fromstring(snapshots[0]).findall(W+'style')}
            for name, family in [('BodyText', 'Liberation Serif'), ('SourceCode', 'Liberation Mono')]:
                self.assertEqual(styles[name].find(W+'rPr/'+W+'rFonts').get(W+'ascii'), family)
            self.assertIsNotNone(styles['Heading1'].find(W+'pPr/'+W+'pageBreakBefore'))
            self.assertIsNone(styles['Heading2'].find(W+'pPr/'+W+'pageBreakBefore'))
            self.assertIsNotNone(styles['CaptionedFigure'].find(W+'pPr/'+W+'keepNext'))
            self.assertIsNotNone(styles['Table'].find(W+'trPr/'+W+'cantSplit'))
