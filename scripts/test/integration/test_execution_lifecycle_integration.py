"""Targeted lifecycle across real subprocesses, Git, evidence and review.

Only the OpenCode command is replaced by a local Python program. No provider,
Docker or publication is involved; the disposable repository is never the real one.
"""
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
from scripts.src.document_proposals import load_current_proposal
from scripts.src.document_review import open_review, overview
from scripts.src.document_targets import get_document_target
from scripts.src.process_runner import run_bounded
from scripts.test.system.verify_document_lifecycle import SELECTION, STATE_FILE, verify
from scripts.src.workspace_lock import workspace_lock

ROOT = Path(__file__).resolve().parents[3]
FAKE_AGENT = r'''
import json, sys, time
from pathlib import Path
mode, prompt = sys.argv[1:]
target = prompt.split('Update ONLY ', 1)[1].split(' (target ', 1)[0]
def emit(event):
    print(json.dumps({'sessionID': 'ses_fixture123456', **event}), flush=True)
emit({'type': 'step_start'})
if mode == 'quota':
    emit({'type': 'error', 'error': {'data': {'statusCode': 429, 'message': 'rate limit exceeded'}}})
    sys.exit(0)
result = {'outcome': 'PATCH_PROPOSED', 'reason': 'Correct fixture build command',
          'inspected_sources': [target, 'pom.xml'],
          'evidence': [{'path': 'pom.xml', 'detail': 'Fixture Maven configuration'}],
          'metadata': {key: 'fixture' for key in ('id', 'objective', 'motivation', 'scope',
                       'changes', 'risks', 'validation', 'dependencies')}}
diff = (f'diff --git a/{target} b/{target}\n--- a/{target}\n+++ b/{target}\n'
        '@@ -2 +2 @@\n-Run `./gradlew test`.\n+Run `mvn test`.\n')
emit({'type': 'text', 'part': {'text': 'HARNESS_RESULT_JSON: ' + json.dumps(result) + '\n' + diff}})
if mode == 'timeout':
    time.sleep(60)
'''


class ExecutionLifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'repo'
        self.root.mkdir()
        self.fake = Path(temp.name) / 'fake_agent.py'
        self.fake.write_text(FAKE_AGENT, encoding='utf-8')
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        (self.root / 'scripts/src').mkdir(parents=True)
        # The real evidence subprocess imports these modules inside the fixture.
        for name in ('document_evidence.py', 'document_targets.py', 'execution_state.py',
                     'audit_documentation_evidence.py', 'documentation_style.py',
                     'metrics_evidence.py'):
            shutil.copyfile(ROOT / 'scripts/src' / name, self.root / 'scripts/src' / name)
        self.original = '# Fixture\nRun `./gradlew test`.\n'
        for _, relative, _, _ in SELECTION:
            file = self.root / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(self.original, encoding='utf-8')
        (self.root / 'pom.xml').write_text('<project/>\n', encoding='utf-8')
        (self.root / '.gitignore').write_text('output/\n__pycache__/\n', encoding='utf-8')
        subprocess.run(['git', 'add', '.'], cwd=self.root, check=True)
        self.agent_calls = []

    def run_pipeline(self, selection, *flags, mode='success'):
        def run(command, **kwargs):
            if command[0] == 'opencode':
                self.agent_calls.append(command)
                return run_bounded([sys.executable, str(self.fake), mode, command[-1]], **kwargs)
            # Fail closed if a future planner introduces an unexpected command.
            self.assertEqual(command[:2], ['python3', 'scripts/src/document_evidence.py'])
            return run_bounded([sys.executable, *command[1:]], **kwargs)

        original_which = shutil.which
        with patch.object(harness, 'ROOT', self.root), \
                patch.object(harness, 'DEFAULT_LOGS_DIR', self.root / 'output/logs'), \
                patch.object(harness, 'DEFAULT_PATCHES_DIR', self.root / 'output/proposed_patches'), \
                patch.object(harness.shutil, 'which', side_effect=lambda name: str(self.fake) if name == 'opencode' else original_which(name)), \
                patch.object(harness, 'run_bounded', side_effect=run), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = harness.main(['--documents', selection, '--state-file', str(self.root / STATE_FILE), *flags])
        state = json.loads((self.root / STATE_FILE).read_text())
        self.assertEqual(state, json.loads((self.root / state['archive_file']).read_text()))
        self.assertIsNone(state['current_step'])
        self.assert_sources_unchanged()
        return code, state

    def assert_pipeline_succeeded(self, result):
        code, state = result
        if code != 0:
            diagnostics = []
            for step in state['steps']:
                if step['state'] not in {'FAILED', 'TIMED_OUT', 'CANCELLED', 'INTERRUPTED'}:
                    continue
                details = f"{step['step_id']}: {step['state']} ({step.get('reason')})"
                log_file = step.get('log_file')
                if log_file:
                    path = self.root / log_file
                    if path.is_file():
                        details += '\n' + path.read_text(encoding='utf-8', errors='replace')[-4000:]
                diagnostics.append(details)
            self.fail(f"Expected successful pipeline; exit code {code}\n" + '\n'.join(diagnostics))
        return state

    def assert_sources_unchanged(self):
        for _, relative, _, _ in SELECTION:
            self.assertEqual((self.root / relative).read_text(), self.original)
        self.assertEqual(subprocess.run(['git', 'diff', '--exit-code'], cwd=self.root,
                                        capture_output=True).returncode, 0)

    def test_offline_targets_and_authoritative_manifest(self):
        state = self.assert_pipeline_succeeded(
            self.run_pipeline(','.join(t[0] for t in SELECTION), '--skip-opencode'))
        self.assertEqual(self.agent_calls, [])
        report = verify(self.root)
        self.assertEqual(report['run_id'], state['run_id'])
        self.assertEqual(set(report['documents']), {t[0] for t in SELECTION})

    def test_fake_agent_proposals_reach_review_for_readme_and_thesis(self):
        state = self.assert_pipeline_succeeded(
            self.run_pipeline('readme,thesis-09-harness'))
        self.assertEqual(len(self.agent_calls), 2)
        self.assertTrue(state['review_required'])
        for target_id in ('readme', 'thesis-09-harness'):
            target = get_document_target(target_id)
            proposal = load_current_proposal(self.root, target)
            self.assertEqual(proposal['run_id'], state['run_id'])
            self.assertEqual(overview(self.root, target_id)['proposal']['proposal_id'], proposal['proposal_id'])
            with workspace_lock(self.root):
                row = open_review(self.root, target_id, 'proposal', proposal['proposal_id'])
            self.assertEqual(row['content'], '# Fixture\nRun `mvn test`.\n')
            self.assert_sources_unchanged()

    def test_provider_error_and_timeout_never_activate_partial_proposal(self):
        for mode, expected in (('quota', 'FAILED'), ('timeout', 'TIMED_OUT')):
            with self.subTest(mode=mode):
                self.assert_pipeline_succeeded(self.run_pipeline('readme'))
                code, state = self.run_pipeline('readme', '--agent-timeout', '1',
                                                '--terminate-grace', '1', mode=mode)
                self.assertEqual(code, 1)
                self.assertEqual(state['run_status'], expected)
                self.assertEqual(state['steps'][1]['state'], expected)
                self.assertIsNone(state['steps'][1]['document_proposal_id'])
                with self.assertRaises(ValueError):
                    load_current_proposal(self.root, get_document_target('readme'))

    def test_verifier_rejects_stale_evidence_and_archive(self):
        self.assert_pipeline_succeeded(
            self.run_pipeline(','.join(t[0] for t in SELECTION), '--skip-opencode'))
        state = json.loads((self.root / STATE_FILE).read_text())
        archive = self.root / state['archive_file']
        saved = archive.read_bytes()
        archive.write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'archive mismatch'):
            verify(self.root)
        archive.write_bytes(saved)
        (self.root / 'pom.xml').write_text('<project><changed/></project>\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'stale document evidence'):
            verify(self.root)


if __name__ == '__main__':
    unittest.main()
