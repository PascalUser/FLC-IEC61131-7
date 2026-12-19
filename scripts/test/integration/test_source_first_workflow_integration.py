"""0047: source-first workflow integration without live OpenCode or tracked edits."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.src.evidence_requests import register_requests
from scripts.src.source_first_workflow import run_module


class SourceFirstWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.put("src/main/java/compiler/parser/Parser.java",
                 "package compiler.parser;\npublic class Parser {}\n")
        self.put("src/test/java/unit/parser/ParserTest.java",
                 "package unit.parser;\nimport compiler.parser.Parser;\nclass ParserTest {}\n")
        self.put("doc/modules/parser.md", "# Parser Module\n\n## Old Metrics\n\n87% coverage.\n")

    def put(self, path, content):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def test_end_to_end_report_review_required_and_no_tracked_writes(self):
        old = (self.root / "doc/modules/parser.md").read_bytes()
        result = run_module(self.root, "parser")
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertFalse(result["auto_applied"])
        self.assertEqual(old, (self.root / "doc/modules/parser.md").read_bytes())
        self.assertNotIn("87%", (self.root / result["draft"]).read_text())
        self.assertEqual(json.loads((self.root / "output/source_first_harness/parser.json").read_text()), result)

    def test_supported_request_resolves_before_draft(self):
        register_requests(self.root, [{"type": "METRIC_REQUEST", "module": "parser",
          "subject": "java_file_inventory", "requested_by": "doc-writer",
          "purpose": "Count Java files", "source_files": ["src/main/java/compiler/parser/Parser.java"],
          "priority": "NORMAL"}])
        result = run_module(self.root, "parser")
        self.assertEqual(result["registered_requests"][0]["status"], "FULFILLED")
        self.assertIn("java_file_inventory", (self.root / result["draft"]).read_text())

    def test_unsupported_request_does_not_become_fabricated_metric(self):
        register_requests(self.root, [{"type": "METRIC_REQUEST", "module": "parser",
          "subject": "grammar_production_count", "requested_by": "doc-writer",
          "purpose": "Count grammar rules", "source_files": ["src/main/java/compiler/parser/Parser.java"],
          "priority": "NORMAL"}])
        result = run_module(self.root, "parser")
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["registered_requests"][0]["status"], "DEFERRED")
        self.assertNotIn("grammar_production_count", (self.root / result["draft"]).read_text())

    def test_missing_production_module_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "No production Java module"):
            run_module(self.root, "simulation")


if __name__ == "__main__":
    unittest.main()
