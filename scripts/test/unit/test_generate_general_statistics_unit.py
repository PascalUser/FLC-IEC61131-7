"""Regression tests for automatic JaCoCo report generation."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.src import generate_general_statistics as statistics
from scripts.src.metrics_evidence import input_fingerprint


class AutomaticJacocoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.report = self.root / statistics.COVERAGE_PATH
        for name in ("src/main/java/compiler/lexer", "src/test/java"):
            (self.root / name).mkdir(parents=True)
        self.start_patch(patch.object(statistics, "ROOT", self.root))
        self.start_patch(patch.object(statistics, "PRODUCTION", self.root / "src/main/java/compiler"))
        self.start_patch(patch.object(statistics, "TESTS", self.root / "src/test/java"))
        self.start_patch(patch.object(statistics, "JSON_OUTPUT", self.root / "output/evidence/stats_general.json"))
        self.start_patch(patch.dict(os.environ, {"FLC_HARNESS_SKIP_MAVEN": "0"}))

    def start_patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_report(self):
        self.report.parent.mkdir(parents=True, exist_ok=True)
        self.report.write_text(
            '<report name="test"><package name="compiler/lexer">'
            '<counter type="LINE" covered="3" missed="1"/>'
            '<counter type="COMPLEXITY" covered="4" missed="2"/>'
            '<counter type="METHOD" covered="2" missed="1"/>'
            '</package></report>', encoding="utf-8")

    def test_existing_report_does_not_rerun_maven(self):
        self.write_report()
        with patch.object(statistics.subprocess, "run") as run:
            statistics.ensure_jacoco_report()
        run.assert_not_called()
        self.assertEqual(statistics.jacoco_coverage()["overall_percent"], 75.0)

    def test_missing_report_is_generated_before_statistics_and_fingerprint(self):
        def maven(*args, **_kwargs):
            self.write_report()
            # Maven can generate Java sources during the build.
            (statistics.PRODUCTION / "lexer" / "Generated.java").write_text(
                "package compiler.lexer; class Generated {}\n", encoding="utf-8")
            return subprocess.CompletedProcess(args[0], 0)

        with patch.object(statistics.subprocess, "run", side_effect=maven) as run:
            with patch.object(sys, "argv", ["statistics", "--json-only"]):
                with patch.object(statistics, "_write_json") as write:
                    statistics.main()
        run.assert_called_once_with(["mvn", "test"], cwd=self.root, stdin=subprocess.DEVNULL, check=True)
        data = write.call_args[0][2]
        self.assertEqual(data["jacoco_line_coverage"]["overall_percent"], 75.0)
        self.assertEqual(data["modules"]["lexer"]["java_files"], 1)
        self.assertEqual(data["jacoco_cyclomatic_complexity"]["average_per_method"], 2.0)
        self.assertEqual(data["architecture"]["class_interface_count"], 1)
        self.assertEqual(data["input_sha256"], input_fingerprint(self.root))

    def test_offline_mode_leaves_missing_coverage_unavailable(self):
        with patch.dict(os.environ, {"FLC_HARNESS_SKIP_MAVEN": "1"}):
            with patch.object(statistics.subprocess, "run") as run:
                statistics.ensure_jacoco_report()
        run.assert_not_called()
        self.assertIsNone(statistics.jacoco_coverage())

    def test_maven_failure_is_not_silently_ignored(self):
        with patch.object(statistics.subprocess, "run", side_effect=subprocess.CalledProcessError(1, ["mvn", "test"])):
            with self.assertRaises(subprocess.CalledProcessError):
                statistics.ensure_jacoco_report()

    def test_success_without_xml_is_an_error(self):
        with patch.object(statistics.subprocess, "run"):
            with self.assertRaisesRegex(RuntimeError, "without generating"):
                statistics.ensure_jacoco_report()


if __name__ == "__main__":
    unittest.main()
