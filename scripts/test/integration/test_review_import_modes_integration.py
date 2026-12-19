"""Regression for imports from the host CLI and the legacy script entrypoints."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# Execute in a fresh interpreter so another test cannot mask missing imports
# by adding scripts/src/ to sys.path or preloading top-level module aliases.
AUDIT = r'''
import hashlib
import importlib
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

prefix = sys.argv[1]
audit = importlib.import_module(prefix + 'document_proposal_audit')
extractor = importlib.import_module(prefix + 'extract_module_evidence')
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    diagram = root / 'doc/diagram/example.mmd'
    diagram.parent.mkdir(parents=True)
    diagram.write_text('flowchart LR\n    A --> B\n', encoding='utf-8')
    review = root / 'doc/reviews/parser/example.mmd.json'
    review.parent.mkdir(parents=True)
    snapshot = 'a' * 64
    review.write_text(json.dumps({
        'schema_version': 1, 'module': 'parser', 'decision': 'APPROVED',
        'source_snapshot_sha256': snapshot, 'path': 'doc/diagram/example.mmd',
        'sha256': hashlib.sha256(diagram.read_bytes()).hexdigest(),
        'purpose': 'Example architecture', 'reason': 'Reviewed', 'subject': None,
    }), encoding='utf-8')
    with patch.object(audit, 'scan_source', return_value=[]), patch.object(
            extractor, 'build_module_evidence', return_value={'snapshot': {'sha256': snapshot}}):
        findings = audit.inspect_document(root, '[Example](../diagram/example.mmd)', 'parser')
        assert findings == [], findings
        diagram.write_text('flowchart LR\n    B --> A\n', encoding='utf-8')
        findings = audit.inspect_document(root, '[Example](../diagram/example.mmd)', 'parser')
        assert any(x['code'] == 'diagram_semantic_review' for x in findings), findings
if prefix:
    assert 'evidence_requests' not in sys.modules
    assert 'diagram_reviews' not in sys.modules
'''


class ReviewImportModesTests(unittest.TestCase):
    def run_python(self, cwd, *args):
        result = subprocess.run([sys.executable, '-E', *args], cwd=cwd,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_review_ui_module_entrypoint(self):
        output = self.run_python(ROOT, '-m', 'scripts.src.review_ui', '--help')
        self.assertIn('--model', output)

    def test_package_audit_of_approved_diagram(self):
        self.run_python(ROOT, '-c', AUDIT, 'scripts.src.')

    def test_legacy_audit_of_approved_diagram(self):
        self.run_python(ROOT / 'scripts/src', '-c', AUDIT, '')


if __name__ == '__main__':
    unittest.main()
