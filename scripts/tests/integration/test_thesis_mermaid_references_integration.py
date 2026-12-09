"""Thesis preparation regressions: render into output/ without rewriting doc/."""
import base64
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.render_mermaid import prepare_thesis

# A valid, one-pixel PNG. Tests exercise the actual Pandoc embed step but
# intentionally do not require Node, Chromium, or a live Mermaid renderer.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jP1sAAAAASUVORK5CYII="
)


class ThesisMermaidReferencesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.chapter = self.root / "doc/thesis/01.md"
        self.diagram = self.root / "doc/diagrams/composite.mmd"
        self.chapter.parent.mkdir(parents=True)
        self.diagram.parent.mkdir(parents=True)
        self.diagram.write_text("classDiagram\nA <|-- B\n", encoding="utf-8")
        self.calls = []

    def renderer(self, code, target):
        self.calls.append(code)
        target.write_bytes(PNG)
        return True

    def prepare(self, text, name="build", renderer=None):
        self.chapter.write_bytes(text.encode("utf-8"))
        old_diagram = self.diagram.read_bytes()
        staged = prepare_thesis(self.root, self.root / "output" / name,
                                self.renderer if renderer is None else renderer)
        self.assertEqual(self.chapter.read_bytes(), text.encode("utf-8"))
        self.assertEqual(self.diagram.read_bytes(), old_diagram)
        return (staged / self.chapter.name).read_text(encoding="utf-8")

    def test_external_links_and_ordinary_images(self):
        asset = self.root / "doc/assets/rendered_diagrams/old.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(PNG)
        text = ("# Architecture\n\n[Composite](../diagrams/composite.mmd)\n\n"
                "![Legacy](../assets/rendered_diagrams/old.png)\n\n"
                "[Source](../modules/parser.md)\n")
        prepared = self.prepare(text)
        self.assertRegex(prepared, r"!\[Composite\]\(rendered_diagrams/diagram_[0-9a-f]{64}\.png\)")
        self.assertIn("![Legacy](../assets/rendered_diagrams/old.png)", prepared)
        self.assertIn("[Source](../modules/parser.md)", prepared)
        self.assertEqual(self.calls, [self.diagram.read_text()])

    def test_chart_link_expands_and_missing_assets_block_build(self):
        asset = self.root / "doc/assets/chart.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(PNG)
        text = "[Chart](../assets/chart.png)\n"
        prepared = self.prepare(text, "chart")
        self.assertEqual(prepared, "![Chart](../assets/chart.png)\n")
        self.assertEqual(self.calls, [])
        self.assertEqual(asset.read_bytes(), PNG)
        for index, prefix in enumerate(("", "!")):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, "Missing figure asset"):
                self.prepare(f"{prefix}[Missing](../assets/missing.png)\n", f"missing-{index}")

    def test_generated_chart_expands_to_repository_relative_path(self):
        asset = self.root / "output/charts/general_statistics.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(PNG)
        prepared = self.prepare("[Inventory](../../output/charts/general_statistics.png)\n")
        self.assertEqual(prepared, "![Inventory](output/charts/general_statistics.png)\n")
        self.assertEqual(self.calls, [])
        asset.unlink()
        with self.assertRaisesRegex(ValueError, "Missing figure asset"):
            self.prepare("[Inventory](../../output/charts/general_statistics.png)\n", "missing-chart")

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc unavailable")
    def test_pandoc_embeds_generated_chart(self):
        asset = self.root / "output/charts/general_statistics.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(PNG)
        self.prepare("[Inventory](../../output/charts/general_statistics.png)\n")
        build = self.root / "output/build"
        target = build / "test.docx"
        result = subprocess.run([
            "pandoc", str(build / "chapters/01.md"), "--to=docx",
            f"--resource-path={build}:{self.chapter.parent}:{self.root}", "-o", str(target),
        ], cwd=build, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Could not fetch resource", result.stderr)
        with zipfile.ZipFile(target) as docx:
            self.assertIn("<w:drawing>", docx.read("word/document.xml").decode())
            self.assertTrue(any(name.startswith("word/media/") for name in docx.namelist()))

    def test_repeated_figures_render_once_and_keep_captions(self):
        text = ("[First](../diagrams/composite.mmd)\n\n"
                "![Second](../diagrams/composite.mmd)\n")
        prepared = self.prepare(text)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("![First]", prepared)
        self.assertIn("![Second]", prepared)
        self.assertEqual(len(list((self.root / "output/build/rendered_diagrams").glob("*.png"))), 1)

    def test_manual_update_rebuilds_from_new_bytes(self):
        text = "[Composite](../diagrams/composite.mmd)\n"
        old = self.prepare(text, "first")
        self.diagram.write_text("classDiagram\nA <|-- C\n", encoding="utf-8")
        new = self.prepare(text, "second")
        self.assertNotEqual(old, new)
        self.assertEqual(len(self.calls), 2)
        self.assertIn("C", self.calls[-1])

    def test_legacy_inline_fence_and_code_examples(self):
        text = ("# Legacy figure\n\n```mermaid\nflowchart LR\n A --> B\n```\n\n"
                "````markdown\n[Example](../diagrams/composite.mmd)\n"
                "```mermaid\nflowchart LR\n```\n````\n\n"
                "<!--\n[Hidden](../diagrams/composite.mmd)\n-->\n")
        prepared = self.prepare(text)
        self.assertIn("![Legacy figure](rendered_diagrams/", prepared)
        self.assertIn("[Example](../diagrams/composite.mmd)", prepared)
        self.assertIn("[Hidden](../diagrams/composite.mmd)", prepared)
        self.assertEqual(len(self.calls), 1)

    def test_encoded_names_and_yaml_are_supported(self):
        self.diagram.rename(self.diagram.with_name("with space.mmd"))
        self.diagram = self.diagram.with_name("with space.mmd")
        text = ("---\ntitle: Example\n---\n\n"
                "[Diagram: example](../diagrams/with%20space.mmd)\n")
        prepared = self.prepare(text)
        self.assertIn("---\ntitle: Example\n---", prepared)
        self.assertIn("![Diagram: example](rendered_diagrams/", prepared)

    def test_missing_diagram_and_outside_reference_block_build(self):
        for idx, link in enumerate(("../diagrams/missing.mmd", "../../secret.mmd",
                                    "https://example.invalid/diagram.mmd")):
            with self.subTest(link=link), self.assertRaises(ValueError):
                self.prepare(f"[Bad]({link})\n", str(idx))
        self.assertEqual(self.calls, [])

    def test_symlink_diagram_blocks_build(self):
        link = self.diagram.with_name("link.mmd")
        link.symlink_to(self.diagram)
        with self.assertRaisesRegex(ValueError, "Unsafe Mermaid reference"):
            self.prepare("[Bad](../diagrams/link.mmd)\n")

    def test_render_failure_blocks_build_and_preserves_chapter(self):
        text = "[Composite](../diagrams/composite.mmd)\n"
        with self.assertRaisesRegex(ValueError, "Mermaid render failed"):
            self.prepare(text, renderer=lambda code, target: False)
        self.assertEqual(self.chapter.read_text(), text)

    def test_workspace_cannot_be_doc_or_reused(self):
        self.chapter.write_text("# Test\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            prepare_thesis(self.root, self.root / "doc/thesis", self.renderer)
        self.prepare("# Test\n")
        with self.assertRaisesRegex(ValueError, "must be empty"):
            prepare_thesis(self.root, self.root / "output/build", self.renderer)

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc unavailable")
    def test_pandoc_embeds_new_and_legacy_images(self):
        asset = self.root / "doc/assets/rendered_diagrams/old.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(PNG)
        self.prepare("# Figures\n\n[Composite](../diagrams/composite.mmd)\n\n"
                     "![Old](../assets/rendered_diagrams/old.png)\n")
        build = self.root / "output/build"
        target = build / "test.docx"
        config = self.root / "config/pandoc"
        config.mkdir(parents=True)
        result = subprocess.run([
            "pandoc", str(build / "chapters/01.md"), "--from=markdown+smart", "--to=docx",
            f"--resource-path={build}:{self.chapter.parent}:{self.root}", "-o", str(target),
        ], cwd=config, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Could not fetch resource", result.stderr)
        with zipfile.ZipFile(target) as docx:
            document = docx.read("word/document.xml").decode()
            self.assertEqual(document.count("<w:drawing>"), 2)
            self.assertTrue(any(name.startswith("word/media/") for name in docx.namelist()))


if __name__ == "__main__":
    unittest.main()
