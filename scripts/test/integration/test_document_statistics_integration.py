"""Registered thesis statistics lifecycle, without provider or Maven calls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from run_all_agents import build_document_pipeline
from scripts.src.document_evidence import (
    METRICS_TARGETS, build_document_evidence, document_source_bindings, prepare_document_statistics,
    report_path, require_current_evidence, validate_inspected_sources,
)
from scripts.src.document_targets import get_document_target
from scripts.src.metrics_evidence import COVERAGE_PATH, SHARED_COVERAGE_PATH, STATISTICS_PATH
from scripts.test.system.verify_workspace_evidence import differences

ROOT = Path(__file__).resolve().parents[3]


class DocumentStatisticsIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = get_document_target('thesis-03-arquitectura-planificada-vs-implementada')
        self.source = 'src/main/java/compiler/lexer/A.java'
        self.put(self.source, 'package compiler.lexer; class A {}\n')
        self.put('src/test/java/ATest.java', 'class ATest {}\n')
        self.put(self.target.path, '# Architecture\n')
        self.put('README.md', '# Project\n')
        self.put('pom.xml', '<project/>\n')
        self.put(COVERAGE_PATH, '<report><package name="compiler/lexer">'
                 '<counter type="LINE" covered="3" missed="1"/>'
                 '<counter type="COMPLEXITY" covered="3" missed="3"/>'
                 '<counter type="METHOD" covered="2" missed="1"/>'
                 '</package></report>')
        self.put('output/secret.json', '{"secret": true}')
        for script in ('document_evidence.py', 'document_targets.py', 'execution_state.py',
                       'audit_documentation_evidence.py', 'documentation_style.py',
                       'metrics_evidence.py', 'extract_architecture.py', 'generate_general_statistics.py', 'evidence_requests.py'):
            dest = self.root / 'scripts/src' / script
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / 'scripts/src' / script, dest)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', 'doc', 'README.md', 'pom.xml', 'src', 'scripts'],
                       cwd=self.root, check=True)
        self.env = dict(os.environ, FLC_HARNESS_SKIP_MAVEN='1')

    def put(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding='utf-8')

    def collect(self, *args):
        return subprocess.run([
            sys.executable, 'scripts/src/document_evidence.py', '--target', self.target.target_id,
            *args,
        ], cwd=self.root, env=self.env, capture_output=True, text=True, check=True)

    def stats(self):
        return json.loads((self.root / STATISTICS_PATH).read_text())

    def test_cli_generates_missing_stats_and_binds_exact_bytes_to_review(self):
        result = self.collect()
        self.assertIn('Refreshing canonical statistics', result.stdout)
        evidence = require_current_evidence(self.root, self.target)
        bindings = document_source_bindings(self.target, evidence)
        self.assertEqual(bindings[STATISTICS_PATH]['sha256'], hashlib.sha256(
            (self.root / STATISTICS_PATH).read_bytes()).hexdigest())
        self.assertEqual(self.stats()['modules']['lexer']['java_files'], 1)
        self.assertEqual(self.stats()['jacoco_line_coverage']['overall_percent'], 75.0)
        self.assertEqual(self.stats()['architecture']['package_count'], 1)
        self.assertEqual(self.stats()['architecture']['class_interface_count'], 1)
        self.assertEqual(self.stats()['jacoco_cyclomatic_complexity']['average_per_method'], 2.0)
        self.assertNotIn('output/secret.json', bindings)
        self.assertNotIn(COVERAGE_PATH, bindings)
        self.assertNotIn(STATISTICS_PATH, document_source_bindings(
            get_document_target('readme'),
            build_document_evidence(self.root, get_document_target('readme'))))
        validate_inspected_sources(self.target, evidence, [self.target.path.as_posix(), STATISTICS_PATH])
        with self.assertRaisesRegex(ValueError, 'missing required statistics'):
            validate_inspected_sources(self.target, evidence, [self.target.path.as_posix()])
        self.assertNotIn('Refreshing canonical statistics', self.collect().stdout)
        self.collect('--check')
        self.assertFalse((self.root / 'output/charts/general_statistics.png').exists())

    def test_parity_and_review_use_the_same_xml_across_private_maven_builds(self):
        for name in METRICS_TARGETS:
            self.put(get_document_target(name).path, '# Architecture\n')
        self.collect()
        snapshot = self.root / SHARED_COVERAGE_PATH
        self.assertEqual(snapshot.read_bytes(), (self.root / COVERAGE_PATH).read_bytes())
        self.assertEqual(self.stats()['jacoco_sha256'], hashlib.sha256(snapshot.read_bytes()).hexdigest())

        def reports(root):
            return {target_id: build_document_evidence(root, get_document_target(target_id))
                    for target_id in METRICS_TARGETS}

        original = reports(self.root)
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp) / 'host'
            shutil.copytree(self.root, host, ignore=shutil.ignore_patterns('target'))
            for local in (None, '<report/>'):
                if local:
                    report = host / COVERAGE_PATH
                    report.parent.mkdir(parents=True, exist_ok=True)
                    report.write_text(local)
                self.assertFalse(differences(reports(host), original))
                require_current_evidence(host, self.target)
            (host / SHARED_COVERAGE_PATH).unlink()
            self.assertEqual(len(differences(reports(host), original)), len(METRICS_TARGETS))
            with self.assertRaisesRegex(ValueError, 'stale document evidence'):
                require_current_evidence(host, self.target)

    def test_changed_xml_is_rejected_and_new_maven_results_are_republished(self):
        self.collect()
        self.put(SHARED_COVERAGE_PATH, '<report/>')
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            require_current_evidence(self.root, self.target)
        self.collect()
        self.assertEqual(self.stats()['jacoco_line_coverage']['overall_percent'], 75.0)
        self.put(COVERAGE_PATH, '<report/>')
        self.assertIn('Refreshing canonical statistics', self.collect().stdout)
        self.assertEqual((self.root / SHARED_COVERAGE_PATH).read_text(), '<report/>')
        self.assertIsNone(self.stats()['jacoco_line_coverage']['overall_percent'])
        (self.root / COVERAGE_PATH).unlink()
        self.collect()
        self.assertIsNone(self.stats()['jacoco_sha256'])
        self.assertFalse((self.root / SHARED_COVERAGE_PATH).exists())
        self.put(COVERAGE_PATH, '<report/>')
        require_current_evidence(self.root, self.target)

    def test_legacy_statistics_cannot_block_migration_or_reactivate_a_review(self):
        self.collect()
        legacy = dict(self.stats(), schema_version=3)
        legacy.pop('jacoco_sha256')
        self.put(STATISTICS_PATH, json.dumps(legacy))
        (self.root / SHARED_COVERAGE_PATH).unlink()
        before = build_document_evidence(self.root, self.target)
        xml = (self.root / COVERAGE_PATH).read_bytes()
        (self.root / COVERAGE_PATH).unlink()
        self.assertEqual(build_document_evidence(self.root, self.target), before)
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            require_current_evidence(self.root, self.target)
        (self.root / COVERAGE_PATH).write_bytes(xml)
        self.assertIn('Refreshing canonical statistics', self.collect().stdout)
        self.assertEqual(self.stats()['schema_version'], 4)

    def test_shared_xml_symlink_is_never_read_or_overwritten(self):
        self.collect()
        shared = self.root / SHARED_COVERAGE_PATH
        shared.unlink()
        shared.symlink_to(self.root / COVERAGE_PATH)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            require_current_evidence(self.root, self.target)
        with self.assertRaises(subprocess.CalledProcessError):
            self.collect()
        self.assertTrue(shared.is_symlink())

    def test_stale_stats_invalidate_proposals_and_regenerate_from_current_sources(self):
        self.collect()
        first = require_current_evidence(self.root, self.target)
        self.put(self.source, 'package compiler.lexer; class A {\n int n;\n}\n')
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            require_current_evidence(self.root, self.target)
        self.assertIn('Refreshing canonical statistics', self.collect().stdout)
        second = require_current_evidence(self.root, self.target)
        self.assertNotEqual(first['source_snapshot_sha256'], second['source_snapshot_sha256'])
        self.assertEqual(self.stats()['modules']['lexer']['non_comment_lines'], 3)

    def test_forged_coverage_and_malformed_stats_are_not_admissible(self):
        self.collect()
        fake = self.stats()
        fake['jacoco_line_coverage'].update(overall_percent=99.0, covered_lines=99,
                                           missed_lines=1, by_module_percent={'lexer': 99.0})
        for invalid in (json.dumps(fake), '{not json'):
            with self.subTest(invalid=invalid):
                self.put(STATISTICS_PATH, invalid)
                evidence = build_document_evidence(self.root, self.target)
                self.assertNotIn(STATISTICS_PATH, document_source_bindings(self.target, evidence))
                with self.assertRaisesRegex(ValueError, 'stale document evidence'):
                    require_current_evidence(self.root, self.target)
                self.collect()
                self.assertEqual(self.stats()['jacoco_line_coverage']['overall_percent'], 75.0)

    def test_old_schema_and_forged_new_metrics_are_regenerated(self):
        self.collect()
        canonical = self.stats()
        for key, value in (
            ('schema_version', 2),
            ('architecture', dict(canonical['architecture'], package_count=999)),
            ('jacoco_cyclomatic_complexity', dict(
                canonical['jacoco_cyclomatic_complexity'], average_per_method=999)),
        ):
            with self.subTest(key=key):
                self.put(STATISTICS_PATH, json.dumps(dict(canonical, **{key: value})))
                with self.assertRaisesRegex(ValueError, 'stale document evidence'):
                    require_current_evidence(self.root, self.target)
                self.assertIn('Refreshing canonical statistics', self.collect().stdout)
                self.assertEqual(self.stats(), canonical)

    def test_offline_missing_coverage_does_not_discard_other_metrics(self):
        (self.root / COVERAGE_PATH).unlink()
        self.collect()
        self.assertIsNone(self.stats()['jacoco_line_coverage'])
        self.assertIsNone(self.stats()['jacoco_cyclomatic_complexity'])
        self.assertEqual(self.stats()['architecture']['class_interface_count'], 1)
        self.assertEqual(self.stats()['modules']['lexer']['java_files'], 1)
        require_current_evidence(self.root, self.target)

    def test_preparation_is_scoped_and_generation_failures_propagate(self):
        with patch('scripts.src.document_evidence.subprocess.run') as run:
            prepare_document_statistics(self.root, get_document_target('readme'))
            run.assert_not_called()
            run.side_effect = subprocess.CalledProcessError(1, ['generator'])
            with self.assertRaises(subprocess.CalledProcessError):
                prepare_document_statistics(self.root, self.target)
        self.assertFalse((self.root / report_path(self.target)).exists())
        steps = build_document_pipeline([self.target])
        self.assertEqual(len(steps), 2)
        self.assertTrue(steps[0].blocking)
        self.assertIn(STATISTICS_PATH, steps[1].command[-1])


if __name__ == '__main__':
    unittest.main()
