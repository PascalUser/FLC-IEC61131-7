"""0044 offline tests: only allowlisted source-backed outputs are produced."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.src.evidence_requests import register_requests, transition_request
from scripts.src.resolve_evidence_requests import process_request


class RequestResolverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = "src/main/java/compiler/parser/Parser.java"
        f = self.root / self.path
        f.parent.mkdir(parents=True)
        f.write_text("package compiler.parser; class Parser {}\n", encoding="utf-8")
        self.base = {"type": "METRIC_REQUEST", "module": "parser",
                     "subject": "java_file_count_by_package", "requested_by": "doc-writer",
                     "purpose": "Chart factual Java file counts", "source_files": [self.path],
                     "priority": "NORMAL"}
        self.evidence = {
            "snapshot": {"sha256": "a" * 64},
            "production_files": [
                {"path": self.path, "package": "compiler.parser"},
                {"path": "src/main/java/compiler/parser/facades/Facade.java",
                 "package": "compiler.parser.facades"},
            ],
            "packages": [
                {"name": "compiler.parser"},
                {"name": "compiler.parser.facades"}],
            "import_relations": [{"source_path": self.path, "source_line": 1,
                                  "target_package": "compiler.repository", "import_name": "compiler.repository.SymbolTable"}],
        }

    def register(self, **kwargs):
        return register_requests(self.root, [{**self.base, **kwargs}])[0]

    def test_metric_generates_provenanced_json_and_png_without_touching_docs(self):
        request = self.register()
        with patch("scripts.src.resolve_evidence_requests._verified_evidence", return_value=self.evidence):
            done = process_request(self.root, request["id"])
        self.assertEqual(done["status"], "FULFILLED")
        artifact = self.root / done["artifact"]["path"]
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(), done["artifact"]["sha256"])
        report = json.loads(artifact.read_text())
        self.assertEqual(report["result"]["values"], {
            "compiler.parser": 1, "compiler.parser.facades": 1})
        self.assertTrue((self.root / report["visualization"]["path"]).read_bytes().startswith(b"\x89PNG"))
        self.assertFalse((self.root / "doc").exists())
        self.assertEqual(process_request(self.root, request["id"]), done)

    def test_package_diagram_uses_only_import_edges(self):
        request = self.register(type="DIAGRAM_REQUEST", subject="package_imports")
        with patch("scripts.src.resolve_evidence_requests._verified_evidence", return_value=self.evidence):
            done = process_request(self.root, request["id"])
        report = json.loads((self.root / done["artifact"]["path"]).read_text())
        diagram = (self.root / report["visualization"]["path"]).read_text()
        self.assertIn("flowchart LR", diagram)
        self.assertIn("compiler.repository", diagram)
        self.assertIn("-->", diagram)
        self.assertNotIn("sequenceDiagram", diagram)

    def test_unimplemented_metric_is_deferred_not_fabricated(self):
        req = self.register(subject="grammar_production_count")
        done = process_request(self.root, req["id"])
        self.assertEqual(done["status"], "DEFERRED")
        self.assertIsNone(done["artifact"])
        self.assertFalse((self.root / "output/requests/artifacts").exists())

    def test_correction_requests_not_autopatched(self):
        script = self.root / "scripts/src/generate_general_statistics.py"
        script.parent.mkdir(parents=True)
        script.write_text("# generator\n")
        req = self.register(type="GENERATOR_CORRECTION_REQUEST",
                            source_files=["scripts/src/generate_general_statistics.py"],
                            subject="missing_grammar_counts")
        self.assertEqual(process_request(self.root, req["id"])["status"], "DEFERRED")
        self.assertEqual(script.read_text(), "# generator\n")

    def test_deferred_request_can_be_resumed_when_evidence_becomes_available(self):
        request = self.register(subject="java_file_inventory")
        transition_request(self.root, request["id"], "DEFERRED", "Inventory unavailable earlier")
        with patch("scripts.src.resolve_evidence_requests._verified_evidence", return_value=self.evidence):
            result = process_request(self.root, request["id"])
        self.assertEqual(result["status"], "FULFILLED")
        self.assertEqual(json.loads((self.root / result["artifact"]["path"]).read_text())
                         ["result"]["value"], 2)

    def test_changed_source_defers_before_loading_evidence(self):
        req = self.register()
        (self.root / self.path).write_text("package compiler.parser; class Another {}\n")
        with patch("scripts.src.resolve_evidence_requests._verified_evidence") as loader:
            done = process_request(self.root, req["id"])
        loader.assert_not_called()
        self.assertEqual(done["status"], "DEFERRED")

    def test_missing_canonical_evidence_defers(self):
        req = self.register(subject="java_file_inventory")
        done = process_request(self.root, req["id"])
        self.assertEqual(done["status"], "DEFERRED")
        self.assertIn("missing", done["resolution"].lower())


if __name__ == "__main__":
    unittest.main()
