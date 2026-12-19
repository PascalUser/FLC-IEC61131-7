"""Real local Git evidence and targeted orchestrator execution; no provider calls."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_all_agents as harness
from scripts.src.document_evidence import (build_document_evidence, report_path,
                                       require_current_evidence, validate_target_patch)
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.process_runner import run_bounded

ROOT = Path(__file__).resolve().parents[3]


class DocumentEvidenceIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.target = get_document_target('readme')
        self.original = '# Project\nRun `./gradlew test`.\n'
        self.put('README.md', self.original)
        self.put('pom.xml', '<project/>\n')
        self.put('doc/HARNESS.md', '# Harness\n')
        self.put('doc/PATCH_PROTOCOL.md', '# Protocol\n')
        self.put('src/main/java/compiler/lexer/Lexer.flex', '%%\n')
        self.put('.env', 'SECRET=never-inventory\n')
        self.put('output/generated.md', '# Untracked output\n')
        for name in ('document_evidence.py', 'document_targets.py', 'execution_state.py',
                     'audit_documentation_evidence.py', 'documentation_style.py', 'metrics_evidence.py'):
            path = self.root / 'scripts/src' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / 'scripts/src' / name, path)
        subprocess.run(['git', 'add', 'README.md', 'pom.xml', 'doc', 'src', '.env', 'scripts'],
                       cwd=self.root, check=True)
        self.state = self.root / 'output/state.json'
        self.patches = self.root / 'output/proposed_patches'

    def put(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def report(self):
        evidence = build_document_evidence(self.root, self.target)
        atomic_write_json(self.root / report_path(self.target), evidence)
        return evidence

    @staticmethod
    def diff(relative='README.md', old='Run `./gradlew test`.', new='Run `mvn test`.'):
        return (f'diff --git a/{relative} b/{relative}\n--- a/{relative}\n+++ b/{relative}\n'
                f'@@ -2 +2 @@\n-{old}\n+{new}\n')

    def run_target(self, argv, agent=None):
        def runner(command, **kwargs):
            if command[0] == 'opencode':
                if agent is None:
                    self.fail('Offline execution invoked OpenCode')
                return agent(command)
            return run_bounded([sys.executable, *command[1:]], **kwargs)
        with patch.object(harness, 'ROOT', self.root), \
             patch.object(harness, 'DEFAULT_LOGS_DIR', self.root / 'output/logs'), \
             patch.object(harness, 'DEFAULT_PATCHES_DIR', self.patches), \
             patch.object(harness.shutil, 'which', return_value='/fake/opencode'), \
             patch.object(harness, 'run_bounded', side_effect=runner), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = harness.main([*argv, '--state-file', str(self.state)])
        return code, json.loads(self.state.read_text())

    @staticmethod
    def answer(command, diff):
        result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Verified Maven configuration',
                  'inspected_sources': ['README.md', 'pom.xml'],
                  'evidence': [{'path': 'pom.xml', 'detail': 'Verified project'}],
                  'metadata': {key: 'verified' for key in harness.PATCH_METADATA_FIELDS}}
        raw = json.dumps({'type': 'text', 'sessionID': 'ses_fixture123456',
                          'part': {'text': 'HARNESS_RESULT_JSON: ' + json.dumps(result) + '\n' + diff}})
        return subprocess.CompletedProcess(command, 0, raw + '\n', '')

    def request_answer(self, cmd, outcome, *, actor='readme-writer', source=None):
        source = source or 'src/main/java/compiler/lexer/Lexer.flex'
        self.assertIn('DIAGRAM_REQUEST', cmd[-1])
        request = dict(type='DIAGRAM_REQUEST', subject='lexer_sequence', module='lexer',
                       source_files=[source], purpose='How are literals transformed?',
                       priority='NORMAL', requested_by=actor)
        result = dict(outcome=outcome, reason='Need a verified figure',
                      inspected_sources=['README.md', source],
                      evidence=[dict(path=source, detail='Lexer specification')],
                      evidence_requests=[request])
        diff = ''
        if outcome == 'PATCH_PROPOSED':
            result['metadata'] = dict.fromkeys(harness.PATCH_METADATA_FIELDS, 'verified')
            diff = self.diff()
        if outcome == 'NO_CHANGES':
            result['evidence_requests'].append(dict(request, type='METRIC_REQUEST',
                subject='java_file_count_by_package', purpose='Compare package sizes'))
        raw = json.dumps({'type': 'text', 'sessionID': 'ses_fixture123456',
                          'part': {'text': 'HARNESS_RESULT_JSON: ' + json.dumps(result) + '\n' + diff}})
        return subprocess.CompletedProcess(cmd, 0, raw + '\n', '')

    def test_target_requests_resolve_and_defer_without_editing(self):
        from scripts.src.evidence_requests import read_request
        self.put('src/main/java/compiler/lexer/Token.java', 'package compiler.lexer; public class Token {}\n')
        self.put('src/main/java/compiler/lexer/internal/Kind.java',
                 'package compiler.lexer.internal; public class Kind {}\n')
        (self.root / 'src/test/java').mkdir(parents=True)
        subprocess.run(['git', 'add', 'src'], cwd=self.root, check=True)
        code, manifest = self.run_target(['--documents', 'readme'],
                                         lambda cmd: self.request_answer(cmd, 'NO_CHANGES'))
        step = manifest['steps'][1]
        self.assertEqual(code, 0, step['reason'])
        diagram, chart = [read_request(self.root, key) for key in step['evidence_request_ids']]
        self.assertEqual(diagram['status'], 'DEFERRED')
        self.assertEqual(chart['status'], 'FULFILLED', chart['resolution'])
        data = json.loads((self.root / chart['artifact']['path']).read_text())
        self.assertTrue((self.root / data['visualization']['path']).is_file())
        self.assertIn('FULFILLED', step['agent_reason'])
        self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_request_preserves_block_or_independent_patch(self):
        for outcome in ('BLOCKED', 'PATCH_PROPOSED'):
            with self.subTest(outcome=outcome):
                code, manifest = self.run_target(['--documents', 'readme'],
                                                 lambda cmd: self.request_answer(cmd, outcome))
                step = manifest['steps'][1]
                self.assertEqual(len(step['evidence_request_ids']), 1, step['reason'])
                self.assertEqual(code, int(outcome == 'BLOCKED'))
                self.assertEqual(bool(step['document_proposal_id']), outcome == 'PATCH_PROPOSED')
                self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_invalid_actor_or_untracked_request_source_cannot_register(self):
        untracked = 'src/main/java/compiler/lexer/Unknown.java'
        self.put(untracked, 'class Unknown {}')
        for bad in ({'actor': 'thesis-writer'}, {'source': untracked}):
            code, manifest = self.run_target(['--documents', 'readme'],
                lambda cmd: self.request_answer(cmd, 'BLOCKED', **bad))
            self.assertEqual(code, 1)
            self.assertIn('document-scope-invalid', manifest['steps'][1]['reason'])
            self.assertFalse((self.root / 'output/requests/registry').exists())

    def test_thesis_gap_findings_distinguish_figure_and_metric(self):
        target = get_document_target('thesis-05-analisis-lexico')
        self.put(target.path, '# Capítulo\n(falta gráfico)\nFaltan métricas\n')
        findings = build_document_evidence(self.root, target)['findings']
        self.assertEqual([item['detail'].split()[-1] for item in findings],
                         ['DIAGRAM_REQUEST', 'METRIC_REQUEST'])

    def test_thesis_agent_cannot_silently_skip_both_requests(self):
        target = get_document_target('thesis-05-analisis-lexico')
        self.put(target.path, '# Análisis\nFalta gráfico\nFaltan métricas\n')
        source = 'src/main/java/compiler/lexer/Lexer.flex'

        def answer(cmd, evidence_requests):
            result = dict(outcome='NO_CHANGES', reason='Reviewed the lexer',
                          inspected_sources=[target.path.as_posix(), source],
                          evidence=[dict(path=source, detail='Read lexer specification')],
                          evidence_requests=evidence_requests)
            raw = json.dumps({'type': 'text', 'sessionID': 'ses_fixture123456',
                              'part': {'text': 'HARNESS_RESULT_JSON: ' + json.dumps(result)}})
            return subprocess.CompletedProcess(cmd, 0, raw + '\n', '')

        argv = ['--documents', target.target_id]
        code, manifest = self.run_target(argv, lambda cmd: answer(cmd, []))
        self.assertEqual(code, 1)
        self.assertIn('DIAGRAM_REQUEST, METRIC_REQUEST', manifest['steps'][1]['reason'])
        requests = [dict(type=kind, subject=subject, requested_by='thesis-writer',
                         purpose='Explain lexeme processing', source_files=[source],
                         priority='NORMAL', module='lexer')
                    for kind, subject in [('DIAGRAM_REQUEST', 'lexeme_flow'),
                                          ('METRIC_REQUEST', 'lexeme_categories')]]
        code, manifest = self.run_target(argv, lambda cmd: answer(cmd, requests))
        self.assertEqual(code, 0, manifest['steps'][1]['reason'])
        self.assertEqual(len(manifest['steps'][1]['evidence_request_ids']), 2)

    def test_new_thesis_placeholder_blocks_proposal_but_prose_does_not(self):
        from scripts.src.document_target_audit import audit_target_proposal
        target = get_document_target('thesis-05-analisis-lexico')
        self.put(target.path, '# Análisis\nTexto\n')
        atomic_write_json(self.root / report_path(target), build_document_evidence(self.root, target))
        for line, status in [('(falta gráfico)', 'BLOCKED'),
                             ('Si faltan datos se detiene el análisis.', 'REVIEW_REQUIRED')]:
            diff = self.diff(target.path.as_posix(), 'Texto', line)
            self.assertEqual(audit_target_proposal(self.root, target, diff)['status'], status)

    def test_offline_targeted_pipeline_and_policy_only_target(self):
        code, manifest = self.run_target(['--documents', 'readme,patch-protocol', '--skip-opencode'])
        self.assertEqual(code, 0)
        states = {s['step_id']: s['state'] for s in manifest['steps']}
        self.assertEqual(states, {'document_evidence_readme': 'SUCCEEDED',
                                  'document_update_readme': 'SKIPPED',
                                  'document_evidence_patch_protocol': 'SUCCEEDED'})
        evidence = require_current_evidence(self.root, self.target)
        self.assertEqual(evidence['target_path'], 'README.md')
        self.assertTrue(any(f['category'] == 'gradle-command-in-maven-repository'
                            for f in evidence['findings']))
        self.assertNotIn('.env', {item['path'] for item in evidence['sources']})
        self.assertEqual((self.root / 'README.md').read_text(), self.original)
        self.assertFalse(self.patches.exists())

    def test_source_change_invalidates_report_and_agent_only_fails_closed(self):
        initial = self.report()
        self.put('pom.xml', '<project><changed/></project>\n')
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            require_current_evidence(self.root, self.target)
        self.assertNotEqual(initial['source_snapshot_sha256'],
                            build_document_evidence(self.root, self.target)['source_snapshot_sha256'])
        code, manifest = self.run_target(['--documents', 'readme', '--only', 'document_update_readme'])
        self.assertEqual(code, 1)
        self.assertIn('document-evidence-invalid', manifest['steps'][1]['reason'])
        self.assertFalse(self.patches.exists())

    def test_live_proposal_is_saved_without_editing_document(self):
        code, manifest = self.run_target(['--documents', 'readme'],
                                         lambda cmd: self.answer(cmd, self.diff()))
        self.assertEqual(code, 0)
        self.assertEqual(manifest['steps'][1]['agent_outcome'], 'PATCH_PROPOSED')
        self.assertEqual(manifest['steps'][1]['document_target_id'], 'readme')
        self.assertTrue(manifest['review_required'])
        self.assertEqual((self.patches / 'document_update_readme.patch').read_text(), self.diff())
        self.assertEqual((self.root / 'README.md').read_text(), self.original)

    def test_cross_target_diff_and_source_mutation_rejected(self):
        self.put('doc/HARNESS.md', '# Harness\nold\n')
        for changes_source in (False, True):
            with self.subTest(changes_source=changes_source):
                def agent(cmd):
                    if changes_source:
                        self.put('pom.xml', '<project><changed/></project>\n')
                        diff = self.diff()
                    else:
                        diff = self.diff('doc/HARNESS.md', 'old', 'new')
                    return self.answer(cmd, diff)
                code, manifest = self.run_target(['--documents', 'readme'], agent)
                self.assertEqual(code, 1)
                self.assertIn('document-scope-invalid', manifest['steps'][1]['reason'])
                self.assertFalse(self.patches.exists())

    def test_scope_guard_and_symlink_rejection(self):
        validate_target_patch(self.root, self.target, self.diff())
        with self.assertRaisesRegex(ValueError, 'exactly README.md'):
            validate_target_patch(self.root, self.target, self.diff() + self.diff('doc/HARNESS.md'))
        (self.root / 'README.md').unlink()
        (self.root / 'README.md').symlink_to(self.root / 'pom.xml')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            build_document_evidence(self.root, self.target)


if __name__ == '__main__':
    unittest.main()
