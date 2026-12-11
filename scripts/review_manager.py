#!/usr/bin/env python3
"""Local review operations. Only explicit publication/registration writes doc/."""
from __future__ import annotations

import base64
import importlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from diagram_reviews import digest, review_path, reviewed_diagrams, approved_subject, NAME
    from diagram_scope import scope_evidence
    from document_proposal_audit import inspect_document, safe_file
    from extract_module_evidence import build_module_evidence
    from rebuild_module_documentation import _unified_patch, HEADING
    from diagram_evidence import SUBJECTS
    from document_targets import REVIEW_MODULES, module_document_path
else:
    _diagram_rev = importlib.import_module(f"{__package__}.diagram_reviews")
    _proposal_audit = importlib.import_module(f"{__package__}.document_proposal_audit")
    _extract_ev = importlib.import_module(f"{__package__}.extract_module_evidence")
    _rebuild = importlib.import_module(f"{__package__}.rebuild_module_documentation")
    _diagram_ev = importlib.import_module(f"{__package__}.diagram_evidence")
    _targets = importlib.import_module(f"{__package__}.document_targets")

    digest = _diagram_rev.digest
    review_path = _diagram_rev.review_path
    reviewed_diagrams = _diagram_rev.reviewed_diagrams
    approved_subject = _diagram_rev.approved_subject
    NAME = _diagram_rev.NAME
    scope_evidence = _diagram_rev.scope_evidence
    inspect_document = _proposal_audit.inspect_document
    safe_file = _proposal_audit.safe_file
    build_module_evidence = _extract_ev.build_module_evidence
    _unified_patch = getattr(_rebuild, "_unified_patch")
    HEADING = _rebuild.HEADING
    SUBJECTS = _diagram_ev.SUBJECTS
    REVIEW_MODULES = _targets.REVIEW_MODULES
    module_document_path = _targets.module_document_path

MODULES = REVIEW_MODULES
STORE = 'output/review_manager'
MAX = 16_000_000
MAX_CONTENT = 1_000_000

