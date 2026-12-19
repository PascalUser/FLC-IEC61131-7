"""Orchestrator checkpoints and terminal state without provider calls."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_all_agents as harness
from scripts.src.process_runner import ProcessTimedOut


class ExecutionStateIntegrationTests(unittest.TestCase):
    def test_running_is_persisted_before_spawn_and_runs_keep_separate_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "output/state.json"
            spec = harness.StepSpec("general_statistics", "test", ["fixture"], "script")
            ids = []

            def runner(command, **kwargs):
                running = json.loads(state.read_text())
                self.assertEqual(running["run_status"], "RUNNING")
                self.assertEqual(running["current_step"], spec.step_id)
                self.assertEqual(running["steps"][0]["state"], "RUNNING")
                ids.append(running["run_id"])
                kwargs["on_tick"](599.0)
                pulse = json.loads(state.read_text())
                self.assertIsNone(pulse["last_activity_at"])
                self.assertIsNone(pulse["steps"][0]["last_activity_at"])
                self.assertEqual(pulse["steps"][0]["heartbeat"]["elapsed_sec"], 1.0)
                self.assertEqual(pulse["steps"][0]["heartbeat"]["stdout_bytes"], 0)
                self.assertIsNotNone(pulse["steps"][0]["heartbeat"]["at"])
                self.assertEqual(json.loads((root / pulse["archive_file"]).read_text()), pulse)
                kwargs["on_output"]("stdout", b"partial\n")
                observed = json.loads(state.read_text())
                self.assertIsNotNone(observed["last_activity_at"])
                return subprocess.CompletedProcess(command, 0, "partial\n", "")

            with patch.object(harness, "ROOT", root), \
                 patch.object(harness, "DEFAULT_LOGS_DIR", root / "output/harness_logs"), \
                 patch.object(harness, "build_pipeline", return_value=[spec]), \
                 patch.object(harness, "run_bounded", side_effect=runner), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(harness.main(["--state-file", str(state)]), 0)
                first = json.loads(state.read_text())
                self.assertEqual(harness.main(["--state-file", str(state)]), 0)
                second = json.loads(state.read_text())
            self.assertNotEqual(ids[0], ids[1])
            self.assertNotEqual(first["steps"][0]["log_file"], second["steps"][0]["log_file"])
            for result in (first, second):
                self.assertEqual(result["run_status"], "SUCCEEDED")
                self.assertIsNone(result["current_step"])
                self.assertIsNotNone(result["finished_at"])
                self.assertEqual(json.loads((root / result["archive_file"]).read_text()), result)
                self.assertEqual((root / result["steps"][0]["log_file"]).read_text(), "partial\n")

    def test_timeout_and_interrupt_are_terminal_and_block_downstream(self):
        for failure, expected, code in ((ProcessTimedOut(1), "TIMED_OUT", 1),
                                        (KeyboardInterrupt(), "INTERRUPTED", 130)):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                state = root / "output/state.json"
                specs = [harness.StepSpec(name, "test", ["fixture"], "script")
                         for name in ("general_statistics", "generate_diagrams")]
                with patch.object(harness, "ROOT", root), \
                     patch.object(harness, "DEFAULT_LOGS_DIR", root / "output/harness_logs"), \
                     patch.object(harness, "build_pipeline", return_value=specs), \
                     patch.object(harness, "run_bounded", side_effect=failure) as runner, \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(harness.main(["--state-file", str(state)]), code)
                runner.assert_called_once()
                result = json.loads(state.read_text())
                self.assertEqual(result["run_status"], expected)
                self.assertEqual([s["state"] for s in result["steps"]], [expected, "SKIPPED"])
                self.assertIsNone(result["current_step"])
                self.assertEqual(result["functional_coverage"]["statistics"]["status"], "FAILED")
                self.assertEqual(json.loads((root / result["archive_file"]).read_text()), result)
