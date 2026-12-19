"""0046: source-first candidate audit must fail closed on stale or invented claims."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.src.audit_module_documentation import audit_module, write_audit
from scripts.src.evidence_requests import register_requests, transition_request
from scripts.src.extract_module_evidence import write_module_evidence
from scripts.src.rebuild_module_documentation import build_rebuild


class DocumentAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.source = self.put("src/main/java/compiler/parser/Parser.java",
                               "package compiler.parser;\npublic class Parser {}\n")
        self.put("src/test/java/unit/parser/ParserTest.java",
                 "package unit.parser;\nimport compiler.parser.Parser;\nclass ParserTest {}\n")
        (self.root / "doc/modules").mkdir(parents=True)

    def put(self, path, value):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(value, encoding="utf-8")
        return dest

    def build(self, *, older=None):
        if older is not None:
            self.put("doc/modules/parser.md", older)
        write_module_evidence(self.root, ["parser"])
        return build_rebuild(self.root, "parser")

    def test_fresh_source_first_candidate_is_evidence_validated(self):
        self.build()
        report = audit_module(self.root, "parser")
        self.assertEqual(report["status"], "EVIDENCE_VALIDATED", report["findings"])
        self.assertTrue(all(item["passed"] for item in report["checks"]))
        self.assertFalse((self.root / "doc/modules/parser.md").exists())
        self.assertIn("not prove semantic", report["limitations"][0])

    def test_old_sections_are_review_not_accepted_as_evidence(self):
        old = "# Parser Module\n\n## Imaginary Coverage\n\n87% covered; 82 tokens.\n"
        self.build(older=old)
        report = write_audit(self.root, "parser")
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertIn("Imaginary Coverage", report["possibly_lost_sections"])
        self.assertEqual((self.root / "doc/modules/parser.md").read_text(), old)
        self.assertNotIn("87%", (self.root / "output/document_drafts/parser.md").read_text())
        self.assertEqual(json.loads((self.root / "output/document_audits/parser.json").read_text()), report)

    def test_unresolved_request_is_not_silently_fulfilled(self):
        self.build()
        request = register_requests(self.root, [{"type": "METRIC_REQUEST", "module": "parser",
            "subject": "grammar_production_count", "requested_by": "doc-writer",
            "purpose": "Count grammar rules", "source_files": ["src/main/java/compiler/parser/Parser.java"],
            "priority": "NORMAL"}])[0]
        transition_request(self.root, request["id"], "DEFERRED", "No supported scanner")
        build_rebuild(self.root, "parser")
        report = audit_module(self.root, "parser")
        self.assertEqual(report["status"], "REVIEW_REQUIRED", report["findings"])
        self.assertEqual(report["unresolved_requests"][0]["subject"], "grammar_production_count")

    def test_added_unverified_metric_cannot_pass_audit(self):
        self.build()
        draft = self.root / "output/document_drafts/parser.md"
        draft.write_text(draft.read_text() + "\n87% coverage and 141 non-terminals.\n")
        report = audit_module(self.root, "parser")
        self.assertEqual(report["status"], "BLOCKED")
        self.assertIn("draft_mismatch", [f["code"] for f in report["findings"]])

    def test_a_git_applicable_but_different_patch_is_blocked(self):
        self.build(older="# Parser Module\n")
        patch = self.root / "output/proposed_patches/docs_rebuild_parser.patch"
        patch.write_text(patch.read_text().replace("Source Scope", "Source Evidence"))
        self.assertEqual(audit_module(self.root, "parser")["status"], "BLOCKED")

    def test_stale_source_is_blocked_even_with_unchanged_document(self):
        self.build()
        self.source.write_text(self.source.read_text() + "// new change\n")
        report = audit_module(self.root, "parser")
        self.assertEqual(report["status"], "BLOCKED")
        self.assertIn("source_snapshot", [f["code"] for f in report["findings"]])

    def test_tampered_comparison_report_is_blocked(self):
        self.build()
        report = self.root / "output/document_drafts/parser.comparison.json"
        obj = json.loads(report.read_text())
        obj["source_first"] = False
        report.write_text(json.dumps(obj))
        audit = audit_module(self.root, "parser")
        self.assertEqual(audit["status"], "BLOCKED")
        self.assertIn("review_mismatch", [f["code"] for f in audit["findings"]])

    def test_blocked_audit_writes_only_inside_output(self):
        self.build()
        protected = self.root / "doc/modules/parser.md"
        (self.root / "output/document_audits").symlink_to(protected.parent,
                                                        target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Unsafe output symlink"):
            write_audit(self.root, "parser")
        self.assertFalse(protected.exists())


if __name__ == "__main__":
    unittest.main()