# Reference material, not reviewable publication proposals.
EVIDENCE_FILES = {
    'inventory': ('Source inventory', 'output/evidence/modules/{module}.json'),
    'draft': ('Deterministic rebuild', 'output/document_drafts/{module}.md'),
    'comparison': ('Document comparison', 'output/document_drafts/{module}.comparison.json'),
    'audit': ('Deterministic audit', 'output/document_audits/{module}.json'),
    'agent_audit': ('OpenCode audit', 'output/document_audits/{module}.agent.json'),
    'catalog': ('Diagram catalog', 'output/diagram_catalogs/{module}.json'),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def read(root, path):
    file = safe_file(root, path)
    if file.stat().st_size > MAX:
        raise ValueError('Review file exceeds size limit')
    return file.read_bytes()


def optional(root, path):
    file = safe_file(root, path)
    return read(root, path) if file.is_file() else None


def json_read(root, path):
    data = optional(root, path)
    return json.loads(data) if data is not None else None


def write(root, path, value):
    file = safe_file(root, path)
    file.parent.mkdir(parents=True, exist_ok=True)
    safe_file(root, path)
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
        tmp.write(data)
        name = tmp.name
    try:
        os.replace(name, file)
    finally:
        Path(name).unlink(missing_ok=True)


def text(data):
    return None if data is None else data.decode('utf-8')


def sha(data):
    return None if data is None else digest(data)


def snapshot(root, module):
    if module not in MODULES:
        raise ValueError('Unsupported module')
    return build_module_evidence(root, module)['snapshot']['sha256']


def git(root, *args, data=None):
    proc = subprocess.run(['git', *args], cwd=root, input=data, capture_output=True, timeout=30)
    if proc.returncode:
        raise ValueError('Git: ' + proc.stderr.decode(errors='replace')[:1500])
    return proc.stdout


def candidate(root, path, base, patch):
    """Materialize an untrusted patch only in an isolated repository."""
    _ = root
    with tempfile.TemporaryDirectory(prefix='harness-review-') as temp:
        directory = Path(temp)
        git(directory, 'init', '-q')
        stat = git(directory, 'apply', '--numstat', '-z', '-', data=patch)
        rows = stat.rstrip(b'\0').split(b'\0')
        if len(rows) != 1 or rows[0].split(b'\t', 2)[-1] != path.encode():
            raise ValueError('Proposal must affect only ' + path)
        target = directory / path
        target.parent.mkdir(parents=True)
        if base is not None:
            target.write_bytes(base)
        git(directory, 'apply', '--check', '--whitespace=error', '-', data=patch)
        git(directory, 'apply', '--whitespace=error', '-', data=patch)
        if target.is_symlink() or not target.is_file():
            raise ValueError('Proposal must produce a regular text file')
        return text(read(directory, path))


def record_path(key):
    if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{64}', key):
        raise ValueError('Invalid review identifier')
    return f'{STORE}/records/{key}.json'


def load(root, key):
    row = json_read(root, record_path(key))
    if not row or row['id'] != key:
        raise ValueError('Unknown review')
    module, kind, path = row['module'], row['kind'], row['path']
    if module not in MODULES or kind not in {'agent', 'rebuild', 'document', 'diagram', 'diagram_patch'}:
        raise ValueError('Invalid stored review scope')
    if kind.startswith('diagram'):
        review_path(module, path)
        if kind == 'diagram_patch':
            subject = row['subject']
            if subject not in SUBJECTS or row.get('patch') != f'output/proposed_patches/diagram_{module}_{subject}.patch':
                raise ValueError('Invalid stored diagram proposal')
    elif path != module_document_path(module):
        raise ValueError('Invalid stored document target')
    expected_patch = {'agent': f'output/proposed_patches/docs_update_{module}.patch',
                      'rebuild': f'output/proposed_patches/docs_rebuild_{module}.patch'}.get(kind)
    if not kind.startswith('diagram') and row.get('patch') != expected_patch:
        raise ValueError('Invalid stored document proposal')
    if kind == 'diagram' and row.get('patch') is not None:
        raise ValueError('Existing diagram must not have a proposal path')
    base = row['original']
    if sha(None if base is None else base.encode()) != row['base_sha256']:
        raise ValueError('Stored review base hash mismatch')
    expected_id = digest(json.dumps([module, kind, path, row['base_sha256'], row['proposal_sha256'],
                                     row['source_snapshot_sha256']], separators=(',', ':')).encode())
    if expected_id != key:
        raise ValueError('Stored review fingerprint mismatch')
    return row


def save(root, row):
    write(root, record_path(row['id']), row)
    return row


def fingerprint(root, spec, source):
    base = optional(root, spec['path'])
    proposal = optional(root, spec['patch']) if spec.get('patch') else None
    key = digest(json.dumps([spec['module'], spec['kind'], spec['path'], sha(base), sha(proposal), source],
                            separators=(',', ':')).encode())
    return key, base, proposal


def specs(root, module):
    path = module_document_path(module)
    rows = []
    for kind, name, title in [('rebuild', f'docs_rebuild_{module}', 'Deterministic rebuild'),
                              ('agent', f'docs_update_{module}', 'OpenCode proposal')]:
        patch = f'output/proposed_patches/{name}.patch'
        if optional(root, patch):
            rows.append(dict(module=module, kind=kind, path=path, patch=patch, title=title))
    if optional(root, path) is not None:
        rows.append(dict(module=module, kind='document', path=path, title='Current document'))
    catalog = json_read(root, f'output/diagram_catalogs/{module}.json') or {}
    for item in catalog.get('diagrams', []):
        path = item['path']
        review_path(module, path)  # validate exact scope before any access
        subject = item.get('subject')
        patch = item.get('proposed_patch')
        if (subject in SUBJECTS and patch == f'output/proposed_patches/diagram_{module}_{subject}.patch'
                and optional(root, patch)):
            rows.append(dict(module=module, kind='diagram_patch', path=path, patch=patch,
                             title=Path(path).stem, subject=subject, purpose=item.get('purpose', ''),
                             catalog_snapshot=catalog.get('source_snapshot_sha256')))
    directory = safe_file(root, 'doc/diagrams')
    for file in sorted(directory.glob('*.mmd')):
        if NAME.fullmatch(file.name):
            path = file.relative_to(root).as_posix()
            rows.append(dict(module=module, kind='diagram', path=path, title=file.stem))
    return rows


def evidence_items(root, module):
    if module not in MODULES:
        raise ValueError('Unsupported module')
    result = []
    for name, (title, pattern) in EVIDENCE_FILES.items():
        path = pattern.format(module=module)
        if safe_file(root, path).is_file():
            result.append(dict(id=name, kind='evidence', title=title, path=path,
                               status='REFERENCE', view='evidence'))
    return result


def open_evidence(root, module, name):
    """Read only allowlisted evidence; never create a review or write a file."""
    for item in evidence_items(root, module):
        if item['id'] == name:
            return {**item, 'content': text(read(root, item['path']))}
    raise ValueError('Unknown or unavailable evidence')


# Assets are derived images or illustrations, not Mermaid review targets.
ASSET_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
               '.gif': 'image/gif', '.webp': 'image/webp'}
