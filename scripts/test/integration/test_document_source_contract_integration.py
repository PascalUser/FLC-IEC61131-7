"""Registered document inventories and review source attachments (no provider)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.src import document_proposals, document_review
from scripts.src.document_evidence import (
    METRICS_TARGETS, build_document_evidence, document_source_bindings, report_path,
    validate_inspected_sources,
)
from scripts.src.document_target_audit import audit_target_proposal
from scripts.src.document_targets import DOCUMENT_TARGETS, get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.metrics_evidence import MODULES, STATISTICS_PATH, architecture_metrics, provenance
from scripts.src.workspace_lock import workspace_lock


class DocumentSourceContractIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.original = '# Existing document\n'
        self.candidate = '# Revised document\n'
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        for target in DOCUMENT_TARGETS.values():
            self.write(target.path, self.original)
        self.policy = '.opencode/agents/PATCH_POLICY.md'
        self.diagram = 'doc/diagram/parser/example.mmd'
        self.attestation = 'doc/reviews/parser/example.mmd.json'
        self.validation = 'scripts/src/validate_docs.py'
        self.java = 'src/main/java/compiler/Example.java'
        self.harness = 'scripts/src/process_runner.py'
        self.missing = 'doc/diagram/parser/missing.mmd'
        for path, content in (
            ('pom.xml', '<project/>\n'), (self.policy, '# Policy\n'),
            (self.diagram, 'classDiagram\n'), (self.attestation, '{}\n'),
            (self.validation, '# Validator\n'), (self.java, 'package compiler; class Example {}\n'),
            (self.harness, '# Runner\n'), (self.missing, 'classDiagram\n'),
            ('output/synthesis/context.json', '{}\n'),
            ('output/evidence/stats_general.json', '{}\n'),
            ('output/documentation_evidence.json', '{}\n'),
            ('.env', 'SECRET=fixture\n'),
        ):
            self.write(path, content)
        for agent in {t.agent for t in DOCUMENT_TARGETS.values() if t.agent}:
            self.write(f'.opencode/agents/{agent}.md', '# Agent\n')
        subprocess.run(['git', 'add', '.'], cwd=self.root, check=True)
        (self.root / self.missing).unlink()
        self.write('doc/diagram/parser/untracked.mmd', 'classDiagram\n')
        (self.root / 'src/test/java').mkdir(parents=True)
        self.stats = {
            **provenance(self.root),
            'modules': {name: {'java_files': 0, 'non_comment_lines': 0} for name in MODULES},
            'tests': {'java_files': 0, 'unit_test_classes': 0, 'integration_test_classes': 0},
            'jacoco_line_coverage': None,
            'architecture': architecture_metrics(self.root),
            'jacoco_cyclomatic_complexity': None,
        }
        self.write(STATISTICS_PATH, json.dumps(self.stats))

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def inventory(self, target):
        evidence = build_document_evidence(self.root, target)
        atomic_write_json(self.root / report_path(target), evidence)
        return evidence

    def test_every_registered_inventory_and_agent_proposal(self):
        exercised_agents = set()
        for target in DOCUMENT_TARGETS.values():
            with self.subTest(target=target.target_id):
                evidence = self.inventory(target)
                bindings = document_source_bindings(target, evidence)
                paths = [target.path.as_posix(), report_path(target).as_posix(),
                         'pom.xml', self.policy, self.diagram, self.attestation, self.validation,
                         'doc/PATCH_PROTOCOL.md', 'doc/TEST_PROTOCOL.md']
                paths = list(dict.fromkeys(paths))
                self.assertTrue(set(paths).issubset(bindings))
                self.assertNotIn(self.missing, bindings)
                self.assertNotIn('doc/diagram/parser/untracked.mmd', bindings)
                self.assertNotIn('output/synthesis/context.json', bindings)
                self.assertEqual(STATISTICS_PATH in bindings, target.target_id in METRICS_TARGETS)
                self.assertNotIn('output/documentation_evidence.json', bindings)
                self.assertNotIn('.env', bindings)
                self.assertEqual(self.java in bindings, target.evidence_profile != 'harness')
                self.assertEqual(self.harness in bindings, target.evidence_profile != 'module')
                if target.target_id in METRICS_TARGETS:
                    with self.assertRaisesRegex(ValueError, 'missing required statistics'):
                        validate_inspected_sources(target, evidence, paths)
                    paths.append(STATISTICS_PATH)
                validate_inspected_sources(target, evidence, paths)
                if target.agent is None:
                    self.assertIsNone(document_review.overview(self.root, target.target_id)['proposal'])
                    continue
                exercised_agents.add(target.agent)
                paths.append(f'.opencode/agents/{target.agent}.md')
                validate_inspected_sources(target, evidence, paths)
                patch = document_review.unified_patch(target, self.original, self.candidate)
                result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Fixture', 'patch': patch,
                          'metadata': {key: 'fixture' for key in document_proposals.METADATA_FIELDS},
                          'inspected_sources': paths,
                          'evidence': [{'path': self.attestation, 'detail': 'Recorded decision'}]}
                with workspace_lock(self.root):
                    document_proposals.begin_proposal_attempt(self.root, target, 'run-fixture')
                    audit = audit_target_proposal(self.root, target, patch)
                    record = document_proposals.store_document_proposal(
                        self.root, target, 'run-fixture', result, evidence, audit)
                    overview = document_review.overview(self.root, target.target_id)
                self.assertIsNone(overview['proposal_error'])
                self.assertEqual(overview['proposal']['proposal_id'], record['proposal_id'])
                rows = overview['proposal']['consulted_sources']
                self.assertEqual([row['path'] for row in rows], paths)
                for row in rows:
                    if row['kind'] == 'evidence-report':
                        self.assertEqual(row['source_snapshot_sha256'], evidence['source_snapshot_sha256'])
                    else:
                        self.assertEqual(row['sha256'], hashlib.sha256(
                            (self.root / row['path']).read_bytes()).hexdigest())
                self.assertEqual(next(row for row in rows if row['path'] == self.attestation)['claims'],
                                 ['Recorded decision'])
                self.assertEqual((self.root / target.path).read_text(), self.original)
        self.assertEqual(exercised_agents, {'readme-writer', 'doc-writer', 'harness-documenter', 'thesis-writer'})

    def test_out_of_scope_paths_are_reported_not_silently_removed(self):
        target = get_document_target('readme')
        evidence = self.inventory(target)
        outside = ['output/synthesis/context.json', self.missing, '../outside.md']
        with self.assertRaises(ValueError) as exc:
            validate_inspected_sources(target, evidence, outside)
        self.assertIn('missing target: README.md', str(exc.exception))
        for path in outside:
            self.assertIn(path, str(exc.exception))
        with self.assertRaises(ValueError):
            validate_inspected_sources(target, evidence, ['README.md', None])

    def test_review_attestation_change_invalidates_evidence_and_source_attachment(self):
        target = get_document_target('readme')
        evidence = self.inventory(target)
        patch = document_review.unified_patch(target, self.original, self.candidate)
        result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Fixture', 'patch': patch,
                  'metadata': {key: 'fixture' for key in document_proposals.METADATA_FIELDS},
                  'inspected_sources': ['README.md', self.attestation],
                  'evidence': [{'path': self.attestation, 'detail': 'Recorded decision'}]}
        with workspace_lock(self.root):
            document_proposals.begin_proposal_attempt(self.root, target, 'run-fixture')
            audit = audit_target_proposal(self.root, target, patch)
            document_proposals.store_document_proposal(self.root, target, 'run-fixture', result, evidence, audit)
            self.assertIsNotNone(document_review.overview(self.root, 'readme')['proposal'])
            self.write(self.attestation, '{"changed": true}\n')
            overview = document_review.overview(self.root, 'readme')
            self.assertIsNone(overview['proposal'])
            self.assertIsNotNone(overview['proposal_error'])
            self.assertIn(self.attestation, overview['evidence_error'])


if __name__ == '__main__':
    unittest.main()
