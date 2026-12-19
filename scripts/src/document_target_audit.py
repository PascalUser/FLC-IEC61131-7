#!/usr/bin/env python3
"""Independent structural audit of proposals for registered Markdown targets.

This is not publication authorization. Legacy module audits keep their existing
module-specific checks, schema and paths. No source document is changed here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.src.audit_documentation_evidence import SOURCE_REF, _normalize_reference  # noqa: E402
from scripts.src.document_evidence import (  # noqa: E402
    _read, _safe_path, materialize_target_patch, require_current_evidence, step_token, thesis_evidence_gaps,
)
from scripts.src.document_targets import DOCUMENT_TARGETS, DocumentTarget, get_document_target  # noqa: E402
from scripts.src.documentation_style import style_findings  # noqa: E402
from scripts.src.execution_state import atomic_write_json  # noqa: E402
from scripts.src.workspace_lock import workspace_lock  # noqa: E402

INLINE_MERMAID = re.compile(r'(?im)^\s*(?:>\s*)?(?:`{3,}|~{3,})\s*(?:\{\s*\.?)?mermaid\b')
# Literal Markdown link destinations only (no external URL or reference-link inference).
DIAGRAM_LINK = re.compile(r']\(\s*<?([^\s<>?#()]+\.mmd)(?:#[^\s<>)]*)?>?\s*\)')
HARNESS_REF = re.compile(
    r'(?<!`)`((?:scripts/|config/|\.opencode/agents/|\.opencode/plugins/flc-quota-guard/)'
    r'[A-Za-z0-9_./-]+\.(?:py|sh|json|md|mjs|ts|yml|yaml))`(?!`)'
)


def audit_path(target: DocumentTarget) -> Path:
    return Path('output/document_audits/targets') / f'{target.target_id}.json'


def proposal_path(target: DocumentTarget) -> Path:
    return Path('output/proposed_patches') / f'document_update_{step_token(target)}.patch'


def _check_target(target: DocumentTarget) -> None:
    if target != get_document_target(target.target_id) or target.agent is None:
        raise ValueError('Document target is not eligible for agent proposals')


def _diagram_path(root: Path, target: DocumentTarget, ref: str) -> Path:
    # Walk components before normalizing '..' so a symlink cannot disappear
    # from the path checked by the audit.
    link = Path(ref)
    if link.is_absolute():
        raise ValueError('Absolute diagram link')
    parts = list(target.path.parent.parts)
    for part in link.parts:
        if part == '..':
            if not parts:
                raise ValueError('Diagram link escapes repository')
            parts.pop()
        else:
            parts.append(part)
            _safe_path(root, Path(*parts))
    return _safe_path(root, Path(*parts))


def inspect_target_document(root: Path, target: DocumentTarget, content: str) -> list[dict]:
    """Check the actual candidate path, with conservative literal-reference rules."""
    if target != get_document_target(target.target_id):
        raise ValueError('Unregistered document target')
    findings = []

    def add(line_no: int, code: str, detail: str, severity: str = 'BLOCKER') -> None:
        item = dict(line=line_no, code=code, detail=detail, severity=severity)
        if item not in findings:
            findings.append(item)

    if target.category == 'thesis':
        for gap in thesis_evidence_gaps(content):
            add(gap['line'], 'thesis_placeholder', gap['detail'], 'REVIEW')
    for number, category, message in style_findings(target.path, content):
        add(number, category, message)
    for match in INLINE_MERMAID.finditer(content):
        add(content.count('\n', 0, match.start()) + 1, 'inline_mermaid',
            'Reference an external Mermaid diagram instead')
    for number, line in enumerate(content.splitlines(), 1):
        refs = [_normalize_reference(m.group(0)) for m in SOURCE_REF.finditer(line)]
        if target.evidence_profile in {'repository', 'harness', 'thesis'}:
            refs.extend(HARNESS_REF.findall(line))
        for ref in refs:
            if any(marker in ref for marker in ('*', '{', '}', '...')):
                continue
            try:
                path = _safe_path(root, Path(ref))
                if not (path.is_file() or path.is_dir()):
                    add(number, 'missing_source_path', ref)
            except ValueError:
                add(number, 'unsafe_source_path', ref)
        for match in DIAGRAM_LINK.finditer(line):
            ref = match.group(1)
            if re.match(r'^[A-Za-z][A-Za-z0-9+.-]*:', ref) or ref.startswith('//'):
                continue
            # Resolve Markdown links relative to the document, not cwd. A link
            # may not leave the repository, even if that external path exists.
            try:
                path = _diagram_path(root, target, ref)
                if not path.is_file():
                    add(number, 'missing_diagram', ref)
                else:
                    add(number, 'diagram_semantic_review', ref, 'REVIEW')
            except ValueError:
                add(number, 'unsafe_diagram_path', ref)
    return sorted(findings, key=lambda f: (f['line'], f['code'], f['detail'], f['severity']))


def audit_target_proposal(root: Path, target: DocumentTarget, patch: str,
                          *, expected_evidence: dict | None = None) -> dict:
    """Recompute evidence and inspect isolated candidate bytes, never apply to root.

    Unsafe or stale proposals raise; structurally invalid Markdown yields a
    BLOCKED report. Every successful structural audit still requires review.
    """
    _check_target(target)
    root = root.resolve()
    evidence = require_current_evidence(root, target)
    if expected_evidence is not None and evidence != expected_evidence:
        raise ValueError('Document evidence changed before audit')
    content = materialize_target_patch(root, target, patch)
    findings = inspect_target_document(root, target, content)
    if target.category == 'thesis':
        known = [f['detail'] for f in evidence['findings'] if f['category'] == 'evidence-gap']
        for item in findings:
            if item['code'] == 'thesis_placeholder':
                if item['detail'] in known:
                    known.remove(item['detail'])
                else:
                    item['severity'] = 'BLOCKER'
    if require_current_evidence(root, target) != evidence:
        raise ValueError('Document evidence changed during audit')
    return {
        'schema_version': 1,
        'target_id': target.target_id,
        'target_path': target.path.as_posix(),
        'category': target.category,
        'evidence_profile': target.evidence_profile,
        'base_sha256': evidence['base_sha256'],
        'source_snapshot_sha256': evidence['source_snapshot_sha256'],
        'patch_sha256': hashlib.sha256(patch.encode('utf-8')).hexdigest(),
        'candidate_sha256': hashlib.sha256(content.encode('utf-8')).hexdigest(),
        'status': 'BLOCKED' if any(f['severity'] == 'BLOCKER' for f in findings) else 'REVIEW_REQUIRED',
        'findings': findings,
        'auto_applied': False,
        'limitations': [
            'Structural checks only; factual claims, citations and completeness require human review.',
            'Literal Java paths, selected Harness file references and simple local Mermaid links only.',
            'Legacy module-specific Java type and diagram approval checks remain separate.',
        ],
    }


def write_target_audit(root: Path, target: DocumentTarget, report: dict) -> None:
    _check_target(target)
    if (report.get('target_id'), report.get('target_path')) != (target.target_id, target.path.as_posix()):
        raise ValueError('Audit target mismatch')
    atomic_write_json(_safe_path(root, audit_path(target)), report)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True, choices=tuple(DOCUMENT_TARGETS))
    parser.add_argument('--check', action='store_true', help='Compare stored audit without replacing it')
    args = parser.parse_args(argv)
    target = get_document_target(args.target)
    try:
        with workspace_lock(ROOT):
            _check_target(target)
            patch = _read(_safe_path(ROOT, proposal_path(target))).decode('utf-8')
            report = audit_target_proposal(ROOT, target, patch)
            if args.check:
                stored = _safe_path(ROOT, audit_path(target))
                if not stored.is_file() or json.loads(_read(stored)) != report:
                    raise ValueError('Missing or stale document proposal audit')
            else:
                write_target_audit(ROOT, target, report)
        print(f'Document proposal audit {target.target_id}: {report["status"]}')
        return 1 if report['status'] == 'BLOCKED' else 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Document proposal audit failed: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
