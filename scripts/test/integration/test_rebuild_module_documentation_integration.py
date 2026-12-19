"""0045 source-first rebuild: never recycle unsupported old Markdown facts."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.src.evidence_requests import register_requests, transition_request
from scripts.src.rebuild_module_documentation import (
    _verified_fulfillments, build_rebuild, draft_document,
)
from scripts.src.resolve_evidence_requests import process_request


class RebuildModuleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.rel = "src/main/java/compiler/parser/Parser.java"
        src = self.root / self.rel
        src.parent.mkdir(parents=True)
        src.write_text("package compiler.parser; class Parser {}\n")
        doc = self.root / "doc/modules/parser.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("# Parser Module\n\n## Stale Metrics\n\n82 tokens; 141 non-terminals; 87% coverage.\n")
        self.evidence = {
            "schema_version": 1, "module": "parser", "source_root": "src/main/java/compiler/parser",
            "snapshot": {"sha256": "f" * 64},
            "packages": [{"name": "compiler.parser", "source_files": [self.rel]}],
            "production_files": [{"path": self.rel, "package": "compiler.parser",
                                  "generated_by": None, "types": [{"qualified_name": "compiler.parser.Parser",
                                                                     "kind": "class", "line": 1}]}],
            "import_relations": [], "related_tests": [], "specifications": [],
            "limitations": ["No grammar totals have been verified."],
        }

    def test_no_previous_doc_parameter_or_stale_metric_in_draft(self):
        draft = draft_document(self.evidence, [])
        self.assertIn("compiler.parser.Parser", draft)
        self.assertNotIn("82 tokens", draft)
        self.assertNotIn("141 non-terminals", draft)
        self.assertNotIn("87%", draft)
        self.assertIn("No grammar totals have been verified.", draft)

    def test_git_valid_complete_replacement_and_previous_file_unchanged(self):
        doc = self.root / "doc/modules/parser.md"
        old = doc.read_bytes()
        with patch("scripts.src.rebuild_module_documentation._verified_evidence", return_value=self.evidence):
            result = build_rebuild(self.root, "parser")
        patch_file = self.root / result["patch"]
        verify = subprocess.run(["git", "apply", "--check", "--whitespace=error", str(patch_file)],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(verify.returncode, 0, verify.stderr)
        self.assertEqual(doc.read_bytes(), old)
        report = json.loads((self.root / result["review"]).read_text())
        self.assertIn("Stale Metrics", report["possibly_lost_sections"])
        draft = (self.root / result["draft"]).read_text()
        self.assertNotIn("87%", draft)

    def test_pending_request_reported_not_invented(self):
        req = register_requests(self.root, [{"type": "METRIC_REQUEST", "module": "parser",
            "subject": "grammar_production_count", "requested_by": "doc-writer",
            "purpose": "Need grammar rule count", "source_files": [self.rel], "priority": "NORMAL"}])[0]
        transition_request(self.root, req["id"], "DEFERRED", "No extractor yet")
        with patch("scripts.src.rebuild_module_documentation._verified_evidence", return_value=self.evidence):
            result = build_rebuild(self.root, "parser")
        report = json.loads((self.root / result["review"]).read_text())
        self.assertEqual(report["unresolved_requests"][0]["subject"], "grammar_production_count")
        self.assertNotIn("production_count", (self.root / result["draft"]).read_text())

    def test_completed_metric_is_rechecked_before_documenting(self):
        req = register_requests(self.root, [{"type": "METRIC_REQUEST", "module": "parser",
            "subject": "java_file_inventory", "requested_by": "doc-writer",
            "purpose": "Count files", "source_files": [self.rel], "priority": "NORMAL"}])[0]
        with patch("scripts.src.resolve_evidence_requests._verified_evidence", return_value=self.evidence):
            process_request(self.root, req["id"])
        with patch("scripts.src.rebuild_module_documentation._verified_evidence", return_value=self.evidence):
            fulfilled, pending = _verified_fulfillments(self.root, self.evidence)
            self.assertEqual(len(fulfilled), 1)
            self.assertFalse(pending)
            result = build_rebuild(self.root, "parser")
        self.assertIn("java_file_inventory", (self.root / result["draft"]).read_text())

    def test_tampered_metric_is_rejected_even_if_manifest_hash_rewritten(self):
        req = register_requests(self.root, [{"type": "METRIC_REQUEST", "module": "parser",
            "subject": "java_file_inventory", "requested_by": "doc-writer",
            "purpose": "Count files", "source_files": [self.rel], "priority": "NORMAL"}])[0]
        with patch("scripts.src.resolve_evidence_requests._verified_evidence", return_value=self.evidence):
            completed = process_request(self.root, req["id"])
        dest = self.root / completed["artifact"]["path"]
        data = json.loads(dest.read_text())
        data["result"]["value"] = 82
        dest.write_text(json.dumps(data))
        registry = self.root / "output/requests/registry" / (req["id"] + ".json")
        registry_data = json.loads(registry.read_text())
        registry_data["artifact"]["sha256"] = hashlib.sha256(dest.read_bytes()).hexdigest()
        registry.write_text(json.dumps(registry_data))
        with self.assertRaisesRegex(ValueError, "Metric result does not match live source"):
            _verified_fulfillments(self.root, self.evidence)


if __name__ == "__main__":
    unittest.main()
