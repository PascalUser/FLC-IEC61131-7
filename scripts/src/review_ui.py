#!/usr/bin/env python3
"""Local-only Harness review server. Run on the host, not in Docker."""
from __future__ import annotations

import argparse
import base64
import importlib
import json
import re
import secrets
import subprocess
import sys
import threading
import time
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import parse_qs, urlsplit

if TYPE_CHECKING or not __package__:
    import review_manager as manager
    from document_proposal_audit import safe_file
    from diagram_reviews import digest
    from rebuild_module_documentation import _unified_patch
    from workspace_lock import WorkspaceBusyError, workspace_busy, workspace_lock
    from run_cancellation import cancellation_requested, request_cancellation
else:
    manager = importlib.import_module(f"{__package__}.review_manager")
    _proposal_audit = importlib.import_module(f"{__package__}.document_proposal_audit")
    _diagram_rev = importlib.import_module(f"{__package__}.diagram_reviews")
    _rebuild = importlib.import_module(f"{__package__}.rebuild_module_documentation")

    safe_file = _proposal_audit.safe_file
    digest = _diagram_rev.digest
    _unified_patch = getattr(_rebuild, "_unified_patch")
    _workspace_lock = importlib.import_module(f"{__package__}.workspace_lock")
    WorkspaceBusyError = _workspace_lock.WorkspaceBusyError
    workspace_busy = _workspace_lock.workspace_busy
    workspace_lock = _workspace_lock.workspace_lock
    _cancellation = importlib.import_module(f"{__package__}.run_cancellation")
    cancellation_requested = _cancellation.cancellation_requested
    request_cancellation = _cancellation.request_cancellation

ROOT = Path(__file__).resolve().parents[2]
# The new backend uses package imports in both supported launch modes.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.src import document_review  # noqa: E402
from scripts.src.agent_feedback import latest_agent_attempt, require_iteration_feedback  # noqa: E402
from scripts.src.document_targets import get_document_target  # noqa: E402
from scripts.src.document_evidence import step_token  # noqa: E402
from scripts.src.review_presentation import render_review_page  # noqa: E402
from scripts.src.review_run_history import resource_run_state  # noqa: E402
from scripts.test.system.verify_workspace_evidence import ensure_workspace  # noqa: E402

PAGE = Path(__file__).with_name('review_ui.html')
DOCUMENT_PAGE = Path(__file__).with_name('review_documents.html')
DOCKER_EXEC = ['docker', 'compose', 'exec', '-T']
DOCKER_DOCS = ['-u', 'devuser', 'docs']
# Rendering intentionally reads Mermaid source from stdin. Harness runs do not.
DOCKER = DOCKER_EXEC + DOCKER_DOCS
DOCKER_HEADLESS = DOCKER_EXEC + ['--interactive=false'] + DOCKER_DOCS
# Run inside the existing docs container, using its installed Mermaid and Chromium.
# Use a PNG, never serve an untrusted SVG/HTML to the review browser.
RENDER = r'''
import base64, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from scripts.src.render_mermaid import find_chrome_executable
content = sys.stdin.read()
cli, chrome = shutil.which('mmdc'), find_chrome_executable()
if not cli or not chrome:
    sys.exit('Mermaid CLI or Chromium unavailable')
with tempfile.TemporaryDirectory(prefix='harness-review-render-') as tmp:
    root = Path(tmp)
    (root / 'diagram.mmd').write_text(content, encoding='utf-8')
    (root / 'mermaid.json').write_text(json.dumps({'securityLevel':'strict','htmlLabels':False}))
    (root / 'puppeteer.json').write_text(json.dumps({'args':['--no-sandbox','--disable-setuid-sandbox']}))
    env = dict(os.environ, PUPPETEER_EXECUTABLE_PATH=str(chrome))
    result = subprocess.run([cli,'-i',str(root/'diagram.mmd'),'-o',str(root/'diagram.png'),
                             '-c',str(root/'mermaid.json'),'-p',str(root/'puppeteer.json'),'-b','white'],
                            capture_output=True, timeout=65, env=env)
    if result.returncode or not (root/'diagram.png').is_file():
        sys.exit((result.stderr or result.stdout).decode(errors='replace')[:1200])
    sys.stdout.write(base64.b64encode((root/'diagram.png').read_bytes()).decode('ascii'))
'''


class ReviewServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, root, port, model, *, refresh_stale_workspace=False):
        self.root = root.resolve()
        self.model = model
        self.refresh_stale_workspace = refresh_stale_workspace
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.process = None
        self.run_info = None
        super().__init__(('127.0.0.1', port), cast(Any, Handler))

    def running(self):
        return self.process is not None and self.process.poll() is None

    def start_run(self, module, live, *, document=False, iteration_run_id=None):
        if type(live) is not bool or (not document and module not in manager.MODULES):
            raise ValueError('Invalid run scope')
        target = get_document_target(module) if document else None
        if target is not None and live and target.agent is None:
            raise ValueError('This document does not permit agent proposals')
        if self.running():
            raise ValueError('Harness already running')
        # Preflight for a clear HTTP conflict. The child still acquires the
        # authoritative lock; another process may win after this check.
        if workspace_busy(self.root):
            raise WorkspaceBusyError('Harness workspace is busy')
        iteration_step = None
        if iteration_run_id is not None:
            if not live:
                raise ValueError('Iteration requires a live agent')
            iteration_step = ('document_update_' + step_token(target) if target is not None
                              else 'docs_update_' + module)
            require_iteration_feedback(self.root, iteration_step, iteration_run_id)
        # Check all registered inventories and individual mounts before creating
        # launcher artifacts or invoking a provider. Refresh is explicit opt-in.
        refreshed = ensure_workspace(self.root, refresh=self.refresh_stale_workspace)
        if refreshed:
            print('Refreshed stale docs mounts; workspace parity verified.', flush=True)
        stamp = f'{int(time.time())}-{secrets.token_hex(4)}'
        # Keep launcher artifacts out of reset targets: a reset may win the
        # lock before the Docker child starts, but cannot move its open log.
        base = f'output/harness_launches/review_ui/{stamp}'
        log = safe_file(self.root, base + '.log')
        log.parent.mkdir(parents=True, exist_ok=True)
        if target is not None:
            cmd = DOCKER_HEADLESS + ['python3', '-u', 'run_all_agents.py', '--documents',
                                     target.target_id, '--state-file', base + '.json']
            session_scope = 'document_' + step_token(target)
        else:
            # Offline runs must not accidentally include an agent step.
            steps = [f'module_evidence_{module}', f'docs_source_first_{module}']
            if live:
                steps.append(f'docs_update_{module}')
            steps.append(f'docs_audit_{module}')
            cmd = DOCKER_HEADLESS + ['python3', '-u', 'run_all_agents.py', '--source-first-docs',
                                     '--modules', module, '--only', ','.join(steps), '--skip-thesis',
                                     '--state-file', base + '.json']
            session_scope = module
        if live:
            cmd += ['--resume-agent-sessions', '--agent-session-dir',
                    f'output/agent_sessions/review_ui_{session_scope}']
            if iteration_step is not None:
                cmd += ['--iterate-agent-result', iteration_step, iteration_run_id]
            if self.model:
                cmd += ['--opencode-model', self.model]
        else:
            cmd += ['--skip-opencode']
        with log.open('xb') as stream:
            self.process = subprocess.Popen(cmd, cwd=self.root, stdin=subprocess.DEVNULL,
                                            stdout=stream, stderr=subprocess.STDOUT)
        self.run_info = {'module': module, 'live': live, 'log': base + '.log',
                         'manifest': base + '.json', 'command': cmd}
        if target is not None:
            self.run_info['target_id'] = target.target_id
        return self.run_state()

    def active_manifest(self):
        if not self.running() or self.run_info is None:
            return None
        file = safe_file(self.root, self.run_info['manifest'])
        try:
            state = json.loads(file.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None  # Child has not acquired the lock/persisted its ID yet.
        if isinstance(state, dict) and state.get('run_status') == 'RUNNING':
            return state
        return None

    def cancel_run(self, run_id):
        state = self.active_manifest()
        if state is None or state.get('run_id') != run_id:
            raise ValueError('No matching active run in this Review Manager session')
        request_cancellation(self.root, safe_file(self.root, self.run_info['manifest']), run_id)
        return {'run_id': run_id, 'cancel_requested': True}

    def run_state(self):
        local_running = self.running()
        external_busy = not local_running and workspace_busy(self.root)
        if self.run_info is None:
            return {'running': local_running, 'workspace_busy': external_busy, 'log_tail': ''}
        file = safe_file(self.root, self.run_info['log'])
        with file.open('rb') as stream:
            stream.seek(max(0, file.stat().st_size - 24_000))
            tail = stream.read().decode(errors='replace')
        state = self.active_manifest()
        run_id = state.get('run_id') if state is not None else None
        return {**self.run_info, 'running': local_running, 'workspace_busy': external_busy,
                'returncode': self.process.poll(), 'log_tail': tail, 'run_id': run_id,
                'cancel_requested': cancellation_requested(self.root, run_id) if run_id else False}

    def document_run_state(self):
        result = self.run_state()
        if self.run_info is not None:
            file = safe_file(self.root, self.run_info['manifest'])
        else:
            # Recover diagnostic history only. A persisted RUNNING manifest is
            # not proof of ownership/liveness, and cannot authorize cancellation.
            directory = safe_file(self.root, 'output/harness_launches/review_ui')
            files = [p for p in directory.glob('*.json') if
                     re.fullmatch(r'[0-9]+-[a-f0-9]{8}\.json', p.name) and not p.is_symlink()]
            if not files:
                return result
            file = max(files, key=lambda p: (p.stat().st_mtime_ns, p.name))
            log = safe_file(self.root, file.with_suffix('.log').relative_to(self.root).as_posix())
            result['recovered'] = True
            if log.is_file():
                with log.open('rb') as stream:
                    stream.seek(max(0, log.stat().st_size - 24_000))
                    result['log_tail'] = stream.read().decode(errors='replace')
        if not file.is_file():
            return result
        if file.stat().st_size > 16_000_000:
            raise ValueError('Oversized run manifest')
        state = json.loads(file.read_text(encoding='utf-8'))
        if not isinstance(state, dict):
            raise ValueError('Invalid run manifest')
        current = next((row for row in state.get('steps', [])
                        if isinstance(row, dict) and row.get('step_id') == state.get('current_step')
                        and row.get('state') == 'RUNNING'), {})
        return {**result, 'manifest_status': state.get('run_status'),
                'step_heartbeat': current.get('heartbeat'),
                'step_last_activity_at': current.get('last_activity_at'),
                **{key: state.get(key) for key in ('current_step', 'started_at',
                                                    'finished_at', 'updated_at', 'last_activity_at')}}

    def scoped_run_state(self, scope, *, document):
        if document:
            target = get_document_target(scope)
            evidence_step = 'document_evidence_' + step_token(target)
        else:
            if scope not in manager.MODULES:
                raise ValueError('Invalid run scope')
            evidence_step = 'module_evidence_' + scope
        local_running = self.running()
        return resource_run_state(
            self.root, scope, document=document, evidence_step=evidence_step,
            run_info=self.run_info, local_running=local_running,
            external_busy=not local_running and workspace_busy(self.root),
            current_state=self.document_run_state)

    def render(self, key):
        row = manager.load(self.root, key)
        manager.fresh(self.root, row)
        if not row['kind'].startswith('diagram'):
            raise ValueError('Only Mermaid files can be rendered')
        content = row['content']
        # Prevent inline Mermaid configuration from weakening renderer settings.
        if '%%{' in content or content.lstrip().startswith('---'):
            raise ValueError('Remove Mermaid configuration directives/front matter before rendering')
        if len(content.encode()) > 250_000:
            raise ValueError('Mermaid exceeds preview size limit')
        proc = subprocess.run(DOCKER + ['python3', '-c', RENDER], cwd=self.root,
                              input=content.encode(), capture_output=True, timeout=90)
        if proc.returncode:
            raise ValueError('Mermaid render: ' + proc.stderr.decode(errors='replace')[:1500])
        png = base64.b64decode(proc.stdout, validate=True)
        if not png.startswith(b'\x89PNG\r\n\x1a\n') or len(png) > 8_000_000:
            raise ValueError('Invalid or oversized PNG preview')
        row['rendered_sha256'] = digest(content.encode())
        manager.save(self.root, row)
        return {'row': row, 'png': proc.stdout.decode('ascii')}


class Handler(BaseHTTPRequestHandler):
    server: ReviewServer

    def respond(self, value: Any, status: int = 200, html: bool = False) -> None:
        payload = value.encode() if html else json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if html else 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

    # noinspection PyPep8Naming
    def do_GET(self):
        if not self.allowed():
            return self.respond({'error': 'Use the printed loopback URL'}, 403)
        parsed = urlsplit(self.path)
        try:
            if parsed.path == '/':
                return self.respond(render_review_page(PAGE, self.server.token), html=True)
            if parsed.path == '/documents':
                return self.respond(render_review_page(DOCUMENT_PAGE, self.server.token), html=True)
            if parsed.path == '/api/document-targets':
                return self.respond(document_review.targets())
            if parsed.path == '/api/document-run-state':
                params = parse_qs(parsed.query, keep_blank_values=True)
                with self.server.lock:
                    if 'target' in params:
                        return self.respond(self.server.scoped_run_state(params['target'][0], document=True))
                    return self.respond(self.server.document_run_state())
            if parsed.path == '/api/document':
                params = parse_qs(parsed.query)
                with self.server.lock, workspace_lock(self.server.root):
                    target = get_document_target(params.get('target', [''])[0])
                    value = document_review.overview(self.server.root, target.target_id,
                                                     params.get('id', [None])[0])
                    value['agent_attempt'] = (latest_agent_attempt(self.server.root,
                                              'document_update_' + step_token(target)) if target.agent else None)
                    return self.respond(value)
            if parsed.path == '/api/document-proposal-history':
                params = parse_qs(parsed.query)
                with self.server.lock, workspace_lock(self.server.root):
                    return self.respond(document_review.inspect_proposal(
                        self.server.root, params.get('target', [''])[0], params.get('id', [''])[0]))
            if parsed.path == '/api/run':
                params = parse_qs(parsed.query, keep_blank_values=True)
                with self.server.lock:
                    if 'module' in params:
                        return self.respond(self.server.scoped_run_state(params['module'][0], document=False))
                    return self.respond(self.server.run_state())
            if parsed.path == '/api/asset':
                params = parse_qs(parsed.query)
                with self.server.lock:
                    return self.respond(manager.open_asset(self.server.root, params.get('name', [''])[0]))
            if parsed.path == '/api/evidence':
                params = parse_qs(parsed.query)
                with self.server.lock:
                    return self.respond(manager.open_evidence(
                        self.server.root, params.get('module', ['parser'])[0],
                        params.get('name', [''])[0]))
            if parsed.path == '/api/history':
                params = parse_qs(parsed.query)
                with self.server.lock:
                    return self.respond(manager.open_history(
                        self.server.root, params.get('module', ['parser'])[0],
                        params.get('id', [''])[0], params.get('version', [''])[0]))
            if parsed.path == '/api/items':
                module = parse_qs(parsed.query).get('module', ['parser'])[0]
                with self.server.lock:
                    value = manager.inventory(self.server.root, module)
                    value['agent_attempt'] = latest_agent_attempt(self.server.root, 'docs_update_' + module)
                    return self.respond(value)
            return self.respond({'error': 'Not found'}, 404)
        except WorkspaceBusyError as exc:
            return self.respond({'error': str(exc)}, 409)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            return self.respond({'error': str(exc)}, 400)

    # noinspection PyPep8Naming
    def do_POST(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        if (not self.allowed() or self.headers.get('Origin') != origin
                or not secrets.compare_digest(self.headers.get('X-Review-Token', ''), self.server.token)):
            return self.respond({'error': 'Invalid local origin or token'}, 403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 5_000_000:
                raise ValueError('Invalid request size')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError('Expected an object')
            action = urlsplit(self.path).path.removeprefix('/api/')
            root = self.server.root
            # Hold the workspace lock for the entire mutation, not only a
            # liveness check. Run launch and cancellation are special: the
            # executing child owns its lock and must observe the request.
            guard = nullcontext() if action in {'run', 'document-run', 'iterate', 'document-iterate', 'cancel'} else workspace_lock(root)
            with self.server.lock, guard:
                if action == 'cancel':
                    return self.respond(self.server.cancel_run(body['run_id']))
                if self.server.running():
                    raise ValueError('Wait for the running Harness before reviewing or publishing')
                if action == 'run':
                    value = self.server.start_run(body['module'], body['live'])
                elif action == 'document-run':
                    value = self.server.start_run(body['target'], body['live'], document=True)
                elif action in {'iterate', 'document-iterate'}:
                    if body.get('confirm') is not True or not isinstance(body.get('run_id'), str) or not body['run_id']:
                        raise ValueError('Explicit iteration confirmation and rejected run ID required')
                    document = action == 'document-iterate'
                    value = self.server.start_run(body['target' if document else 'module'], True,
                                                  document=document, iteration_run_id=body['run_id'])
                elif action == 'document-revalidate':
                    return self.respond(document_review.revalidate_proposal(root, body['target'], body))
                elif action == 'document-open':
                    return self.respond(document_review.open_review(
                        root, body['target'], body['source'], body.get('proposal_id')))
                elif action in {'document-edit', 'document-audit', 'document-decide', 'document-publish'}:
                    return self.respond(document_review.mutate(root, body['target'], body['id'],
                                                               action.removeprefix('document-'), body))
                elif action == 'reset':
                    value = manager.reset_workspace(root, body.get('confirmation'),
                                                    body.get('include_published', False))
                    self.server.process = None
                    self.server.run_info = None
                elif action == 'open':
                    value = manager.open_item(root, body['module'], body['id'])
                elif action == 'edit':
                    value = manager.edit(root, body['id'], body['content'], body.get('purpose', ''), body.get('subject'))
                elif action == 'audit':
                    value = manager.audit(root, body['id'])
                elif action == 'render':
                    value = self.server.render(body['id'])
                elif action == 'decide':
                    value = manager.decide(root, body['id'], body['decision'], body['reason'], body.get('attest'))
                elif action == 'reopen':
                    value = manager.reopen(root, body['id'])
                elif action == 'register_approval':
                    if body.get('confirm') is not True:
                        raise ValueError('Explicit approval registration confirmation required')
                    value = manager.register_approval(root, body['id'], body['reason'], body.get('attest'))
                elif action == 'publish':
                    if body.get('confirm') is not True:
                        raise ValueError('Explicit publication confirmation required')
                    value = manager.publish(root, body['id'])
                else:
                    return self.respond({'error': 'Unknown action'}, 404)
            # Attach a transient diff for the editor; never store it as a competing
            # proposed patch or modify the Harness-generated output.
            target = value.get('row', value) if isinstance(value, dict) else {}
            if 'original' in target and 'content' in target:
                target = {**target, 'review_diff': _unified_patch(Path(target['path']), target['original'], target['content'])}
                value = {**value, 'row': target} if 'row' in value else target
            return self.respond(value)
        except WorkspaceBusyError as exc:
            return self.respond({'error': str(exc)}, 409)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            return self.respond({'error': str(exc)}, 400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--model', default=None, help='Optional OpenCode model for live runs')
    parser.add_argument('--refresh-stale-workspace', action='store_true',
                        help='Opt in to recreating docs once if individual mounts differ; no rebuild')
    args = parser.parse_args()
    server = ReviewServer(ROOT, args.port, args.model,
                          refresh_stale_workspace=args.refresh_stale_workspace)
    print(f'Harness Review: http://127.0.0.1:{server.server_port}', flush=True)
    print('Local host only. Shared workspace locking is active. Ctrl+C stops the interface.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if server.running():
            print('Harness process may still be running; check its log before restarting.', flush=True)
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
