"""0043 offline request-contract and registry tests."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.evidence_requests import (
    list_requests, normalize_request, read_request, register_requests,
    transition_request,
)


class EvidenceRequestsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = "src/main/java/compiler/parser/Parser.y"
        path = self.root / self.source
        path.parent.mkdir(parents=True)
        path.write_text('%language "Java"\n', encoding="utf-8")
        self.proposal = {
            "type": "METRIC_REQUEST", "module": "parser",
            "subject": "grammar_production_count", "requested_by": "doc-writer",
            "purpose": "Measure production count reproducibly", "source_files": [self.source],
            "priority": "NORMAL",
        }

    def test_deduplicates_and_preserves_state(self):
        first = register_requests(self.root, [self.proposal])[0]
        second = register_requests(self.root, [self.proposal])[0]
        self.assertEqual(first, second)
        self.assertEqual(len(list_requests(self.root)), 1)
        updated = transition_request(self.root, first["id"], "DEFERRED", "Needs grammar scanner")
        self.assertEqual(updated["status"], "DEFERRED")
        self.assertEqual(register_requests(self.root, [self.proposal])[0]["status"], "DEFERRED")

    def test_source_changes_are_recorded_not_invented(self):
        first = normalize_request(self.root, self.proposal)
        (self.root / self.source).write_text("%token FOO\n")
        second = normalize_request(self.root, self.proposal)
        self.assertEqual(first["id"], second["id"])
        self.assertNotEqual(first["sources"], second["sources"])
        self.assertNotIn("value", first)

    def test_blocks_path_traversal_and_untracked_secrets(self):
        for invalid in ["../../.env", "/etc/passwd", "doc/modules/parser.md", "src/main/java/compiler/../../.env"]:
            with self.subTest(path=invalid):
                with self.assertRaises(ValueError):
                    normalize_request(self.root, {**self.proposal, "source_files": [invalid]})

    def test_transitions_have_guardrails(self):
        req = register_requests(self.root, [self.proposal])[0]
        with self.assertRaises(ValueError):
            transition_request(self.root, req["id"], "FULFILLED", "Agent said it is done")
        req = transition_request(self.root, req["id"], "SUPPORTED", "Resolver recognizes metric")
        self.assertEqual(req["status"], "SUPPORTED")
        with self.assertRaises(ValueError):
            transition_request(self.root, req["id"], "FULFILLED", "missing artifact")
        self.assertEqual(read_request(self.root, req["id"])["status"], "SUPPORTED")

    def test_symlink_cannot_redirect_registry(self):
        external = self.root / "external"
        external.mkdir()
        (self.root / "output").symlink_to(external, target_is_directory=True)
        with self.assertRaises(ValueError):
            register_requests(self.root, [self.proposal])
        self.assertEqual(list(external.iterdir()), [])

    def test_correction_requires_existing_script_source(self):
        script = self.root / "scripts/generate_diagrams.py"
        script.parent.mkdir(parents=True)
        script.write_text("# generator\n")
        req = normalize_request(self.root, {
            **self.proposal, "type": "GENERATOR_CORRECTION_REQUEST",
            "subject": "missing_grammar_edges", "source_files": ["scripts/generate_diagrams.py"]})
        self.assertEqual(req["type"], "GENERATOR_CORRECTION_REQUEST")


if __name__ == "__main__":
    unittest.main()
