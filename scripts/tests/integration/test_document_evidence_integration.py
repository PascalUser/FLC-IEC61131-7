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
from scripts.document_evidence import (build_document_evidence, report_path,
                                       require_current_evidence, validate_target_patch)
from scripts.document_targets import get_document_target
from scripts.execution_state import atomic_write_json
from scripts.process_runner import run_bounded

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
            path = self.root / 'scripts' / name
            path.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / 'scripts' / name, path)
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
