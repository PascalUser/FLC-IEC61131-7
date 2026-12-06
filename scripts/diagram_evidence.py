#!/usr/bin/env python3
"""Small, explicit source-backed diagram registry. No tracked writes."""
from __future__ import annotations

import hashlib
import importlib
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from extract_architecture import without_comments_and_literals
    from evidence_requests import _write_json, _safe_output_dir
    from document_proposal_audit import safe_file
    from diagram_reviews import PUBLISHED, approved_subject, reviewed_diagrams
else:
    _extract_arch = importlib.import_module(f"{__package__}.extract_architecture")
    _evidence_req = importlib.import_module(f"{__package__}.evidence_requests")
    _proposal_audit = importlib.import_module(f"{__package__}.document_proposal_audit")
    _diagram_rev = importlib.import_module(f"{__package__}.diagram_reviews")

    without_comments_and_literals = _extract_arch.without_comments_and_literals
    _write_json = getattr(_evidence_req, "_write_json")
    _safe_output_dir = getattr(_evidence_req, "_safe_output_dir")
    safe_file = _proposal_audit.safe_file
    PUBLISHED = _diagram_rev.PUBLISHED
    approved_subject = _diagram_rev.approved_subject
    reviewed_diagrams = _diagram_rev.reviewed_diagrams

SUBJECTS = {'package_imports', 'initialization_composite'}
BASE = 'src/main/java/compiler/parser/initializations/'
COMPOSITE_SOURCES = tuple(BASE + name + '.java' for name in (
    'Initialization', 'leafs/LeafInitialization', 'nodes/NodeInitialization',
    'nodes/StructInitialization', 'nodes/RepeatedInitialization'))


