"""Regression tests: false-positive Mermaid validations must be rejected."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str((Path(__file__).resolve().parents[2] / 'src')))
from scripts.src.validate_mermaid_integrity import validate_diagrams, inspect_diagrams


class MermaidIntegrityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / 'doc/diagram/example.mmd'
        self.path.parent.mkdir(parents=True)
        self.diagrams = {'example': lambda: 'sequenceDiagram\n    A->>B: hello'}

    def test_optional_generator_target_is_not_required(self):
        result = validate_diagrams(self.root, self.diagrams, cli='mmdc', chrome='chrome')
        self.assertEqual(result, [])

    def test_divergent_diagram_still_checks_syntax(self):
        self.path.write_text('sequenceDiagram\n    A->>B: old')
        with patch('scripts.src.validate_mermaid_integrity._render_mermaid', return_value='Parse error') as render:
            result = validate_diagrams(self.root, self.diagrams, cli='mmdc', chrome='chrome')
        self.assertTrue(any('INVALID' in error for error in result))
        render.assert_called_once()

    def test_optional_generator_not_executed_without_published_target(self):
        def fail():
            raise AssertionError('optional generator executed')
        self.assertEqual(validate_diagrams(self.root, {'broken': fail}, cli='mmdc', chrome='chrome'), [])

    def test_missing_renderer_is_not_silently_accepted(self):
        self.path.write_text(self.diagrams['example']())
        result = validate_diagrams(self.root, self.diagrams, cli='', chrome='')
        self.assertTrue(any('UNAVAILABLE' in error for error in result))

    def test_divergence_is_review_required_after_render(self):
        self.path.write_text('sequenceDiagram\n    A->>B: old')
        with patch('scripts.src.validate_mermaid_integrity._render_mermaid', return_value=None) as renderer:
            result = inspect_diagrams(self.root, self.diagrams, cli='mmdc', chrome='chrome')
        self.assertEqual(result[0][1], 'REVIEW_REQUIRED')
        renderer.assert_called_once()

    def test_invalid_mermaid_reported_once(self):
        self.path.write_text(self.diagrams['example']())
        received = []
        with patch('scripts.src.validate_mermaid_integrity._render_mermaid', return_value='Parse error'):
            result = inspect_diagrams(
                self.root, self.diagrams, cli='mmdc', chrome='chrome',
                on_result=lambda name, status, detail: received.append((name, status, detail)),
            )
        self.assertEqual(received, [('example', 'INVALID', 'Parse error')])
        self.assertEqual(result, received)

    def test_successful_mermaid_reported_once(self):
        self.path.write_text(self.diagrams['example']())
        received = []
        with patch('scripts.src.validate_mermaid_integrity._render_mermaid', return_value=None):
            result = inspect_diagrams(
                self.root, self.diagrams, cli='mmdc', chrome='chrome',
                on_result=lambda name, status, detail: received.append((name, status, detail)),
            )
        self.assertEqual(received, [('example', 'OK', 'generator match; not author approval')])
        self.assertEqual(result, received)


if __name__ == '__main__':
    unittest.main()