ASSET_LIMIT = 8_000_000


def asset_items(root):
    result = []
    files = []
    for folder in ('doc/assets', 'output/charts'):
        try:
            directory = safe_file(root, folder)
        except ValueError:
            continue
        files.extend(directory.rglob('*'))
    for file in sorted(files):
        if file.suffix.lower() not in ASSET_TYPES or not file.is_file():
            continue
        path = file.relative_to(root).as_posix()
        try:
            safe_file(root, path)
        except ValueError:
            continue  # do not expose symlink targets
        status = ('DERIVED_IMAGE' if path.startswith(('doc/assets/rendered_diagrams/', 'output/charts/'))
                  else 'EXISTING_IMAGE')
        result.append(dict(id=path, path=path, title=file.stem, kind='asset',
                           status=status, view='assets'))
    return result


def open_asset(root, name):
    for item in asset_items(root):
        if item['id'] == name:
            file = safe_file(root, item['path'])
            if file.stat().st_size > ASSET_LIMIT:
                raise ValueError('Image exceeds preview size limit')
            data = read(root, item['path'])
            if len(data) > ASSET_LIMIT:
                raise ValueError('Image exceeds preview size limit')
            return {**item, 'mime': ASSET_TYPES[file.suffix.lower()],
                    'image': base64.b64encode(data).decode('ascii')}
    raise ValueError('Unknown or unavailable image')


def display_status(row):
    """Presentation only: existing bytes are not awaiting publication."""
    status = row['status']
    if row['kind'] == 'diagram':
        if status in {'PENDING', 'REVIEW_REQUIRED', 'EDITED'}:
            if row.get('original') != row.get('content'):
                return 'CHANGES_REVIEW_REQUIRED'
            return 'EXISTING_NOT_REVIEWED'
        if status == 'APPLIED':
            return 'PUBLISHED_REVIEWED'
    if (row['kind'].startswith('diagram') and status == 'APPROVED' and
            row.get('original') is not None and row['original'] == row.get('content')):
        return 'APPROVAL_READY'
    return status


