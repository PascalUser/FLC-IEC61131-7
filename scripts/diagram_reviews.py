#!/usr/bin/env python3
"""Author attestations, separate from deterministic generator equivalence."""
from __future__ import annotations

import hashlib
import importlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from document_proposal_audit import safe_file
    from diagram_scope import scope_evidence
else:
    _proposal_audit = importlib.import_module(f"{__package__}.document_proposal_audit")
    safe_file = _proposal_audit.safe_file
    scope_evidence = importlib.import_module(f"{__package__}.diagram_scope").scope_evidence

NAME = re.compile(r'[A-Za-z0-9_-]+\.mmd\Z')
IDENTIFIER = re.compile(r'[a-z][a-z0-9_]*\Z')
HASH = re.compile(r'[a-f0-9]{64}\Z')
PUBLISHED = {'PUBLISHED_MATCH', 'PUBLISHED_REVIEWED'}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def review_path(module: str, diagram: str) -> str:
    name = Path(diagram).name
    if (not IDENTIFIER.fullmatch(module) or not NAME.fullmatch(name)
            or diagram != 'doc/diagrams/' + name):
        raise ValueError('Invalid diagram review identity')
    return f'doc/diagram_reviews/{module}/{name}.json'


def reviewed_diagrams(root: Path, module: str, snapshot: str) -> list[dict]:
    """Return attestations valid for these exact diagram and source bytes only."""
    if not IDENTIFIER.fullmatch(module) or not HASH.fullmatch(snapshot):
        raise ValueError('Invalid review scope')
    directory = safe_file(root, f'doc/diagram_reviews/{module}')
    result = []
    for file in sorted(directory.glob('*.mmd.json')):
        rel = file.relative_to(root).as_posix()
        try:
            row = json.loads(safe_file(root, rel).read_text(encoding='utf-8'))
            path = row['path']
            if (row['schema_version'] not in (1, 2) or row['module'] != module
                    or row['decision'] != 'APPROVED' or not HASH.fullmatch(row['source_snapshot_sha256'])
                    or review_path(module, path) != rel
                    or not isinstance(row['purpose'], str) or not row['purpose'].strip()
                    or not isinstance(row['reason'], str) or not row['reason'].strip()
                    or (row['subject'] is not None and not IDENTIFIER.fullmatch(row['subject']))):
                continue
            if digest(safe_file(root, path).read_bytes()) != row['sha256']:
                continue
            if row['schema_version'] == 1:
                if row['source_snapshot_sha256'] != snapshot:
                    continue
            else:
                scope = scope_evidence(root, module, path, row['sha256'])
                if scope is None or scope != row.get('evidence_scope'):
                    continue
            result.append({**row, 'status': 'PUBLISHED_REVIEWED', 'review_record': rel})
        except (ValueError, OSError, KeyError, TypeError):
            # Stale or invalid records never grant permission to reuse evidence.
            continue
    return result


def approved_subject(root: Path, module: str, subject: str, snapshot: str) -> dict | None:
    matches = [row for row in reviewed_diagrams(root, module, snapshot) if row['subject'] == subject]
    if len(matches) > 1:
        raise ValueError('Multiple author-approved diagrams for ' + subject + '; resolve the ambiguity')
    return matches[0] if matches else None


def review_index(root: Path) -> tuple[set[str], dict[str, dict]]:
    """Protect previously reviewed files, even after their approval goes stale.

    Returns (protected paths, currently valid author attestations). A stale
    approval is not a reason to overwrite the author's diagram.
    """
    root = root.resolve()
    directory = safe_file(root, 'doc/diagram_reviews')
    protected, active = set(), {}
    if not directory.is_dir():
        return protected, active
    if TYPE_CHECKING or not __package__:
        from extract_module_evidence import build_module_evidence
    else:
        _extract_evidence = importlib.import_module(f"{__package__}.extract_module_evidence")
        build_module_evidence = _extract_evidence.build_module_evidence
    for sub in sorted(directory.iterdir()):
        if not IDENTIFIER.fullmatch(sub.name):
            continue
        folder = safe_file(root, f'doc/diagram_reviews/{sub.name}')
        if not folder.is_dir():
            continue
        records = [f for f in folder.glob('*.mmd.json') if NAME.fullmatch(f.name.removesuffix('.json'))]
        protected.update('doc/diagrams/' + f.name.removesuffix('.json') for f in records)
        if not records:
            continue
        try:
            snapshot = build_module_evidence(root, sub.name)['snapshot']['sha256']
            active.update((row['path'], row) for row in reviewed_diagrams(root, sub.name, snapshot))
        except (ValueError, OSError, KeyError, TypeError):
            # Preserve the files, but do not certify their current validity.
            continue
    return protected, active
