"""Run-bound cancellation requests without subprocesses or providers."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.src.run_cancellation import cancellation_path, cancellation_requested, request_cancellation


class RunCancellationUnitTests(unittest.TestCase):
    def test_exact_run_and_idempotent_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / 'state.json'
            first = 'run-20261210T000000Z-' + 'a' * 32
            second = 'run-20261210T000000Z-' + 'b' * 32
            state.write_text(json.dumps({'run_id': first, 'run_status': 'RUNNING'}))
            self.assertFalse(cancellation_requested(root, first))
            with self.assertRaises(ValueError):
                request_cancellation(root, state, second)
            request_cancellation(root, state, first)
            request_cancellation(root, state, first)
            self.assertTrue(cancellation_requested(root, first))
            self.assertFalse(cancellation_requested(root, second))
            state.write_text(json.dumps({'run_id': second, 'run_status': 'SUCCEEDED'}))
            with self.assertRaises(ValueError):
                request_cancellation(root, state, second)

    def test_rejects_traversal_and_symlink_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                cancellation_path(root, '../other')
            run_id = 'run-20261210T000000Z-' + 'a' * 32
            marker = cancellation_path(root, run_id)
            marker.parent.mkdir(parents=True)
            marker.symlink_to(root / 'missing')
            with self.assertRaises(ValueError):
                cancellation_requested(root, run_id)
