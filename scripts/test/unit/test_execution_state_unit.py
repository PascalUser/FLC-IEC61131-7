"""Manifest persistence contracts, independent of external processes."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.src.execution_state import atomic_write_json, new_run_id, run_manifest_path


class ExecutionStateUnitTests(unittest.TestCase):
    def test_unique_run_ids_and_safe_archive_paths(self):
        ids = {new_run_id() for _ in range(100)}
        self.assertEqual(len(ids), 100)
        path = Path("output/state.json")
        for run_id in ids:
            self.assertEqual(run_manifest_path(path, run_id).parent.parent,
                             path.parent / "harness_runs")
        with self.assertRaises(ValueError):
            run_manifest_path(path, "run-../../escape")

    def test_atomic_replacement_and_failed_write_preserve_old_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            atomic_write_json(path, {"state": "RUNNING"})
            with patch("scripts.src.execution_state.os.replace", side_effect=OSError("test")):
                with self.assertRaises(OSError):
                    atomic_write_json(path, {"state": "FAILED"})
            self.assertEqual(json.loads(path.read_text()), {"state": "RUNNING"})
            self.assertEqual(list(path.parent.iterdir()), [path])
            atomic_write_json(path, {"state": "SUCCEEDED"})
            self.assertEqual(json.loads(path.read_text()), {"state": "SUCCEEDED"})
