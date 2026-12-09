#!/usr/bin/env python3
"""Read-only structural review of a module proposal, not semantic approval."""
from __future__ import annotations

import hashlib
import importlib
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from evidence_requests import _write_json
    from documentation_style import validate_document_style
    from extract_architecture import scan_source
else:
    _evidence_req = importlib.import_module(f"{__package__}.evidence_requests")
    _extract_arch = importlib.import_module(f"{__package__}.extract_architecture")
    _doc_style = importlib.import_module(f"{__package__}.documentation_style")
    validate_document_style = _doc_style.validate_document_style
    _write_json = getattr(_evidence_req, "_write_json")
    scan_source = _extract_arch.scan_source

MODULE = re.compile(r"[a-z][a-z0-9_]*\Z")
INLINE_MERMAID = re.compile(r"(?im)^\s*(?:>\s*)?(?:`{3,}|~{3,})\s*(?:\{\s*\.?)?mermaid\b")
DIAGRAM_REF = re.compile(r"(?<![\w/])(?:\.\./|doc/)?diagrams/([\w.-]+\.mmd)\b")
SOURCE_REF = re.compile(r"(?<![\w/])src/(?:main|test)/java/[A-Za-z0-9_.$/-]+")
# Restrict dotted-reference checks to compiler module prefixes; no inference
# about arbitrary prose, member names, or external Java dependencies.
PACKAGE_TOKEN = re.compile(
    r"(?<![\w./])(?:compiler\.)?(?:parser|lexer|ast|generator|repository|utils)(?:\.[A-Za-z_$][\w$]*)+\b"
)


def safe_file(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or '..' in path.parts or not path.parts:
        raise ValueError('Unsafe path: ' + relative)
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Unsafe symlink: ' + relative)
    if not current.resolve().is_relative_to(root.resolve()):
        raise ValueError('Path escapes repository: ' + relative)
    return current


def candidate_document(root: Path, module: str, patch: str | None) -> str:
    """Apply only the requested module diff, in an isolated temporary Git repo."""
    if not MODULE.fullmatch(module):
        raise ValueError('Invalid module')
    relative = 'doc/modules/' + module + '.md'
    original = safe_file(root, relative)
    if patch is None:
        return original.read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='harness-doc-review-') as temp:
        base = Path(temp)

        def git(*args: str, data: bytes | None = None) -> bytes:
            result = subprocess.run(
                ['git', *args], cwd=base, input=data,
                capture_output=True, timeout=30, check=False,
            )
            if result.returncode:
                raise ValueError('Isolated Git check failed: ' + result.stderr.decode(errors='replace')[:300])
            return result.stdout

        git('init', '-q')
        payload = patch.encode('utf-8')
        stats = git('apply', '--numstat', '-z', '-', data=payload)
        entries = stats.rstrip(b'\0').split(b'\0')
        if len(entries) != 1 or entries[0].split(b'\t', 2)[-1] != relative.encode():
            raise ValueError('Documentation proposal must change only ' + relative)
        target = base / relative
        target.parent.mkdir(parents=True)
        if original.is_file():
            target.write_bytes(original.read_bytes())
        git('apply', '--check', '--whitespace=error', '-', data=payload)
        git('apply', '--whitespace=error', '-', data=payload)
        if target.is_symlink() or not target.is_file():
            raise ValueError('Module candidate must be a regular Markdown file')
        return target.read_text(encoding='utf-8')


