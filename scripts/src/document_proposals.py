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
import uuid

from scripts.src.document_evidence import (
    _read, _safe_path, build_document_evidence, report_path, require_current_evidence,
    step_token, validate_inspected_sources,
)
from scripts.src.document_target_audit import audit_path, audit_target_proposal, proposal_path
from scripts.src.document_targets import DOCUMENT_TARGETS, DocumentTarget, get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.process_runner import CancelCheck, check_cancel

METADATA_FIELDS = ('id', 'objective', 'motivation', 'scope', 'changes',
                   'risks', 'validation', 'dependencies')
MAX_RECORD_BYTES = 64_000_000
MAX_ARCHIVE_BYTES = 96_000_000
HISTORY_LIMIT = 50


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
    # Legacy records may not have an archived snapshot yet. Preserve the
    # checksum-valid proposal even if its original report is no longer available.
    previous = _previous_record(root, target)
    if previous is not None:
        _archive(root, target, previous, _saved_snapshot(root, target, previous))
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
    validate_inspected_sources(target, evidence, paths)
    if not isinstance(items, list) or not 0 < len(items) <= 1024:
        raise ValueError('Invalid proposal evidence claims')
    claims = []
    for item in items:
        if not isinstance(item, dict) or item.get('path') not in paths:
            raise ValueError('Proposal claim must cite an inspected source')
        claims.append({'path': item['path'], 'detail': _bounded_text(item.get('detail'), 'evidence detail')})
    return {'reason': _bounded_text(result.get('reason'), 'reason'), 'metadata': metadata,
            'inspected_sources': paths, 'evidence': claims}


def _bundle(target: DocumentTarget, run_id: str, result: dict, evidence: dict, audit: dict,
            *, revalidation: dict | None = None) -> dict:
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
    if revalidation is not None:
        _validate_revalidation(revalidation)
        payload['revalidation'] = revalidation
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
    _archive(root, target, payload, evidence)
    if require_current_evidence(root, target) != evidence:
        raise ValueError('Document evidence changed during proposal archive')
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
        expected = _bundle(target, stored['run_id'], result, evidence, audit,
                           revalidation=stored.get('revalidation'))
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


def _hex(value):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{64}', value) is not None


def _validate_revalidation(value):
    if (not isinstance(value, dict) or set(value) != {
            'parent_id', 'agent_source_snapshot_sha256', 'reason', 'nonce', 'changed_paths'}
            or not _hex(value['parent_id']) or not _hex(value['agent_source_snapshot_sha256'])
            or not isinstance(value['nonce'], str) or not re.fullmatch(r'[a-f0-9]{32}', value['nonce'])
            or not isinstance(value['changed_paths'], list)
            or not value['changed_paths'] or any(not isinstance(p, str) for p in value['changed_paths'])):
        raise ValueError('Invalid proposal revalidation provenance')
    _bounded_text(value['reason'], 'revalidation reason', 1000)


def _check_archived_record(target, record):
    """Verify the stored identity, not current freshness or human approval."""
    if not isinstance(record, dict):
        raise ValueError('Invalid historical proposal')
    try:
        identity = _identity(target, record['run_id'])
        payload = {key: value for key, value in record.items() if key != 'proposal_id'}
        if (record['status'] != 'REVIEW_REQUIRED' or any(record.get(k) != v for k, v in identity.items())
                or record['proposal_id'] != _sha(_canonical(payload))
                or record['proposal_sha256'] != _sha(record['patch'].encode('utf-8'))
                or not all(_hex(record[k]) for k in ('base_sha256', 'source_snapshot_sha256', 'candidate_sha256'))):
            raise ValueError('Historical proposal identity mismatch')
        if 'revalidation' in record:
            _validate_revalidation(record['revalidation'])
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Invalid historical proposal') from exc
    return record


def _previous_record(root, target):
    try:
        return _check_archived_record(target, _load_record(root, target))
    except (OSError, ValueError):
        return None


def _check_snapshot(target, record, evidence):
    if not isinstance(evidence, dict):
        raise ValueError('Original evidence snapshot unavailable')
    digest = evidence.get('source_snapshot_sha256')
    body = {k: v for k, v in evidence.items() if k != 'source_snapshot_sha256'}
    if (digest != record['source_snapshot_sha256']
            or digest != _sha(json.dumps(body, sort_keys=True, ensure_ascii=False).encode('utf-8'))):
        raise ValueError('Original evidence snapshot digest mismatch')
    expected = _bundle(target, record['run_id'], {**record['agent_claims'], 'patch': record['patch']},
                       evidence, record['audit'], revalidation=record.get('revalidation'))
    if expected != record:
        raise ValueError('Original proposal bundle mismatch')
    return evidence


