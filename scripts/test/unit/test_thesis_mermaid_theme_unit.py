"""Verify thesis theme routing without invoking Chromium."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.src import render_mermaid as renderer


class ThesisMermaidThemeTest(unittest.TestCase):
    def test_theme_only_when_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root/'theme.json'
            config.write_text('{}',encoding='utf-8')
            output = root/'figure.png'
            with patch.object(renderer,'ensure_puppeteer_config'), \
                    patch.object(renderer,'find_chrome_executable',return_value='/fixture/chrome'), \
                    patch.object(renderer.subprocess,'run') as run:
                run.return_value.returncode = 0
                self.assertTrue(renderer.render_mermaid('flowchart LR\nA --> B\n',output))
                self.assertNotIn('-c',run.call_args.args[0])
                self.assertTrue(renderer.render_mermaid('flowchart LR\nA --> B\n',output,
                                                         theme_config=config))
                cmd=run.call_args.args[0]
                self.assertEqual(cmd[cmd.index('-c')+1],str(config))
                self.assertEqual(config.read_text(encoding='utf-8'),'{}')
            with self.assertRaisesRegex(ValueError,'Missing Mermaid theme'):
                renderer.render_mermaid('flowchart LR\nA --> B\n',output,theme_config=root/'missing.json')