def inventory(root, module):
    source = snapshot(root, module)
    approved = {row['path']: row for row in reviewed_diagrams(root, module, source)}
    approved_subjects = {row['subject'] for row in approved.values() if row['subject']}
    stored = []
    directory = safe_file(root, f'{STORE}/records')
    for file in directory.glob('*.json'):
        row = load(root, file.stem)
        if row['module'] == module:
            stored.append(row)
    # A published patch can remain on disk even after its base fingerprint has
    # changed. Do not treat that consumed patch as a new review.
    consumed = {(row['kind'], row['path'], row['proposal_sha256'], row['source_snapshot_sha256'])
                for row in stored if row['status'] == 'APPLIED' and row.get('patch')}
    records = []
    current_keys = set()
    rejected_updates = {}
    for spec in specs(root, module):
        kind, path = spec['kind'], spec['path']
        if kind in {'rebuild', 'document'}:
            continue  # reference material / base editor, not actionable items
        if kind == 'diagram_patch' and (
                spec.get('catalog_snapshot') not in (None, source) or
                spec.get('subject') in approved_subjects):
            continue  # stale catalog or already satisfied by a reviewed diagram
        key, base, proposal = fingerprint(root, spec, source)
        if (kind, path, sha(proposal), source) in consumed:
            continue
        current_keys.add(key)
        row = load(root, key) if optional(root, record_path(key)) is not None else None
        status = row['status'] if row else 'PENDING'
        findings = row.get('findings', []) if row else []
        previous = approved.get(path)
        if kind == 'diagram':
            if previous and (not row or status == 'APPLIED' or
                             (not row['events'] and row['content'] == text(base))):
                status = 'PUBLISHED_REVIEWED'
            elif status == 'APPLIED' and not previous:
                status = 'REVIEW_REQUIRED'  # attestation withdrawn/invalid
        if kind == 'diagram_patch' and status == 'REJECTED':
            rejected_updates[path] = row
        if kind == 'agent' and not row:
            report = json_read(root, f'output/document_audits/{module}.agent.json') or {}
            if report.get('patch_sha256') == sha(proposal):
                status = report.get('status', status)
                findings = report.get('findings', [])
        if kind == 'diagram':
            view = 'diagrams'  # even rejected existing files remain discoverable
        elif status in {'REJECTED', 'APPLIED'}:
            continue  # decision remains available in history
        elif status == 'APPROVED':
            view = 'diagrams' if kind == 'diagram_patch' else 'approved'
        else:
            view = 'proposals'
        records.append({**spec, 'id': key, 'status': status, 'findings': findings,
                        'approved_diagram': previous, 'view': view,
                        'display_status': display_status({**(row or {}), 'kind': kind, 'status': status}),
                        'reason': row.get('reason', '') if row else (previous or {}).get('reason', '')})
    # Exactly one active diagram entry per target. An approved, not-yet-
    # published proposal takes precedence over the older file on disk.
    approved_paths = {r['path'] for r in records if r['kind'].startswith('diagram')
                      and r['status'] == 'APPROVED'}
    diagrams = {}
    visible = []
    for row in records:
        if row['view'] == 'diagrams':
            previous = diagrams.get(row['path'])
            if previous is None or row['kind'] == 'diagram_patch':
                diagrams[row['path']] = row
        elif not (row['kind'] == 'diagram_patch' and row['path'] in approved_paths):
            visible.append(row)
    for path, item in diagrams.items():
        if path in rejected_updates:
            rejected = rejected_updates[path]
            item['related_decision'] = {'status': 'REJECTED', 'reason': rejected['reason'],
                                        'id': rejected['id']}
    visible.extend(diagrams.values())
    history = decision_history(root, stored, source, current_keys, visible, approved)
    return {'module': module, 'snapshot': source, 'items': visible,
            'evidence': evidence_items(root, module), 'assets': asset_items(root), 'history': history}


