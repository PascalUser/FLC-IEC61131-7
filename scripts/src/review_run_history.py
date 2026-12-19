"""Resource-scoped Review Manager log recovery, never cancellation authority."""
from __future__ import annotations

import json
from pathlib import Path
import re

from scripts.src.agent_feedback import LAUNCH_DIR, MAX_MANIFEST_BYTES

LOG_TAIL_BYTES = 24_000


def _directory(root: Path) -> Path:
    directory = root.resolve()
    for part in LAUNCH_DIR.parts:
        directory /= part
        if directory.is_symlink():
            raise ValueError('Unsafe review run history directory')
    return directory


def _mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns if not path.is_symlink() and path.is_file() else -1
    except OSError:
        return -1


def _latest_manifest(root: Path, step_id: str, document_id: str | None):
    """Look across launcher history, not just the last global run or 250 attempts."""
    directory = _directory(root)
    files = [(p, _mtime(p)) for p in directory.glob('*.json')
             if re.fullmatch(r'[0-9]+-[a-f0-9]{8}\.json', p.name)]
    for path, stamp in sorted(files, key=lambda item: (item[1], item[0].name), reverse=True):
        if stamp < 0:
            continue
        try:
            if path.is_symlink() or path.stat().st_size > MAX_MANIFEST_BYTES:
                continue
            state = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(state, dict) or not isinstance(state.get('steps'), list):
                continue
            rows = [row for row in state['steps'] if isinstance(row, dict)
                    and row.get('step_id') == step_id
                    and row.get('document_target_id') in (None, document_id)]
            if len(rows) != 1 or rows[0].get('reason') == 'filtered-by-only':
                continue
            return path, stamp, state
        except (OSError, ValueError, TypeError, RecursionError):
            # An unreadable file has no reliable scope. Historical display is
            # diagnostic only, so an older readable run can still be shown.
            continue
    return None


def _historical_state(root: Path, path: Path, state: dict) -> dict:
    log = path.with_suffix('.log')
    tail = ''
    if not log.is_symlink() and log.is_file():
        try:
            with log.open('rb') as stream:
                stream.seek(max(0, log.stat().st_size - LOG_TAIL_BYTES))
                tail = stream.read(LOG_TAIL_BYTES).decode(errors='replace')
        except OSError:
            pass
    current = next((row for row in state['steps'] if isinstance(row, dict)
                    and row.get('step_id') == state.get('current_step')
                    and row.get('state') == 'RUNNING'), {})
    return {'recovered': True, 'manifest': path.relative_to(root.resolve()).as_posix(),
            'log_tail': tail, 'recorded_run_id': state.get('run_id'),
            'manifest_status': state.get('run_status'),
            'step_heartbeat': current.get('heartbeat'),
            'step_last_activity_at': current.get('last_activity_at'),
            **{key: state.get(key) for key in ('current_step', 'started_at',
                                               'finished_at', 'updated_at', 'last_activity_at')}}


def resource_run_state(root: Path, scope: str, *, document: bool, evidence_step: str,
                       run_info: dict | None, local_running: bool, external_busy: bool,
                       current_state) -> dict:
    """Return only the selected resource's log while preserving global exclusion.

    ``current_state`` is the server-owned live/finished run reader. It must never
    be called for another resource. Recovered manifests cannot cancel anything.
    """
    labels = {'resource_scope': scope, 'resource_kind': 'document' if document else 'module'}
    same = bool(run_info and (run_info.get('target_id') == scope if document else
                run_info.get('target_id') is None and run_info.get('module') == scope))
    if same and local_running:
        return {**current_state(), **labels}
    history = _latest_manifest(root, evidence_step, scope if document else None)
    if same:
        # Prefer the local launch if it is still the latest. A different Review
        # Manager process may have completed a newer run since this one ended.
        local_manifest = root / run_info['manifest']
        local_stamp = max(_mtime(local_manifest), _mtime(root / run_info['log']))
        if history is None or local_manifest.resolve() == history[0] or local_stamp >= history[1]:
            result = current_state()
            if history is not None and local_manifest.resolve() == history[0]:
                result['recorded_run_id'] = history[2].get('run_id')
            return {**result, **labels}
    result = {'running': False, 'workspace_busy': bool(local_running or external_busy),
              'run_id': None, 'cancel_requested': False, 'returncode': None,
              'log_tail': '', **labels}
    if history is not None:
        result.update(_historical_state(root, history[0], history[2]))
    return result