def inspect_document(root: Path, content: str, module: str | None = None) -> list[dict[str, str]]:
    root = root.resolve()
    findings: list[dict[str, str]] = []

    def add(code: str, detail: str, severity: str = 'BLOCKER') -> None:
        item = {'code': code, 'severity': severity, 'detail': detail}
        if item not in findings:
            findings.append(item)

    records = scan_source(root, Path('src/main/java'), 'production')
    packages: set[str] = {r['package'] for r in records}
    aliases: set[str] = packages | {p.removeprefix('compiler.') for p in packages}
    types: set[str] = {t['qualified_name'].removeprefix('compiler.') for r in records for t in r['types']}

    for issue in validate_document_style(Path('doc/modules') / ((module or 'candidate') + '.md'), content):
        add('text_diagram', issue.strip())
    for match in INLINE_MERMAID.finditer(content):
        add('inline_mermaid', 'Line %d: reference an external diagram instead' % (content.count('\n', 0, match.start()) + 1))

    for line_no, line in enumerate(content.splitlines(), 1):
        for ref in SOURCE_REF.findall(line):
            if not safe_file(root, ref.rstrip('/')).exists():
                add('missing_source_path', f'Line {line_no}: {ref}')
        # Package-directory table rows: check both the actual directory and label.
        cells = [cell.strip().strip('`') for cell in line.strip().strip('|').split('|')]
        if line.lstrip().startswith('|') and len(cells) >= 2:
            label, directory = cells[:2]
            if directory.startswith('src/main/java/compiler/') and directory.endswith('/'):
                declared = directory.removeprefix('src/main/java/').rstrip('/').replace('/', '.')
                if re.fullmatch(r'[\w.]+', label) and declared in packages:
                    expected = declared.removeprefix('compiler.')
                    if label != expected:
                        add('package_label_mismatch', f'Line {line_no}: {label} != {expected}')
        for token in PACKAGE_TOKEN.findall(line):
            parts = token.removeprefix('compiler.').split('.')
            # Lowercase segments preceding the first type name denote a package.
            package: list[str] = []
            for part in parts:
                if not part[0].islower():
                    break
                package.append(part)
            name = '.'.join(package)
            has_type = bool(package) and len(package) < len(parts)
            if has_type or parts[0] == 'utils':
                if name not in aliases and not any(p.startswith(name + '.') for p in aliases):
                    add('obsolete_package', f'Line {line_no}: {token}')
                elif has_type and name in aliases:
                    qualified = '.'.join(parts[:len(package) + 1])
                    if qualified not in types:
                        add('missing_java_type', f'Line {line_no}: {qualified}')
        if re.search(r'(?<![\w.])utils_[A-Za-z]\w*', line) and 'utils' not in aliases:
            add('obsolete_diagram_identifier', f'Line {line_no}: old utils identifier')

    approved: set[str] = set()
    if module and DIAGRAM_REF.search(content) and safe_file(root, f'doc/diagram_reviews/{module}').is_dir():
        # Keep these imports lazy: diagram_reviews itself imports safe_file.
        if TYPE_CHECKING or not __package__:
            from diagram_reviews import reviewed_diagrams
            from extract_module_evidence import build_module_evidence
        else:
            _diagram_rev = importlib.import_module(f"{__package__}.diagram_reviews")
            _extract_ev = importlib.import_module(f"{__package__}.extract_module_evidence")
            reviewed_diagrams = _diagram_rev.reviewed_diagrams
            build_module_evidence = _extract_ev.build_module_evidence

        snapshot = build_module_evidence(root, module)['snapshot']['sha256']
        approved = {row['path'] for row in reviewed_diagrams(root, module, snapshot)}

    for name in sorted(set(DIAGRAM_REF.findall(content))):
        file = safe_file(root, 'doc/diagrams/' + name)
        if not file.is_file():
            add('missing_diagram', name)
        elif 'doc/diagrams/' + name not in approved:
            add('diagram_semantic_review', name + ' exists; confirm its architectural claims and provenance', 'REVIEW')
    return findings


def write_agent_audit(root: Path, module: str, patch: str | None) -> dict[str, Any]:
    root = root.resolve()
    if not MODULE.fullmatch(module):
        raise ValueError('Invalid module')
    try:
        content = candidate_document(root, module, patch)
        findings = inspect_document(root, content, module)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        findings = [{'code': 'candidate_unavailable', 'severity': 'BLOCKER', 'detail': str(exc)}]
    # A structurally valid candidate still requires the author's review.
    status = 'BLOCKED' if any(f['severity'] == 'BLOCKER' for f in findings) else 'REVIEW_REQUIRED'
    report: dict[str, Any] = {
        'schema_version': 1,
        'module': module,
        'status': status,
        'patch_sha256': hashlib.sha256(patch.encode()).hexdigest() if patch is not None else None,
        'findings': findings,
        'limitations': ['Structural checks only; design claims and coverage require human review.'],
        'auto_applied': False,
    }
    _write_json(root, Path('output/document_audits') / (module + '.agent.json'), report)
    return report