def decision_history(root, stored, source, current_keys, visible, approved):
    """Project explicit decisions, not opened drafts or mutable review statuses."""
    by_id = {item['id']: item for item in visible}
    by_path = {item['path']: item for item in visible if item['view'] == 'diagrams'}
    result = []
    for row in stored:
        if row['kind'] in {'rebuild', 'document'}:
            continue
        events = row['events']
        decisions = [i for i, event in enumerate(events)
                     if event['status'] in {'APPROVED', 'REJECTED'}]
        for j, index in enumerate(decisions):
            event = events[index]
            version = event.get('version_record')
            if not isinstance(version, str):
                continue
            following = events[index + 1:decisions[j + 1] if j + 1 < len(decisions) else len(events)]
            published = event['status'] == 'APPROVED' and any(
                e['status'] == 'APPLIED' and e['content_sha256'] == event['content_sha256']
                for e in following)
            status = 'APPLIED' if published else event['status']
            current = (j == len(decisions) - 1 and row['status'] == status and
                       row['id'] in current_keys and row['source_snapshot_sha256'] == source)
            active = by_id.get(row['id']) if current else None
            related = by_path.get(row['path'])
            if (current and status == 'REJECTED' and active is None and related and
                    (related.get('related_decision') or {}).get('id') == row['id']):
                active = related  # rejected replacement; show the retained diagram
            if published:
                # Publication changes the base fingerprint. Verify the live
                # bytes instead, and for diagrams require a current attestation.
                attestation = approved.get(row['path'])
                current = (j == len(decisions) - 1 and row['status'] == 'APPLIED' and
                           row['source_snapshot_sha256'] == source and
                           sha(optional(root, row['path'])) == event['content_sha256'] and
                           (not row['kind'].startswith('diagram') or
                            (attestation is not None and attestation.get('review_id') == row['id'])))
                active = by_path.get(row['path']) if current and row['kind'].startswith('diagram') else None
            result.append({k: row[k] for k in ('id','kind','title','path','source_snapshot_sha256')} | {
                'version': Path(version).stem, 'status': status, 'updated': event['time'],
                'display_status': ('APPROVAL_REGISTERED' if published and row['kind'].startswith('diagram')
                                   and row['base_sha256'] == event['content_sha256'] else status),
                'reason': event['reason'], 'current': current,
                'current_status': active.get('display_status', active['status']) if active else (status if current else None),
                'active_view': active['view'] if active else None,
                'active_id': active['id'] if active else None,
                'can_resume': current and status == 'REJECTED', 'view': 'history'})
    return sorted(result, key=lambda item: item['updated'], reverse=True)


def open_history(root, module, key, version):
    """Read the exact immutable-by-convention approved/rejected version."""
    if not isinstance(version, str) or not re.fullmatch(r'[a-f0-9]{64}', version):
        raise ValueError('Invalid decision version')
    row = load(root, key)
    if row['module'] != module:
        raise ValueError('Wrong module')
    item = next((i for i in inventory(root, module)['history']
                 if i['id'] == key and i['version'] == version), None)
    if item is None:
        raise ValueError('Unknown decision')
    path = f'{STORE}/versions/{key}/{version}.json'
    saved = json_read(root, path)
    event = next((e for e in row['events'] if e.get('version_record') == path), None)
    if (not saved or event is None or saved.get('path') != row['path'] or
            saved.get('source_snapshot_sha256') != row['source_snapshot_sha256'] or
            saved.get('status') != event['status'] or saved.get('reason') != event['reason'] or
            sha(saved['content'].encode()) != event['content_sha256']):
        raise ValueError('Stored decision version is inconsistent')
    return {**item, 'content': saved['content'], 'purpose': saved.get('purpose'),
            'subject': saved.get('subject'), 'original': row['original']}