def _saved_snapshot(root, target, record):
    try:
        evidence = json.loads(_read(_safe_path(root, report_path(target))))
        return _check_snapshot(target, record, evidence)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _archive_dir(target):
    # Under the existing reset/archive scope; never a publication authority.
    return Path('output/document_proposals/history') / target.target_id


def _archive_path(root, target, key):
    if not _hex(key):
        raise ValueError('Invalid historical proposal ID')
    return _safe_path(root, _archive_dir(target) / (key + '.json'))


def _read_archive(root, target, key):
    path = _archive_path(root, target, key)
    if not path.is_file() or path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError('Missing or oversized historical proposal')
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict) or set(value) != {'record', 'evidence'}:
        raise ValueError('Invalid historical proposal bundle')
    record = _check_archived_record(target, value['record'])
    if record['proposal_id'] != key:
        raise ValueError('Historical proposal ID mismatch')
    if value['evidence'] is not None:
        _check_snapshot(target, record, value['evidence'])
    return value


def _archive(root, target, record, evidence):
    _check_archived_record(target, record)
    if evidence is not None:
        _check_snapshot(target, record, evidence)
    path = _archive_path(root, target, record['proposal_id'])
    if path.exists():
        prior = _read_archive(root, target, record['proposal_id'])
        if prior['record'] != record or (evidence is not None and prior['evidence'] not in (None, evidence)):
            raise ValueError('Historical proposal archive conflict')
        # An existing archive is immutable, even when the old report was missing.
        return
    value = {'record': record, 'evidence': evidence}
    if len(json.dumps(value, indent=2).encode('utf-8')) + 1 > MAX_ARCHIVE_BYTES:
        raise ValueError('Historical proposal archive exceeds size limit')
    atomic_write_json(path, value)


def proposal_history(root, target):
    """Bound the inbox; archive files themselves are not pruned."""
    directory = _safe_path(root, _archive_dir(target))
    paths = [p for p in directory.glob('*.json') if _hex(p.stem) and not p.is_symlink() and p.is_file()]
    paths.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    previous = _previous_record(root, target)
    latest = previous['proposal_id'] if previous else None
    keys = [p.stem for p in paths]
    if latest:
        keys = [latest] + [key for key in keys if key != latest]
    return {'ids': keys[:HISTORY_LIMIT], 'total': len(keys), 'latest_id': latest}


def historical_proposal(root, target, key):
    """Read-only diagnostic payload. Never load this through open_review."""
    path = _archive_path(root, target, key)
    if path.exists():
        value = _read_archive(root, target, key)
    else:
        record = _previous_record(root, target)
        if record is None or record['proposal_id'] != key:
            raise ValueError('Unknown historical proposal')
        value = {'record': record, 'evidence': _saved_snapshot(root, target, record)}
    record = value['record']
    return {'record': record, 'evidence': value['evidence'], 'editable': False}


def _source_inventory(report):
    rows = report['sources']
    if not isinstance(rows, list):
        raise ValueError('Invalid historical source inventory')
    result = {}
    for row in rows:
        path, digest = row['path'], row['sha256']
        if not isinstance(path, str) or path in result or (digest is not None and not _hex(digest)):
            raise ValueError('Invalid historical source inventory')
        result[path] = digest
    return result


