"""Verify targeted offline acceptance in the disposable acceptance workspace.

Run as a module after the documents_offline stage; no model or publication.
This checks the actual evidence against current source bytes, not just exit codes.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

from scripts.src.document_evidence import _safe_path, require_current_evidence
from scripts.src.document_proposals import record_path
from scripts.src.document_target_audit import audit_path, proposal_path
from scripts.src.document_targets import get_document_target

SELECTION = (
    ('readme', 'README.md', 'readme', True),
    ('thesis-09-harness', 'doc/thesis/09-harness.md', 'thesis_09_harness', True),
    ('patch-protocol', 'doc/PATCH_PROTOCOL.md', 'patch_protocol', False),
)
STATE_FILE = Path('output/acceptance-documents.json')
RUN_ID = re.compile(r'run-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{32}\Z')


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(root: Path, relative: Path) -> dict:
    data = json.loads(_safe_path(root, relative).read_bytes())
    require(isinstance(data, dict), f'Invalid acceptance object: {relative}')
    return data


def verify(root: Path) -> dict:
    """The isolated run must be terminal, evidence-current and proposal-free."""
    root = root.resolve()
    state = read_json(root, STATE_FILE)
    run_id = state.get('run_id')
    require(isinstance(run_id, str) and RUN_ID.fullmatch(run_id) is not None,
            'Invalid document acceptance run ID')
    require(state.get('schema_version') == 2 and state.get('run_status') == 'SUCCEEDED'
            and state.get('current_step') is None and bool(state.get('finished_at'))
            and state.get('review_required') is False, 'Document acceptance run is not terminal and successful')
    archive = STATE_FILE.parent / 'harness_runs' / run_id / 'manifest.json'
    require(state.get('archive_file') == archive.as_posix() and read_json(root, archive) == state,
            'Document acceptance manifest/archive mismatch')
    expected = []
    reports = {}
    for target_id, path, token, has_agent in SELECTION:
        target = get_document_target(target_id)
        require(target.path.as_posix() == path and (target.agent is not None) == has_agent,
                f'Unexpected registered target: {target_id}')
        expected.append((f'document_evidence_{token}', target_id, 'script', 'SUCCEEDED'))
        if has_agent:
            expected.append((f'document_update_{token}', target_id, 'opencode', 'SKIPPED'))
        evidence = require_current_evidence(root, target)
        reports[target_id] = {'path': path, 'source_snapshot_sha256': evidence['source_snapshot_sha256'],
                              'base_sha256': evidence['base_sha256'], 'sources': len(evidence['sources']),
                              'findings': len(evidence['findings'])}
        for relative in (record_path(target), proposal_path(target), audit_path(target)):
            require(not _safe_path(root, relative).exists(), f'Unexpected offline proposal artifact: {relative}')
    rows = state['steps']
    actual = [(row['step_id'], row['document_target_id'], row['kind'], row['state']) for row in rows]
    require(actual == expected, 'Unexpected document acceptance step sequence or state')
    for row in rows:
        if row['kind'] == 'opencode':
            require(row.get('reason') == 'skipped-by-flag:--skip-opencode', 'Agent was not explicitly skipped')
        else:
            require(row.get('returncode') == 0, 'Evidence stage failed')
        require(all(row.get(key) is None for key in ('agent_outcome', 'document_proposal_id',
                                                     'document_proposal_file', 'proposed_patch_file')),
                'Unexpected agent result in offline manifest')
    return {'run_id': run_id, 'steps': [row['step_id'] for row in rows], 'documents': reports}


def main() -> int:
    try:
        print(json.dumps(verify(Path.cwd()), indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f'Document lifecycle acceptance failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