def open_item(root, module, key):
    path = record_path(key)
    existing = json_read(root, path)
    if existing:
        existing = load(root, key)
        if existing['module'] != module:
            raise ValueError('Wrong module')
        if existing['kind'] == 'diagram' and existing['source_snapshot_sha256'] == snapshot(root, module):
            previous = next((r for r in reviewed_diagrams(root, module, existing['source_snapshot_sha256'])
                             if r['path'] == existing['path']), None)
            if (previous and not existing['events'] and existing['content'] == existing['original'] and
                    sha(optional(root, existing['path'])) == existing['base_sha256']):
                existing.update(status='APPLIED', reason=previous['reason'], purpose=previous['purpose'],
                                subject=previous['subject'], approved_sha256=previous['sha256'])
                return save(root, existing)
            if not previous and existing['status'] == 'APPLIED' and sha(optional(root, existing['path'])) == existing['base_sha256']:
                existing.update(approved_sha256=None, rendered_sha256=None, findings=[])
                update(root, existing, 'PENDING')
                return audit(root, key)
        return existing
    source = snapshot(root, module)
    for spec in specs(root, module):
        ident, base, proposal = fingerprint(root, spec, source)
        if ident != key:
            continue
        if spec.get('catalog_snapshot') not in (None, source):
            raise ValueError('Stale catalog; run the offline Harness first')
        content = candidate(root, spec['path'], base, proposal) if proposal else text(base)
        previous = next((r for r in reviewed_diagrams(root, module, source) if r['path'] == spec['path']), {})
        row = {**spec, 'id': key, 'source_snapshot_sha256': source, 'base_sha256': sha(base),
               'proposal_sha256': sha(proposal), 'original': text(base), 'proposed': content,
               'content': content, 'status': 'PENDING', 'updated': now(), 'reason': '',
               'purpose': spec.get('purpose') or previous.get('purpose', ''),
               'subject': spec.get('subject') or previous.get('subject'), 'events': [], 'findings': []}
        if spec['kind'] == 'diagram' and previous:
            # Viewing a valid published diagram is not a new pending proposal.
            row.update(status='APPLIED', reason=previous['reason'],
                       approved_sha256=previous['sha256'])
            return save(root, row)
        save(root, row)
        return audit(root, key)
    raise ValueError('Proposal changed; refresh the inbox')


def fresh(root, row):
    if snapshot(root, row['module']) != row['source_snapshot_sha256']:
        raise ValueError('Source snapshot changed; open a fresh review')
    if sha(optional(root, row['path'])) != row['base_sha256']:
        raise ValueError('Target changed; open a fresh review')
    if row.get('patch') and sha(optional(root, row['patch'])) != row['proposal_sha256']:
        raise ValueError('Proposal was regenerated; open a fresh review')


def update(root, row, status, reason=''):
    row['status'], row['reason'], row['updated'] = status, reason, now()
    event = {'status': status, 'reason': reason, 'time': row['updated'],
             'content_sha256': digest(row['content'].encode())}
    if status in {'APPROVED', 'REJECTED'}:
        version = digest(json.dumps(event, sort_keys=True).encode())
        path = f'{STORE}/versions/{row["id"]}/{version}.json'
        write(root, path, {**event, 'path': row['path'], 'content': row['content'],
                           'source_snapshot_sha256': row['source_snapshot_sha256'],
                           'purpose': row.get('purpose'), 'subject': row.get('subject')})
        event['version_record'] = path
    row['events'].append(event)
    saved = save(root, row)
    if status in {'APPROVED', 'REJECTED', 'APPLIED', 'EDITED', 'PENDING'}:
        write_feedback(root, row['module'])
    return saved


def write_feedback(root, module):
    """Author feedback for the next doc-writer run, not factual source evidence."""
    source = snapshot(root, module)
    rows = []
    directory = safe_file(root, f'{STORE}/records')
    for file in directory.glob('*.json'):
        row = load(root, file.stem)
        if row['module'] != module or row['source_snapshot_sha256'] != source:
            continue
        for event in row['events'][-1:]:
            if event['status'] in {'APPROVED', 'REJECTED', 'APPLIED'}:
                rows.append({'path': row['path'], 'kind': row['kind'],
                             'status': event['status'], 'reason': event['reason'],
                             'content_sha256': event['content_sha256'],
                             'reviewed_at': event['time']})
    rows.sort(key=lambda item: item['reviewed_at'], reverse=True)
    write(root, f'{STORE}/feedback/{module}.json', {
        'schema_version': 1, 'module': module, 'source_snapshot_sha256': source,
        'feedback': rows[:30], 'limitation': 'Author decisions guide iteration; not source facts.'})


