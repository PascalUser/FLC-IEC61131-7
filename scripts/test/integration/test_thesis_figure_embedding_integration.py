"""Test explicit Mermaid figure attributes, real DOCX embedding and figure links."""
import base64
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from scripts.src.render_mermaid import prepare_thesis
from scripts.src.verify_thesis_figures import verify

ROOT = Path(__file__).resolve().parents[3]
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jP1sAAAAASUVORK5CYII=')


class ThesisFigureEmbeddingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.chapter = self.root/'doc/thesis/01.md'
        self.diagram = self.root/'doc/diagram/test.mmd'
        self.chapter.parent.mkdir(parents=True)
        self.diagram.parent.mkdir(parents=True)
        self.diagram.write_text('flowchart LR\n A --> B\n', encoding='utf-8')
        self.build = self.root/'output/build'
        self.source = ('::: {#thesis-contents}\n<!-- index -->\n:::\n\n# Chapter\n\n'
                       '[Diagrama](../diagram/test.mmd){#fig-test width=70%}\n\n'
                       '![Otra vista](../diagram/test.mmd){#fig-second width=50%}\n\n'
                       '```markdown\n[Example](../diagram/test.mmd){#fig-example}\n```\n')
        self.chapter.write_text(self.source, encoding='utf-8')
        self.calls = []
        def render(code, target):
            self.calls.append(code)
            target.write_bytes(PNG)
            return True
        self.staged = prepare_thesis(self.root,self.build,render)

    def test_attributes_and_deduplication(self):
        s = (self.staged/'01.md').read_text(encoding='utf-8')
        self.assertIn('{#fig-test width=70%}',s)
        self.assertIn('{#fig-second width=50%}',s)
        self.assertIn('[Example](../diagram/test.mmd){#fig-example}',s)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.chapter.read_text(encoding='utf-8'),self.source)

    @unittest.skipUnless(shutil.which('pandoc'), 'Pandoc unavailable')
    def test_real_docx_figures_and_internal_links(self):
        target = self.build/'thesis.docx'
        subprocess.run(['pandoc',str(self.staged/'01.md'),'-t','docx',
                        '--resource-path='+str(self.build),
                        '--lua-filter='+str(ROOT/'config/pandoc/figures.lua'),
                        '--lua-filter='+str(ROOT/'config/pandoc/thesis.lua'),'-o',str(target)],check=True)
        self.assertEqual(verify(self.build,target),1)
        with zipfile.ZipFile(target) as z:
            xml = z.read('word/document.xml').decode()
        self.assertEqual(xml.count('<w:drawing>'),2)
        self.assertIn('Figura 1.',xml)
        self.assertIn('Figura 2.',xml)
        self.assertIn('Índice de figuras',xml)
        self.assertIn('w:anchor="fig-test"',xml)
        self.assertIn('w:name="fig-test"',xml)
        # A valid DOCX that does not contain the rendered image must fail.
        plain = self.build/'plain.md'
        plain.write_text('# No figure\n',encoding='utf-8')
        subprocess.run(['pandoc',str(plain),'-o',str(target)],check=True)
        with self.assertRaisesRegex(ValueError,'not embedded'):
            verify(self.build,target)
