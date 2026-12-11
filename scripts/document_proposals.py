"""Authoritative, source-bound proposal records for the registered document pipeline.

The flat patch and audit are compatibility artifacts, not authorization to review.
Call mutations under the Harness workspace lock. A new live attempt revokes the
previous record before any agent call; only a fully persisted bundle is eligible.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from scripts.document_evidence import _read, _safe_path, report_path, require_current_evidence, step_token
from scripts.document_target_audit import audit_path, audit_target_proposal, proposal_path
from scripts.document_targets import DocumentTarget, get_document_target
from scripts.execution_state import atomic_write_json
from scripts.process_runner import CancelCheck, check_cancel

METADATA_FIELDS = ('id', 'objective', 'motivation', 'scope', 'changes',
                   'risks', 'validation', 'dependencies')
MAX_RECORD_BYTES = 64_000_000


def _identity(target: DocumentTarget, run_id: str) -> dict:
    if target != get_document_target(target.target_id) or target.agent is None:
        raise ValueError('Document target is not eligible for proposals')
    if not isinstance(run_id, str) or not re.fullmatch(r'run-[A-Za-z0-9-]{1,128}', run_id):
        raise ValueError('Invalid proposal run ID')
    return dict(schema_version=1, target_id=target.target_id,
                target_path=target.path.as_posix(), run_id=run_id,
                step_id=f'document_update_{step_token(target)}', agent=target.agent)


def record_path(target: DocumentTarget) -> Path:
    return Path('output/document_proposals') / f'{target.target_id}.json'


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_record(root: Path, target: DocumentTarget) -> dict:
    path = _safe_path(root, record_path(target))
    if not path.is_file() or path.stat().st_size > MAX_RECORD_BYTES:
        raise ValueError('Missing or oversized document proposal record')
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError('Invalid document proposal record')
    return data


def begin_proposal_attempt(root: Path, target: DocumentTarget, run_id: str) -> None:
    """Fail closed on interruption: invalidate first, then remove old mirrors."""
    identity = _identity(target, run_id)
    atomic_write_json(_safe_path(root, record_path(target)),
                      {**identity, 'status': 'INACTIVE'})
    for relative in (proposal_path(target), audit_path(target)):
        path = _safe_path(root, relative)
        path.unlink(missing_ok=True)


def _bounded_text(value, label: str, limit: int = 16_000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit or '\0' in value:
        raise ValueError(f'Invalid proposal {label}')
    return value


def _agent_claims(target: DocumentTarget, result: dict, evidence: dict) -> dict:
    metadata = result.get('metadata')
    if not isinstance(metadata, dict):
        raise ValueError('Missing proposal metadata')
    # The supplied ID and dependencies are untrusted agent claims, not our
    # identity or an automatically satisfied dependency graph.
    metadata = {key: _bounded_text(metadata.get(key), key) for key in METADATA_FIELDS}
    paths = result.get('inspected_sources')
    items = result.get('evidence')
    allowed = {target.path.as_posix(), report_path(target).as_posix()}
    allowed.update(item['path'] for item in evidence['sources'] if item['sha256'] is not None)
    if (not isinstance(paths, list) or not 0 < len(paths) <= 1024
            or not all(isinstance(p, str) and p in allowed for p in paths)
            or target.path.as_posix() not in paths):
        raise ValueError('Invalid proposal inspected sources')
    if not isinstance(items, list) or not 0 < len(items) <= 1024:
        raise ValueError('Invalid proposal evidence claims')
    claims = []
    for item in items:
        if not isinstance(item, dict) or item.get('path') not in paths:
            raise ValueError('Proposal claim must cite an inspected source')
        claims.append({'path': item['path'], 'detail': _bounded_text(item.get('detail'), 'evidence detail')})
    return {'reason': _bounded_text(result.get('reason'), 'reason'), 'metadata': metadata,
            'inspected_sources': paths, 'evidence': claims}


def _bundle(target: DocumentTarget, run_id: str, result: dict, evidence: dict, audit: dict) -> dict:
    patch = result.get('patch')
    if not isinstance(patch, str) or not patch:
        raise ValueError('Missing document patch')
    if (audit.get('status') != 'REVIEW_REQUIRED' or audit.get('auto_applied') is not False
            or audit.get('target_id') != target.target_id
            or audit.get('target_path') != target.path.as_posix()
            or audit.get('base_sha256') != evidence['base_sha256']
            or audit.get('source_snapshot_sha256') != evidence['source_snapshot_sha256']
            or audit.get('patch_sha256') != _sha(patch.encode('utf-8'))):
        raise ValueError('Proposal audit identity or status mismatch')
    payload = {**_identity(target, run_id), 'status': 'REVIEW_REQUIRED',
               'base_sha256': audit['base_sha256'],
               'source_snapshot_sha256': audit['source_snapshot_sha256'],
               'proposal_sha256': audit['patch_sha256'],
               'candidate_sha256': audit['candidate_sha256'],
               'patch': patch, 'audit': audit,
               'agent_claims': _agent_claims(target, result, evidence)}
    payload['proposal_id'] = _sha(_canonical(payload))
    if len(json.dumps(payload, indent=2).encode('utf-8')) + 1 > MAX_RECORD_BYTES:
        raise ValueError('Document proposal record exceeds size limit')
    return payload


def _atomic_patch(path: Path, patch: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f'.{path.name}.', suffix='.tmp', dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(patch.encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def store_document_proposal(root: Path, target: DocumentTarget, run_id: str,
                            result: dict, evidence: dict, audit: dict, *,
                            cancel_requested: CancelCheck | None = None) -> dict:
    """Commit the record last; a partial mirror write never activates a proposal."""
    identity = _identity(target, run_id)
    if _load_record(root, target) != {**identity, 'status': 'INACTIVE'}:
        raise ValueError('Proposal attempt is not current')
    if require_current_evidence(root, target) != evidence:
        raise ValueError('Document evidence changed before proposal storage')
    if result.get('outcome') != 'PATCH_PROPOSED' or result.get('evidence_requests'):
        raise ValueError('Invalid proposal outcome or unsupported evidence requests')
    payload = _bundle(target, run_id, result, evidence, audit)
    # Recheck the independently produced audit and the candidate before storage.
    if audit_target_proposal(root, target, payload['patch'], expected_evidence=evidence) != audit:
        raise ValueError('Document proposal audit changed before storage')
    check_cancel(cancel_requested)
    _atomic_patch(_safe_path(root, proposal_path(target)), payload['patch'])
    atomic_write_json(_safe_path(root, audit_path(target)), audit)
    if require_current_evidence(root, target) != evidence:
        raise ValueError('Document evidence changed during proposal storage')
    check_cancel(cancel_requested)
    atomic_write_json(_safe_path(root, record_path(target)), payload)
    return payload


def load_current_proposal(root: Path, target: DocumentTarget) -> dict:
    """Verify the entire record, current source snapshot and both mirrors.

    Intended for the next Review Manager integration; no publish authority is
    granted. Callers must hold the workspace lock across subsequent mutations.
    """
    stored = _load_record(root, target)
    if stored.get('status') != 'REVIEW_REQUIRED':
        raise ValueError('No active document proposal')
    try:
        try:
            evidence = require_current_evidence(root, target)
        except (OSError, ValueError) as exc:
            raise ValueError(f'Stored proposal unavailable: {exc}') from exc
        patch = stored['patch']
        audit = audit_target_proposal(root, target, patch, expected_evidence=evidence)
        result = {**stored['agent_claims'], 'patch': patch}
        expected = _bundle(target, stored['run_id'], result, evidence, audit)
        if stored != expected:
            raise ValueError('Document proposal record is stale or inconsistent')
        if (_read(_safe_path(root, proposal_path(target))) != patch.encode('utf-8')
                or json.loads(_read(_safe_path(root, audit_path(target)))) != audit):
            raise ValueError('Document proposal mirrors are inconsistent')
        if _load_record(root, target) != stored:
            raise ValueError('Document proposal changed during validation')
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Invalid document proposal record') from exc
    return stored