def edit(root, key, content, purpose, subject):
    row = load(root, key)
    fresh(root, row)
    if row['status'] == 'APPLIED':
        raise ValueError('Open the current file as a new review')
    if not isinstance(content, str) or not content.strip() or len(content.encode()) > MAX_CONTENT:
        raise ValueError('Empty or oversized editor content')
    if not isinstance(purpose, str) or len(purpose) > 500:
        raise ValueError('Purpose must be at most 500 characters')
    if subject == 'initialization_composite' and row['module'] != 'parser':
        raise ValueError('Composite subject is specific to parser')
    if subject is not None and subject not in SUBJECTS:
        raise ValueError('Unknown generator subject')
    if row['kind'] == 'diagram_patch' and subject != row.get('subject'):
        raise ValueError('Cannot change the subject of a generated diagram proposal')
    rendered = row.get('rendered_sha256') if content == row['content'] else None
    row.update(content=content, purpose=purpose.strip(), subject=subject, findings=[], rendered_sha256=rendered)
    return update(root, row, 'EDITED')


def audit(root, key):
    row = load(root, key)
    fresh(root, row)
    if row['status'] == 'APPLIED':
        raise ValueError('Review already published')
    patch = _unified_patch(Path(row['path']), row['original'], row['content'])
    if patch:
        git(root, 'apply', '--check', '--whitespace=error', '-', data=patch.encode())
    if row['kind'].startswith('diagram'):
        findings = []
        if row.get('rendered_sha256') != digest(row['content'].encode()):
            findings.append({'severity': 'REVIEW', 'code': 'render_pending', 'detail': 'Check Mermaid rendering before approving'})
    else:
        findings = inspect_document(root, row['content'], row['module'])
        lost = sorted(set(HEADING.findall(row['original'] or '')) - set(HEADING.findall(row['content'])))
        if lost:
            findings.append({'severity': 'REVIEW', 'code': 'possibly_lost_sections',
                             'detail': 'Sections absent from the candidate: ' + ', '.join(lost)})
    row['findings'] = findings
    if row['status'] in {'PENDING', 'EDITED', 'BLOCKED', 'REVIEW_REQUIRED'}:
        row['status'] = 'BLOCKED' if any(f['severity'] == 'BLOCKER' for f in findings) else 'REVIEW_REQUIRED'
    return save(root, row)


def decide(root, key, decision, reason, attest=False):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
        raise ValueError('Provide a review reason (1–1000 characters)')
    row = load(root, key)
    if row['status'] == 'APPLIED':
        raise ValueError('Review already published')
    if decision == 'REJECTED':
        return update(root, row, decision, reason.strip())
    if decision != 'APPROVED' or attest is not True:
        raise ValueError('Explicit author attestation required')
    row = audit(root, key)
    if any(f['severity'] == 'BLOCKER' for f in row['findings']):
        raise ValueError('Correct structural blockers before approval')
    if row['kind'].startswith('diagram'):
        if not row['purpose'].strip():
            raise ValueError('Describe the architectural purpose')
        if row.get('rendered_sha256') != digest(row['content'].encode()):
            raise ValueError('Render this exact diagram before approval')
        if row.get('subject'):
            previous = approved_subject(root, row['module'], row['subject'], row['source_snapshot_sha256'])
            if previous and previous['path'] != row['path']:
                raise ValueError('Another reviewed diagram already satisfies this subject')
    row['approved_sha256'] = digest(row['content'].encode())
    return update(root, row, decision, reason.strip())


def reopen(root, key):
    """Resume a rejected review or re-review an unchanged published file."""
    row = load(root, key)
    if not (row['status'] == 'REJECTED' or
            (row['status'] == 'APPLIED' and row['kind'] in {'diagram', 'document'})):
        raise ValueError('Open the current file from the inbox instead')
    fresh(root, row)
    # When publication did not change the original bytes, the inbox fingerprint
    # stays the same. Explicitly start a new decision cycle on that item.
    row['approved_sha256'] = None
    row['rendered_sha256'] = None
    row['findings'] = []
    update(root, row, 'PENDING')
    return audit(root, key)