def package_imports(evidence: dict) -> str:
    """Nested package containers; explicit imports, not runtime call edges."""
    files = {f['path']: f for f in evidence['production_files']}
    pairs = {(files[e['source_path']]['package'], e['target_package'])
             for e in evidence['import_relations']}
    packages = {p['name'] for p in evidence['packages']} | {p for pair in pairs for p in pair}
    if any(not isinstance(p, str) or not re.fullmatch(r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*', p) for p in packages):
        raise ValueError('Unsafe package name')
    children = {}
    for pkg in sorted(packages):
        parts = pkg.split('.')
        for i in range(1, len(parts) + 1):
            parent, child = '.'.join(parts[:i - 1]), '.'.join(parts[:i])
            children.setdefault(parent, set()).add(child)
    nodes = {p: 'p' + str(i) for i, p in enumerate(sorted(packages))}
    groups = {p: 'g' + str(i) for i, p in enumerate(sorted({x for xs in children.values() for x in xs}))}
    lines = ['flowchart LR', '    %% Explicit Java import declarations; no runtime call claims.']

    def emit(current_parent: str, depth: int) -> None:
        pad = '    ' * depth
        for child_pkg in sorted(children.get(current_parent, ())):
            label = child_pkg.rsplit('.', 1)[-1]
            # The compiler root is a container, not a visible prefix on labels.
            if child_pkg == 'compiler' and child_pkg not in packages:
                emit(child_pkg, depth)
                continue
            if children.get(child_pkg):
                lines.append(f'{pad}subgraph {groups[child_pkg]}["{label}"]')
                if child_pkg in packages:
                    lines.append(f'{pad}    {nodes[child_pkg]}["{label}"]')
                emit(child_pkg, depth + 1)
                lines.append(pad + 'end')
            else:
                lines.append(f'{pad}{nodes[child_pkg]}["{label}"]')

    emit('', 1)
    # Fully qualified names in comments provide traceability, not display labels.
    for pkg, node in nodes.items():
        lines.append(f'    %% {node}: {pkg}')
    for left, right in sorted(pairs):
        lines.append(f'    {nodes[left]} --> {nodes[right]}')
    return '\n'.join(lines) + '\n'


def initialization_composite(root: Path, evidence: dict) -> str:
    """A narrow, fail-closed generator for the reviewed Parser Composite view."""
    if evidence.get('module') != 'parser':
        raise ValueError('initialization_composite is supported only for parser')
    inventory = {f['path']: f['sha256'] for f in evidence['production_files']}
    checks = (
        (r'\binterface\s+Initialization\b', r'\bfind\s*\(', r'\bcopy\s*\('),
        (r'\bclass\s+LeafInitialization\s+implements\s+Initialization\b',),
        (r'\bclass\s+NodeInitialization\s+implements\s+Initialization\b', r'\bput\s*\('),
        (r'\bclass\s+StructInitialization\s+extends\s+NodeInitialization\b',
         r'\bMap\s*<\s*String\s*,\s*Initialization\s*>\s+map\b', r'\bchild\s*\.\s*find\s*\('),
        (r'\bclass\s+RepeatedInitialization\s+extends\s+NodeInitialization\b',
         r'\bList\s*<\s*Interval\s*>\s+intervals\b', r'\bclass\s+Interval\b', r'\bInitialization\s+initialization\s*;',
         r'\binterval\s*\.\s*initialization\s*\.\s*find\s*\('),
    )
    for path, patterns in zip(COMPOSITE_SOURCES, checks):
        data = safe_file(root, path).read_bytes()
        if inventory.get(path) != hashlib.sha256(data).hexdigest():
            raise ValueError('Composite source missing or stale: ' + path)
        clean = without_comments_and_literals(data.decode('utf-8'))
        if not all(re.search(pattern, clean) for pattern in patterns):
            raise ValueError('Composite relationship not verified: ' + path)
    return '''classDiagram
    class Initialization {
        <<interface>>
        +find(path)
        +copy()
    }
    class LeafInitialization {
        <<abstract>>
    }
    class NodeInitialization {
        <<abstract>>
        +put(path, initialization)
    }
    class StructInitialization
    class RepeatedInitialization
    class Interval
    Initialization <|.. LeafInitialization
    Initialization <|.. NodeInitialization
    NodeInitialization <|-- StructInitialization
    NodeInitialization <|-- RepeatedInitialization
    StructInitialization --> Initialization : map values
    RepeatedInitialization --> Interval : intervals
    Interval --> Initialization : initialization
'''


def render_subject(root: Path, evidence: dict, subject: str) -> str:
    if subject == 'package_imports':
        return package_imports(evidence)
    if subject == 'initialization_composite':
        return initialization_composite(root, evidence)
    raise ValueError('Unsupported diagram subject: ' + subject)


def publication_path(module: str, subject: str) -> str:
    if not re.fullmatch(r'[a-z][a-z0-9_]*', module) or subject not in SUBJECTS:
        raise ValueError('Invalid diagram identity')
    return f'doc/diagrams/{module}_evidence_{subject}.mmd'


def publication(root: Path, module: str, subject: str, content: str,
                snapshot: str | None = None) -> dict:
    # An explicit, current author attestation may satisfy the same purpose
    # without pretending that the reviewed diagram equals generated bytes.
    if snapshot is not None:
        reviewed = approved_subject(root, module, subject, snapshot)
        if reviewed is not None:
            return reviewed
    relative = publication_path(module, subject)
    file = safe_file(root, relative)
    expected = content.encode('utf-8')
    matches = file.is_file() and file.read_bytes() == expected
    if not matches:
        directory = safe_file(root, 'doc/diagrams')
        for candidate in sorted(directory.glob('*.mmd')):
            candidate_rel = candidate.relative_to(root).as_posix()
            if safe_file(root, candidate_rel).read_bytes() == expected:
                relative, matches = candidate_rel, True
                break
    return {'path': relative, 'status': 'PUBLISHED_MATCH' if matches else 'PENDING_PUBLICATION',
            'sha256': hashlib.sha256(content.encode()).hexdigest()}


def write_catalog(root: Path, evidence: dict, fulfillments: list[dict]) -> dict:
    """Catalog existing diagrams and separately propose verified artifacts."""
    if TYPE_CHECKING or not __package__:
        from rebuild_module_documentation import _unified_patch
    else:
        _rebuild = importlib.import_module(f"{__package__}.rebuild_module_documentation")
        _unified_patch = getattr(_rebuild, "_unified_patch")

    module = evidence['module']
    directory = safe_file(root, 'doc/diagrams')
    entries = {}
    if directory.is_dir():
        for file in sorted(directory.glob('*.mmd')):
            relative = file.relative_to(root).as_posix()
            data = safe_file(root, relative).read_bytes()
            entries[relative] = {'path': relative, 'sha256': hashlib.sha256(data).hexdigest(),
                                 'status': 'EXISTING_REVIEW_REQUIRED'}
    for row in reviewed_diagrams(root, module, evidence['snapshot']['sha256']):
        entries[row['path']] = row
    for item in fulfillments:
        report = item['report']
        if report['type'] != 'DIAGRAM_REQUEST':
            continue
        subject = report['subject']
        content = render_subject(root, evidence, subject)
        pub = publication(root, module, subject, content, evidence['snapshot']['sha256'])
        relative = pub['path']
        record = {**pub, 'subject': subject, 'request_id': report['request_id'],
                  'purpose': item['request']['purpose'], 'artifact': report['visualization'],
                  'source_snapshot_sha256': evidence['snapshot']['sha256']}
        if pub['status'] == 'PUBLISHED_REVIEWED':
            record['generated_artifact'] = record.pop('artifact')
        if pub['status'] not in PUBLISHED:
            target = safe_file(root, relative)
            previous = target.read_text(encoding='utf-8') if target.is_file() else None
            patch = _unified_patch(Path(relative), previous, content)
            checked = subprocess.run(['git', 'apply', '--check', '--whitespace=error', '-'],
                                     cwd=root, input=patch, text=True, capture_output=True, timeout=30)
            if checked.returncode:
                raise ValueError('Diagram patch is not applicable: ' + checked.stderr[:300])
            out = Path('output/proposed_patches') / f'diagram_{module}_{subject}.patch'
            _safe_output_dir(root, out.parent)
            safe_file(root, out.as_posix()).write_text(patch, encoding='utf-8')
            record['proposed_patch'] = out.as_posix()
        entries[relative] = record
    supported = [{'subject': 'package_imports',
                  'purpose': 'Explicit imports with nested package containers; no runtime call claim'}]
    if module == 'parser':
        supported.append({'subject': 'initialization_composite',
                          'purpose': 'Structural extensibility and nested initialization lookup; no performance claim',
                          'required_source_files': list(COMPOSITE_SOURCES)})
    result = {'schema_version': 1, 'module': module, 'source_snapshot_sha256': evidence['snapshot']['sha256'],
              'supported_requests': supported,
              'diagrams': [entries[k] for k in sorted(entries)], 'auto_applied': False}
    _write_json(root, Path('output/diagram_catalogs') / (module + '.json'), result)
    return result