def revalidation_changes(target, record, previous, current):
    """Unbounded exact comparison for authorization, never display diagnostics.

    Code, configuration, policies, Harness docs, diagram approvals, target bytes,
    source membership and report metadata are mandatory. Only existing peer
    Markdown documents outside the declared file sources may change; an author
    must separately attest that these changes are irrelevant to the proposal.
    """
    _check_snapshot(target, record, previous)
    exclude = {'sources', 'source_snapshot_sha256'}
    if ({k: v for k, v in previous.items() if k not in exclude}
            != {k: v for k, v in current.items() if k not in exclude}):
        raise ValueError('Target content, structural findings or evidence metadata changed')
    old, new = _source_inventory(previous), _source_inventory(current)
    if old.keys() != new.keys():
        raise ValueError('Evidence source membership changed')
    secondary = {t.path.as_posix() for t in DOCUMENT_TARGETS.values()
                 if t.category in {'project', 'module', 'thesis'} and t.agent is not None
                 and t.target_id != 'thesis-09-harness'}
    changed = sorted(p for p in old if old[p] != new[p])
    if not changed:
        raise ValueError('No changed sources to revalidate')
    declared = set(record['agent_claims']['inspected_sources'])
    blocked = [p for p in changed if p not in secondary or p in declared
               or old[p] is None or new[p] is None]
    if blocked:
        raise ValueError('Mandatory or declared source changed: ' + ', '.join(
            json.dumps(p[:160], ensure_ascii=True) for p in blocked[:8])
            + (f' (+{len(blocked)-8} more)' if len(blocked) > 8 else ''))
    return changed


def _revalidation_plan(root, target, key):
    record = _check_archived_record(target, _load_record(root, target))
    if record['proposal_id'] != key:
        raise ValueError('Only the latest proposal can be revalidated; refresh first')
    if (_read(_safe_path(root, proposal_path(target))) != record['patch'].encode('utf-8')
            or json.loads(_read(_safe_path(root, audit_path(target)))) != record['audit']):
        raise ValueError('Document proposal mirrors are inconsistent')
    previous = historical_proposal(root, target, key)['evidence']
    current = build_document_evidence(root, target)
    changed = revalidation_changes(target, record, previous, current)
    return record, previous, current, changed


def revalidation_preview(root, target, key):
    try:
        _, _, current, changed = _revalidation_plan(root, target, key)
        return {'eligible': True, 'changed_paths': changed,
                'source_snapshot_sha256': current['source_snapshot_sha256']}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'eligible': False, 'reason': str(exc)}


def revalidate_document_proposal(root, target, key, *, reason, confirm, expected_snapshot):
    """Explicit human-assisted revalidation under the workspace lock, no AI.

    Never carry forward review decisions. Store a new proposal identity; the
    agent run ID and original declared report digest remain provenance only.
    """
    if confirm is not True:
        raise ValueError('Explicit revalidation attestation required')
    reason = _bounded_text(reason, 'revalidation reason', 1000).strip()
    record, previous, evidence, changed = _revalidation_plan(root, target, key)
    if expected_snapshot != evidence['source_snapshot_sha256']:
        raise ValueError('Evidence changed since revalidation preview; refresh first')
    _archive(root, target, record, previous)
    # Refresh the evidence report, not the document. If audit fails or a write
    # is interrupted, the old record cannot match the new evidence.
    atomic_write_json(_safe_path(root, report_path(target)), evidence)
    audit = audit_target_proposal(root, target, record['patch'], expected_evidence=evidence)
    if (audit['status'] != 'REVIEW_REQUIRED' or audit['candidate_sha256'] != record['candidate_sha256']
            or {k: v for k, v in audit.items() if k != 'source_snapshot_sha256'}
            != {k: v for k, v in record['audit'].items() if k != 'source_snapshot_sha256'}):
        raise ValueError('Independent audit changed; a fresh proposal is required')
    provenance = {'parent_id': key, 'reason': reason, 'nonce': uuid.uuid4().hex,
                  'changed_paths': changed, 'agent_source_snapshot_sha256':
                      record.get('revalidation', {}).get('agent_source_snapshot_sha256', record['source_snapshot_sha256'])}
    payload = _bundle(target, record['run_id'], {**record['agent_claims'], 'patch': record['patch']},
                      evidence, audit, revalidation=provenance)
    if _load_record(root, target) != record or require_current_evidence(root, target) != evidence:
        raise ValueError('Proposal or evidence changed during revalidation')
    # Revoke the old record before replacing compatibility mirrors, commit last.
    atomic_write_json(_safe_path(root, record_path(target)), {**_identity(target, record['run_id']), 'status': 'INACTIVE'})
    _atomic_patch(_safe_path(root, proposal_path(target)), payload['patch'])
    atomic_write_json(_safe_path(root, audit_path(target)), audit)
    _archive(root, target, payload, evidence)
    if require_current_evidence(root, target) != evidence:
        raise ValueError('Evidence changed during proposal revalidation')
    atomic_write_json(_safe_path(root, record_path(target)), payload)
    return payload