def publish(root, key):
    row = load(root, key)
    fresh(root, row)
    if row['status'] != 'APPROVED' or row.get('approved_sha256') != digest(row['content'].encode()):
        raise ValueError('Approve the exact current content first')
    row = audit(root, key)
    if any(f['severity'] == 'BLOCKER' for f in row['findings']):
        raise ValueError('Current structural audit is blocked')
    attestation = None
    location: str | None = None
    if row['kind'].startswith('diagram'):
        if row.get('rendered_sha256') != row['approved_sha256']:
            raise ValueError('Render this diagram first')
        if row.get('subject'):
            other = approved_subject(root, row['module'], row['subject'], row['source_snapshot_sha256'])
            if other and other['path'] != row['path']:
                raise ValueError('Another approved diagram already satisfies this subject')
        location = review_path(row['module'], row['path'])
        safe_file(root, location)
        attestation = dict(schema_version=1, module=row['module'], path=row['path'],
                           sha256=row['approved_sha256'], source_snapshot_sha256=row['source_snapshot_sha256'],
                           purpose=row['purpose'], subject=row.get('subject'), decision='APPROVED',
                           reason=row['reason'], reviewed_at=row['updated'], review_id=row['id'])
        scope = scope_evidence(root, row['module'], row['path'], row['approved_sha256'])
        if scope is not None:
            attestation.update(schema_version=2, evidence_scope=scope)
    patch = _unified_patch(Path(row['path']), row['original'], row['content'])
    if patch:
        git(root, 'apply', '--check', '--whitespace=error', '-', data=patch.encode())
        git(root, 'apply', '--whitespace=error', '-', data=patch.encode())
    if sha(optional(root, row['path'])) != row['approved_sha256']:
        raise ValueError('Published file differs from approved bytes')
    if attestation is not None and location is not None:
        write(root, location, attestation)
    return update(root, row, 'APPLIED', row['reason'])


def register_approval(root, key, reason, attest=False):
    """Approve an unchanged existing Mermaid and write only its attestation."""
    row = load(root, key)
    fresh(root, row)
    if not row['kind'].startswith('diagram') or row['original'] is None or row['original'] != row['content']:
        raise ValueError('Only an unchanged existing diagram can register approval; approve and publish changes instead')
    decide(root, key, 'APPROVED', reason, attest)
    # publish() verifies the same approved bytes and produces no content patch
    # when original == content. Existing legacy two-step approvals still work.
    return publish(root, key)


# These are generated workspace paths, not source or document content.
RESET_PATHS = (
    STORE, 'output/evidence/modules', 'output/requests', 'output/diagram_catalogs',
    'output/document_drafts', 'output/document_audits', 'output/source_first_harness',
    'output/proposed_patches', 'output/agent_sessions',
    'output/document_evidence', 'output/document_proposals',
    'output/documentation_evidence.json', 'output/architecture_inventory.json',
)


def reset_workspace(root, confirmation, include_published=False):
    """Archive generated state. Never delete a diagram, source, or document."""
    if confirmation != 'RESET' or type(include_published) is not bool:
        raise ValueError('Explicit RESET confirmation required')
    paths = RESET_PATHS + (('doc/diagram_reviews',) if include_published else ())
    root = root.resolve()
    sources = []
    for path in paths:
        target = safe_file(root, path)
        if target.exists():
            expected_file = path.endswith('.json')
            if (expected_file and not target.is_file()) or (not expected_file and not target.is_dir()):
                raise ValueError('Unexpected reset target type: ' + path)
            sources.append((path, target))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:12]
    archive = f'output/review_archives/{stamp}'
    folder = safe_file(root, archive)
    folder.mkdir(parents=True, exist_ok=False)
    moved = []
    try:
        for path, target in sources:
            dest = safe_file(root, f'{archive}/{path}')
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, dest)
            moved.append((path, target, dest))
        result = {'archive': archive, 'archived': [p for p, _, _ in moved],
                  'published_approvals_archived': include_published,
                  'created_at': now()}
        write(root, f'{archive}/reset.json', result)
    except (OSError, ValueError) as exc:
        failed = []
        for path, target, dest in reversed(moved):
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(dest, target)
            except OSError:
                failed.append(path)
        raise ValueError(f'Reset failed: {exc}; archive: {archive}; rollback failures: {failed}') from exc
    return result
