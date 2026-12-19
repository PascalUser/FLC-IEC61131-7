"""Human review of registered document targets; separate from legacy module reviews.

All mutations are called under the shared workspace lock by review_ui. Review
records are local artifacts, not signatures or authorization against hostile
local filesystem writers. Only explicit publication changes the working tree.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.src.document_evidence import (
    EvidenceMismatch, _git, _read, _safe_path, document_source_bindings, require_current_evidence,
)
from scripts.src.document_proposals import (
    historical_proposal, load_current_proposal, proposal_history,
    revalidate_document_proposal, revalidation_preview,
)
from scripts.src.document_target_audit import audit_target_proposal, inspect_target_document
from scripts.src.document_targets import DOCUMENT_TARGETS, get_document_target
from scripts.src.execution_state import atomic_write_json

STORE = Path('output/review_manager/document_records')
MAX_CONTENT = 1_000_000
MAX_EVENTS = 100


def sha(content: str) -> str:
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def targets() -> list[dict]:
    return [dict(target_id=t.target_id, path=t.path.as_posix(), category=t.category,
                 evidence_profile=t.evidence_profile, agent=t.agent, legacy_module=t.legacy_module)
            for t in DOCUMENT_TARGETS.values()]


def _eligible(target_id):
    target = get_document_target(target_id)
    if target.agent is None:
        raise ValueError('This document is read-only in the review interface')
    return target


def _content(value):
    if (not isinstance(value, str) or not value.strip() or '\0' in value
            or len(value.encode('utf-8')) > MAX_CONTENT):
        raise ValueError('Empty, oversized or invalid Markdown content')
    return value


def _base(root, target):
    return _content(_read(_safe_path(root, target.path)).decode('utf-8'))


def _identity(target, evidence, proposal_id):
    return sha(json.dumps([target.target_id, target.path.as_posix(), evidence['base_sha256'],
                           evidence['source_snapshot_sha256'], proposal_id], separators=(',', ':')))


def _record_path(root, target, key):
    if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{64}', key):
        raise ValueError('Invalid document review ID')
    return _safe_path(root, STORE / target.target_id / (key + '.json'))


def _load(root, target, key):
    row = json.loads(_read(_record_path(root, target, key)))
    if (not isinstance(row, dict) or row.get('id') != key
            or row.get('target_id') != target.target_id or row.get('path') != target.path.as_posix()
            or row.get('status') not in {'REVIEW_REQUIRED', 'EDITED', 'BLOCKED', 'APPROVED', 'REJECTED', 'APPLIED'}
            or row.get('base_sha256') != sha(_content(row.get('original')))
            or _identity(target, row, row.get('proposal_id')) != key):
        raise ValueError('Invalid document review record')
    _content(row.get('content'))
    return row


def _save(root, target, row):
    path = _record_path(root, target, row['id'])
    # The storage reader is bounded; never persist an unreadable record.
    if len(json.dumps(row, indent=2).encode('utf-8')) + 1 > 15_000_000:
        raise ValueError('Document review record exceeds size limit')
    atomic_write_json(path, row)
    return row


def _event(row, status, reason=''):
    if len(row['events']) >= MAX_EVENTS:
        raise ValueError('Document review event limit reached')
    row['status'] = status
    row['reason'] = reason
    row['events'].append(dict(status=status, reason=reason, content_sha256=sha(row['content']),
                              time=datetime.now(timezone.utc).isoformat()))


def _fresh(root, target, row):
    evidence = require_current_evidence(root, target)
    if (row['base_sha256'] != evidence['base_sha256'] or sha(_base(root, target)) != row['base_sha256']
            or row['source_snapshot_sha256'] != evidence['source_snapshot_sha256']):
        raise ValueError('Document or evidence changed; open a fresh review')
    if row['proposal_id'] is not None:
        proposal = load_current_proposal(root, target)
        if proposal['proposal_id'] != row['proposal_id']:
            raise ValueError('Proposal superseded; open a fresh review')
    return evidence


def unified_patch(target, original, content):
    """Preserve exact UTF-8 bytes, including missing final newline."""
    def lf_lines(value):
        parts = value.split('\n')
        return [part + '\n' for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])

    lines = difflib.unified_diff(lf_lines(original), lf_lines(content),
                                fromfile='a/' + target.path.as_posix(), tofile='b/' + target.path.as_posix())
    return ''.join(line if line.endswith('\n') else line + '\n\\ No newline at end of file\n'
                   for line in lines)


def _audit(root, target, row):
    evidence = _fresh(root, target, row)
    patch = unified_patch(target, row['original'], row['content'])
    if patch:
        findings = audit_target_proposal(root, target, patch, expected_evidence=evidence)['findings']
    else:
        findings = inspect_target_document(root, target, row['content'])
    if target.legacy_module:
        # Retain the existing stricter module-specific checks as well.
        from scripts.src.document_proposal_audit import inspect_document
        findings += inspect_document(root, row['content'], target.legacy_module)
    if _fresh(root, target, row) != evidence:
        raise ValueError('Evidence changed during review audit')
    row['findings'] = findings
    return not any(item['severity'] == 'BLOCKER' for item in findings)


def _revision(row):
    return sha(json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(',', ':')))


def _view(root, target, row):
    editable = row['status'] != 'APPLIED'
    try:
        if editable:
            _fresh(root, target, row)
    except (OSError, ValueError):
        editable = False
    return {**row, 'editable': editable, 'revision': _revision(row),
            'review_diff': unified_patch(target, row['original'], row['content'])}


def overview(root, target_id, key=None):
    target = get_document_target(target_id)
    original = _base(root, target)
    result: dict[str, Any] = dict(
        target_id=target_id, path=target.path.as_posix(), original=original,
        agent=target.agent, evidence=None, evidence_error=None, proposal=None,
        proposal_error=None, history=[], review=None,
    )
    try:
        result['evidence'] = require_current_evidence(root, target)
    except (OSError, ValueError) as exc:
        result['evidence_error'] = str(exc)
        if isinstance(exc, EvidenceMismatch):
            result['evidence_summary'] = exc.summary
            result['evidence_diagnostics'] = exc.items
    if target.agent is not None:
        try:
            record = load_current_proposal(root, target)
            # Expose only references from the independently revalidated bundle.
            # No file contents, arbitrary filesystem paths or claimed tool traces.
            evidence = result['evidence']
            if (evidence is None or
                    evidence['source_snapshot_sha256'] != record['source_snapshot_sha256']):
                raise ValueError('Evidence changed while preparing proposal source list')
            bindings = document_source_bindings(target, evidence)
            claims = record['agent_claims']
            details = {}
            for claim in claims['evidence']:
                details.setdefault(claim['path'], []).append(claim['detail'])
            consulted = [dict(path=path, **bindings[path], claims=details.get(path, []))
                         for path in dict.fromkeys(claims['inspected_sources'])]
            result['proposal'] = {k: record[k] for k in ('proposal_id', 'run_id', 'audit', 'agent_claims')}
            if record.get('revalidation'):
                result['proposal']['revalidation'] = record['revalidation']
                for source in consulted:
                    if source['kind'] == 'evidence-report':
                        source['source_snapshot_sha256'] = record['revalidation']['agent_source_snapshot_sha256']
            result['proposal']['consulted_sources'] = consulted
        except (OSError, ValueError) as exc:
            result['proposal_error'] = str(exc)
    if target.agent is not None:
        result['proposal_history'] = proposal_history(root, target)
        latest = result['proposal_history']['latest_id']
        if latest and result['proposal'] is None:
            result['revalidation'] = revalidation_preview(root, target, latest)
    directory = _safe_path(root, STORE / target_id)
    for path in sorted(directory.glob('*.json')):
        row = _load(root, target, path.stem)
        result['history'].append({k: row[k] for k in ('id', 'status', 'proposal_id', 'reason')})
    if key is not None:
        result['review'] = _view(root, target, _load(root, target, key))
    return result


def inspect_proposal(root, target_id, key):
    return historical_proposal(root, _eligible(target_id), key)


def revalidate_proposal(root, target_id, body):
    record = revalidate_document_proposal(root, _eligible(target_id), body.get('proposal_id'),
                                          reason=body.get('reason'), confirm=body.get('confirm'),
                                          expected_snapshot=body.get('source_snapshot_sha256'))
    return {'proposal_id': record['proposal_id'], 'status': record['status']}


def open_review(root, target_id, source, proposal_id=None):
    target = _eligible(target_id)
    evidence = require_current_evidence(root, target)
    original = _base(root, target)
    if sha(original) != evidence['base_sha256']:
        raise ValueError('Document changed during review opening')
    if source == 'proposal':
        record = load_current_proposal(root, target)
        if record['proposal_id'] != proposal_id:
            raise ValueError('Proposal changed; refresh before opening')
        from scripts.src.document_evidence import materialize_target_patch
        content = _content(materialize_target_patch(root, target, record['patch']))
        if sha(content) != record['candidate_sha256']:
            raise ValueError('Proposal candidate changed')
    elif source == 'current' and proposal_id is None:
        content = original
    else:
        raise ValueError('Invalid document review source')
    key = _identity(target, evidence, proposal_id)
    if _record_path(root, target, key).exists():
        row = _load(root, target, key)
        _fresh(root, target, row)
        return _view(root, target, row)
    row = dict(id=key, target_id=target_id, path=target.path.as_posix(), proposal_id=proposal_id,
               base_sha256=evidence['base_sha256'], source_snapshot_sha256=evidence['source_snapshot_sha256'],
               original=original, content=content, approved_sha256=None, findings=[], events=[])
    _event(row, 'REVIEW_REQUIRED' if _audit(root, target, row) else 'BLOCKED')
    return _view(root, target, _save(root, target, row))


def mutate(root, target_id, key, action, body):
    target = _eligible(target_id)
    row = _load(root, target, key)
    if body.get('revision') != _revision(row):
        raise ValueError('Review changed in another session; refresh before continuing')
    if row['status'] == 'APPLIED':
        raise ValueError('Published review is read-only')
    _fresh(root, target, row)
    if action == 'edit':
        row['content'] = _content(body.get('content'))
        row.update(approved_sha256=None, findings=[])
        _event(row, 'EDITED')
    elif action == 'audit':
        passed = _audit(root, target, row)
        row['approved_sha256'] = None
        _event(row, 'REVIEW_REQUIRED' if passed else 'BLOCKED')
    elif action == 'decide':
        reason = body.get('reason')
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            raise ValueError('Provide a review reason (1–1000 characters)')
        decision = body.get('decision')
        if decision == 'APPROVED' and body.get('attest') is True:
            if not _audit(root, target, row):
                raise ValueError('Correct structural blockers before approval')
            row['approved_sha256'] = sha(row['content'])
        elif decision == 'REJECTED':
            row['approved_sha256'] = None
        else:
            raise ValueError('Explicit author attestation required for approval')
        _event(row, decision, reason.strip())
    elif action == 'publish':
        if (body.get('confirm') is not True or row['status'] != 'APPROVED'
                or row['approved_sha256'] != sha(row['content'])):
            raise ValueError('Approve the exact content and explicitly confirm publication')
        if not _audit(root, target, row):
            raise ValueError('Current structural audit is blocked')
        patch = unified_patch(target, row['original'], row['content'])
        if patch:
            _git(root, 'apply', '--check', '--whitespace=error', '-', data=patch.encode('utf-8'))
        _fresh(root, target, row)
        _event(row, 'APPLIED', row['reason'])  # Check event capacity before modifying source.
        if patch:
            _git(root, 'apply', '--whitespace=error', '-', data=patch.encode('utf-8'))
        if sha(_base(root, target)) != row['approved_sha256']:
            raise ValueError('Published bytes differ from approved content')
    else:
        raise ValueError('Unknown document review action')
    return _view(root, target, _save(root, target, row))
