"""Document-oriented Review Manager endpoints; no Docker or provider calls."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from typing import Any

from scripts.src import review_ui
from scripts.src.document_evidence import build_document_evidence, report_path
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.run_cancellation import cancellation_requested
from scripts.src.workspace_lock import workspace_lock


class DocumentReviewUIIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        (self.root / 'README.md').write_text('# Project\n', encoding='utf-8')
        subprocess.run(['git', 'add', 'README.md'], cwd=self.root, check=True)
        target = get_document_target('readme')
        atomic_write_json(self.root / report_path(target), build_document_evidence(self.root, target))
        self.server = review_ui.ReviewServer(self.root, 0, None)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, path, payload=None, authorized=True) -> tuple[int, Any]:
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            headers = {'Content-Type': 'application/json',
                       'Origin': f'http://127.0.0.1:{self.server.server_port}'}
            if authorized:
                headers['X-Review-Token'] = self.server.token
            connection.request('GET' if payload is None else 'POST', path,
                               body=None if payload is None else json.dumps(payload), headers=headers)
            response = connection.getresponse()
            content = response.read().decode('utf-8')
            return response.status, json.loads(content) if 'application/json' in response.getheader('Content-Type') else content
        finally:
            connection.close()

    def test_registered_document_page_and_authorized_publication(self):
        status, page = self.request('/documents')
        self.assertEqual(status, 200)
        self.assertIn(self.server.token, page)
        self.assertIn('Document review', page)
        status, targets = self.request('/api/document-targets')
        self.assertEqual(status, 200)
        self.assertIn('readme', [t['target_id'] for t in targets])
        self.assertEqual(self.request('/api/document?target=readme')[0], 200)
        open_request = {'target': 'readme', 'source': 'current'}
        self.assertEqual(self.request('/api/document-open', open_request, False)[0], 403)
        status, row = self.request('/api/document-open', open_request)
        self.assertEqual(status, 200)
        identity = {'target': 'readme', 'id': row['id'], 'revision': row['revision']}
        status, row = self.request('/api/document-edit', {**identity, 'content': '# Reviewed\n'})
        self.assertEqual(status, 200)
        identity['revision'] = row['revision']
        status, row = self.request('/api/document-decide', {**identity, 'decision': 'APPROVED',
                                                              'reason': 'Checked content', 'attest': True})
        self.assertEqual(status, 200)
        identity['revision'] = row['revision']
        self.assertEqual(self.request('/api/document-publish', {**identity, 'confirm': False})[0], 400)
        self.assertEqual(self.request('/api/document-publish', {**identity, 'confirm': True}, False)[0], 403)
        status, row = self.request('/api/document-publish', {**identity, 'confirm': True})
        self.assertEqual(status, 200)
        self.assertEqual(row['status'], 'APPLIED')
        self.assertEqual((self.root / 'README.md').read_text(), '# Reviewed\n')

    def test_workspace_lock_and_policy_target_are_enforced(self):
        self.assertEqual(self.request('/api/document?target=../README.md')[0], 400)
        self.assertEqual(self.request('/api/document-open', {'target': 'test-protocol', 'source': 'current'})[0], 400)
        with workspace_lock(self.root):
            self.assertEqual(self.request('/api/document?target=readme')[0], 409)
            self.assertEqual(self.request('/api/document-open', {'target': 'readme', 'source': 'current'})[0], 409)
            self.assertEqual(self.request('/api/document-run', {'target': 'readme', 'live': False})[0], 409)

    def test_workspace_parity_failure_blocks_live_and_offline_launches(self):
        with patch.object(review_ui, 'ensure_workspace',
                          side_effect=ValueError('Workspace evidence parity failed')), \
                patch.object(review_ui.subprocess, 'Popen') as popen:
            for path, body in (
                ('/api/document-run', {'target': 'readme', 'live': True}),
                ('/api/document-run', {'target': 'readme', 'live': False}),
                ('/api/run', {'module': 'parser', 'live': True}),
                ('/api/run', {'module': 'parser', 'live': False}),
            ):
                with self.subTest(path=path, body=body):
                    status, error = self.request(path, body)
                    self.assertEqual(status, 400)
                    self.assertIn('Workspace evidence parity failed', error['error'])
            popen.assert_not_called()
            self.assertIsNone(self.server.run_info)

    def test_targeted_launch_and_cancellation(self):
        process = Mock()
        process.poll.return_value = None
        with patch.object(review_ui, 'ensure_workspace', return_value=False) as preflight, \
                patch.object(review_ui.subprocess, 'Popen', return_value=process) as popen:
            self.assertEqual(self.request('/api/document-run', {'target': 'patch-protocol', 'live': True})[0], 400)
            status, state = self.request('/api/document-run', {'target': 'readme', 'live': False})
            self.assertEqual(status, 200)
            preflight.assert_called_once_with(self.root, refresh=False)
            command = popen.call_args.args[0]
            self.assertEqual(command[:8], ['docker', 'compose', 'exec', '-T',
                                           '--interactive=false', '-u', 'devuser', 'docs'])
            self.assertEqual(popen.call_args.kwargs['stdin'], subprocess.DEVNULL)
            self.assertNotIn('--interactive=false', review_ui.DOCKER)
            self.assertIn('--documents', command)
            self.assertEqual(command[command.index('--documents') + 1], 'readme')
            self.assertIn('--skip-opencode', command)
            self.assertNotIn('--modules', command)
            run_id = 'run-20261210T000000Z-' + 'a' * 32
            atomic_write_json(self.root / state['manifest'], {'run_id': run_id, 'run_status': 'RUNNING',
                                                              'current_step': 'document_evidence_readme'})
            with workspace_lock(self.root):
                status, state = self.request('/api/document-run-state')
                self.assertEqual(status, 200)
                self.assertEqual(state['current_step'], 'document_evidence_readme')
                self.assertEqual(state['run_id'], run_id)
                self.assertEqual(self.request('/api/cancel', {'run_id': run_id})[0], 200)
                self.assertTrue(cancellation_requested(self.root, run_id))

    def test_recovered_manifest_is_diagnostic_not_cancellation_authority(self):
        directory = self.root / 'output/harness_launches/review_ui'
        manifest = directory / '1234-aabbccdd.json'
        run_id = 'run-20261210T000000Z-' + 'b' * 32
        atomic_write_json(manifest, {'run_id': run_id, 'run_status': 'RUNNING', 'current_step': 'document_update_readme'})
        manifest.with_suffix('.log').write_text('last recorded log\n', encoding='utf-8')
        status, state = self.request('/api/document-run-state')
        self.assertEqual(status, 200)
        self.assertTrue(state['recovered'])
        self.assertFalse(state['running'])
        self.assertIsNone(state.get('run_id'))
        self.assertEqual(state['manifest_status'], 'RUNNING')
        self.assertEqual(state['log_tail'], 'last recorded log\n')
        self.assertEqual(self.request('/api/cancel', {'run_id': run_id})[0], 400)


    def test_iterate_rejected_agent_requires_matching_run_and_confirmation(self):
        run_id = 'run-20261216T210625Z-' + 'c' * 32
        manifest = self.root / 'output/harness_launches/review_ui/1234-aabbccdd.json'
        atomic_write_json(manifest, {'run_id': run_id, 'run_status': 'FAILED', 'steps': [{
            'step_id': 'document_update_readme', 'kind': 'opencode', 'state': 'FAILED',
            'reason': 'invalid-agent-result: expected exactly one HARNESS_RESULT_JSON line',
            'opencode_session_id': 'ses_feedback123'}]})
        status, view = self.request('/api/document?target=readme')
        self.assertEqual(status, 200)
        self.assertTrue(view['agent_attempt']['can_iterate'])
        self.assertIn('Iterate solution', self.request('/documents')[1])
        request = {'target': 'readme', 'run_id': run_id, 'confirm': True}
        process = Mock()
        process.poll.return_value = None
        with patch.object(review_ui, 'ensure_workspace', return_value=False) as preflight, \
                patch.object(review_ui.subprocess, 'Popen', return_value=process) as popen:
            self.assertEqual(self.request('/api/document-iterate', request, False)[0], 403)
            self.assertEqual(self.request('/api/document-iterate', {**request, 'confirm': False})[0], 400)
            self.assertEqual(self.request('/api/document-iterate', {**request, 'run_id': 'run-wrong'})[0], 400)
            self.assertEqual(self.request('/api/document-iterate', {**request, 'target': 'harness'})[0], 400)
            popen.assert_not_called()
            preflight.assert_not_called()
            self.assertEqual(self.request('/api/document-iterate', request)[0], 200)
            command = popen.call_args.args[0]
            i = command.index('--iterate-agent-result')
            self.assertEqual(command[i+1:i+3], ['document_update_readme', run_id])
            self.assertIn('--resume-agent-sessions', command)
            self.assertNotIn('--repair-invalid-agent-result', command)
            preflight.assert_called_once()
            popen.assert_called_once()


if __name__ == '__main__':
    unittest.main()
