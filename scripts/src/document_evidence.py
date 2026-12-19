#!/usr/bin/env python3
"""Build read-only, source-bound evidence for a registered Markdown target."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.src.audit_documentation_evidence import (  # noqa: E402
    SOURCE_REF, _normalize_reference, _reference_issue,
)
from scripts.src.document_targets import DOCUMENT_TARGETS, DocumentTarget, get_document_target  # noqa: E402
from scripts.src.documentation_style import style_findings  # noqa: E402
from scripts.src.execution_state import atomic_write_json  # noqa: E402
from scripts.src.metrics_evidence import (  # noqa: E402
    SHARED_COVERAGE_PATH, STATISTICS_PATH, coverage_bytes,
    read_validated_statistics,
)

TEXT_SUFFIXES = frozenset({'.md', '.java', '.y', '.flex', '.fcl', '.xml', '.py',
                           '.sh', '.json', '.yaml', '.yml', '.mmd', '.ts', '.mjs',
                           '.properties', '.txt', '.cpp', '.h', '.hpp', '.csv'})
BUILD_FILES = frozenset({'pom.xml', 'README.md'})
HARNESS_FILES = frozenset({'run_all_agents.py', 'opencode.json', 'Dockerfile',
                           'docker-compose.yml', 'requirements.txt', 'entrypoint.sh',
                           'scripts/src/review_ui.html', 'scripts/src/review_documents.html',
                           'scripts/src/review_presentation.css', 'scripts/src/review_presentation.js'})
MAX_FILE_BYTES = 16_000_000
METRICS_TARGETS = frozenset({
    'thesis-03-arquitectura-planificada-vs-implementada',
    'thesis-07-mantenibilidad',
    'thesis-08-testing',
    'thesis-04.4-simulacion',
    'thesis-10-resultados',
})


def resolve_targets(selection: str) -> list[DocumentTarget]:
    ids = [part.strip() for part in selection.split(',')]
    if any(not item for item in ids) or len(set(ids)) != len(ids):
        raise ValueError('Document selection requires distinct, nonempty target IDs')
    return [get_document_target(item) for item in ids]


def step_token(target: DocumentTarget) -> str:
    """Session-store-compatible step token, distinct for every registered ID."""
    return target.target_id.replace('-', '_').replace('.', '_')


if len({step_token(t) for t in DOCUMENT_TARGETS.values()}) != len(DOCUMENT_TARGETS):
    raise ValueError('Colliding document step tokens')


def _safe_path(root: Path, relative: Path) -> Path:
    if relative.is_absolute() or not relative.parts or '..' in relative.parts:
        raise ValueError('Unsafe evidence path')
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f'Unsafe evidence symlink: {relative.as_posix()}')
    return current


def report_path(target: DocumentTarget) -> Path:
    return Path('output/document_evidence') / f'{target.target_id}.json'


def _selected(path: str, target: DocumentTarget) -> bool:
    """Explicit profile scopes, not arbitrary recursive repository discovery."""
    if path == target.path.as_posix() or path in BUILD_FILES:
        return True
    profile = target.evidence_profile
    harness_doc = path in {t.path.as_posix() for t in DOCUMENT_TARGETS.values()
                           if t.category in {'harness', 'policy'}}
    module_doc = path in {t.path.as_posix() for t in DOCUMENT_TARGETS.values()
                          if t.category == 'module'}
    thesis_doc = path in {t.path.as_posix() for t in DOCUMENT_TARGETS.values()
                           if t.category == 'thesis'}
    source = path.startswith(('src/main/', 'src/test/'))
    # Policies apply to every agent, including module writers. Diagram approval
    # records are evidence of a recorded decision, not proof of its freshness.
    policy = (path.startswith('.opencode/agents/') and Path(path).suffix == '.md') or path in {
        'doc/PATCH_PROTOCOL.md', 'doc/TEST_PROTOCOL.md'}
    diagram = (path.startswith('doc/diagram/') and Path(path).suffix == '.mmd'
               or path.startswith('doc/reviews/') and path.endswith('.mmd.json'))
    validation = path in {'scripts/src/validate_docs.py', 'scripts/src/documentation_style.py',
                          'scripts/src/format_markdown.py', 'scripts/src/diagram_reviews.py',
                          'scripts/src/audit_diagrams.py'}
    harness = (path in HARNESS_FILES or path.startswith(('scripts/', 'config/',
               '.opencode/agents/', '.opencode/plugins/flc-quota-guard/')) or harness_doc)
    if profile == 'repository':
        allowed = source or module_doc or harness or path.startswith('doc/diagram/')
    elif profile == 'harness':
        allowed = harness or path == 'doc/thesis/09-harness.md'
    elif profile == 'thesis':
        allowed = (source or harness or module_doc or thesis_doc or path.startswith('doc/diagram/')
                   or (path.startswith('doc/thesis/evidence/') and path.endswith('.csv')))
    elif profile == 'module':
        # Cross-module Java dependencies and tests are valid supporting evidence.
        allowed = source or module_doc or path.startswith('doc/diagram/')
    else:
        raise ValueError('Unsupported evidence profile')
    return (allowed or policy or diagram or validation) and (
        path in HARNESS_FILES or Path(path).suffix.lower() in TEXT_SUFFIXES)


def document_source_bindings(target: DocumentTarget, evidence: dict) -> dict[str, dict]:
    """Single admissible source set for a current, independently built report.

    The report itself is identified by its canonical snapshot digest, not a
    claimed file hash. Missing tracked entries are never admissible citations.
    """
    bindings = {row['path']: {'sha256': row['sha256'], 'kind': 'source'}
                for row in evidence['sources'] if row['sha256'] is not None}
    bindings[target.path.as_posix()] = {'sha256': evidence['base_sha256'], 'kind': 'target'}
    bindings[report_path(target).as_posix()] = {
        'kind': 'evidence-report', 'source_snapshot_sha256': evidence['source_snapshot_sha256']}
    return bindings


def validate_inspected_sources(target: DocumentTarget, evidence: dict, paths: object) -> None:
    """Fail closed with bounded path-level diagnostics; never silently drop claims."""
    if (not isinstance(paths, list) or not 0 < len(paths) <= 1024
            or any(not isinstance(path, str) for path in paths)):
        raise ValueError('Invalid document inspected_sources list')
    allowed = document_source_bindings(target, evidence)
    rejected = sorted(set(paths) - allowed.keys())
    details = []
    if target.path.as_posix() not in paths:
        details.append('missing target: ' + target.path.as_posix())
    if target.target_id in METRICS_TARGETS and STATISTICS_PATH in allowed and STATISTICS_PATH not in paths:
        details.append('missing required statistics: ' + STATISTICS_PATH)
    if rejected:
        details.append('outside evidence scope: ' + ', '.join(
            json.dumps(path[:160], ensure_ascii=True) for path in rejected[:8]))
        if len(rejected) > 8:
            details.append(f'{len(rejected) - 8} more rejected paths')
    if details:
        raise ValueError('Invalid document inspected_sources: ' + '; '.join(details))


def _git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    result = subprocess.run(['git', *args], cwd=root, input=data,
                            capture_output=True, timeout=30, check=False)
    if result.returncode:
        raise ValueError('Git evidence operation failed: ' + result.stderr.decode(errors='replace')[:400])
    return result.stdout


def _read(path: Path) -> bytes:
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f'Missing, nonregular or oversized evidence file: {path.name}')
    return path.read_bytes()


def _statistics_binding(root: Path) -> dict:
    """Admit only the canonical, currently validated generated statistics."""
    path = _safe_path(root, Path(STATISTICS_PATH))
    _safe_path(root, Path(SHARED_COVERAGE_PATH))
    try:
        data = _read(path)
        read_validated_statistics(data, root)
    except (OSError, ValueError):
        return {'path': STATISTICS_PATH, 'sha256': None}
    return {'path': STATISTICS_PATH, 'sha256': hashlib.sha256(data).hexdigest()}


def prepare_document_statistics(root: Path, target: DocumentTarget) -> None:
    """Refresh outside the agent, only for explicitly metrics-bearing chapters."""
    if target.target_id not in METRICS_TARGETS:
        return
    binding = _statistics_binding(root)
    # Only producers inspect the live Maven build. Consumers use the shared XML.
    live = coverage_bytes(root)
    needs_coverage = live is None and os.environ.get('FLC_HARNESS_SKIP_MAVEN') != '1'
    if (binding['sha256'] is None or needs_coverage
            or live != coverage_bytes(root, SHARED_COVERAGE_PATH)):
        print(f'Refreshing canonical statistics for {target.target_id}', flush=True)
        subprocess.run(
            [sys.executable, 'scripts/src/generate_general_statistics.py', '--json-only'],
            cwd=root, stdin=subprocess.DEVNULL, check=True,
        )
    if _statistics_binding(root)['sha256'] is None:
        raise ValueError('Canonical document statistics missing, invalid or stale after refresh')


def thesis_evidence_gaps(content: str) -> list[dict]:
    """Recognize explicit editorial markers, not prose describing limitations."""
    patterns = {
        'DIAGRAM_REQUEST': r'falta(?: el| la| un| una)? (?:gr[aá]fico|diagrama|figura)',
        'METRIC_REQUEST': r'faltan? (?:datos|evidencias?|estad[ií]sticas?|m[eé]tricas?)',
    }
    gaps = []
    for number, line in enumerate(content.splitlines(), 1):
        value = line.strip(' \t*()[]!.').casefold()
        for kind, pattern in patterns.items():
            if (re.fullmatch(pattern, value) or
                    (kind == 'DIAGRAM_REQUEST' and
                     ('diagrama fuente pendiente de revisión' in value or
                      'pending figure review' in value))):
                gaps.append({'line': number, 'category': 'evidence-gap', 'request_type': kind,
                             'detail': f'Reuse a verified source or propose {kind}'})
    return gaps


def require_gap_response(result: dict, report: dict | None) -> None:
    """Let the existing repair/iteration flow return missing requests to the agent."""
    if not report or result.get('outcome') != 'NO_CHANGES':
        return
    required = {f['request_type'] for f in report['findings'] if f['category'] == 'evidence-gap'}
    missing = required - {r['type'] for r in result.get('evidence_requests', [])}
    if missing:
        raise ValueError('Unaddressed thesis markers. Submit evidence_requests for '
                         + ', '.join(sorted(missing))
                         + ', propose a supported edit, or explain a BLOCKED outcome.')


def build_document_evidence(root: Path, target: DocumentTarget) -> dict:
    """Hash selected working-tree inputs and admissible generated statistics."""
    root = root.resolve()
    target_file = _safe_path(root, target.path)
    base = _read(target_file)
    content = base.decode('utf-8')
    tracked = _git(root, 'ls-files', '-z').decode('utf-8').split('\0')
    sources = []
    for relative in sorted(set(tracked) - {''}):
        if not _selected(relative, target) or relative == target.path.as_posix():
            continue
        path = _safe_path(root, Path(relative))
        if not path.exists():
            sources.append({'path': relative, 'sha256': None})
        else:
            sources.append({'path': relative, 'sha256': hashlib.sha256(_read(path)).hexdigest()})
    if target.target_id in METRICS_TARGETS:
        sources.append(_statistics_binding(root))
        sources.sort(key=lambda row: row['path'])
    findings = []
    if target.category == 'thesis':
        findings.extend(thesis_evidence_gaps(content))
    for number, line in enumerate(content.splitlines(), 1):
        for match in SOURCE_REF.finditer(line):
            ref = _normalize_reference(match.group(0))
            if _reference_issue(root, ref):
                findings.append({'line': number, 'category': 'missing-source-reference', 'detail': ref})
    for number, category, message in style_findings(target_file, content):
        findings.append({'line': number, 'category': category, 'detail': message})
    report = {
        'schema_version': 1,
        'target_id': target.target_id,
        'target_path': target.path.as_posix(),
        'category': target.category,
        'evidence_profile': target.evidence_profile,
        'base_sha256': hashlib.sha256(base).hexdigest(),
        'sources': sources,
        'findings': sorted(findings, key=lambda item: (item['line'], item['category'], item['detail'])),
        'limitations': [
            ('Tracked, allowlisted text inputs plus validated canonical statistics.'
             if target.target_id in METRICS_TARGETS else
             'Tracked, allowlisted text inputs only; untracked sources are not inventoried.'),
                        'Structural findings and source hashes are not semantic verification.',
                        'Existing documents are reference material, not newly approved claims.'],
    }
    report['source_snapshot_sha256'] = hashlib.sha256(
        json.dumps(report, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    return report


def evidence_difference_items(previous: dict, current: dict) -> list[dict]:
    """Bounded diagnostic records only; never use them to authorize a proposal."""
    def inventory(report):
        rows = report['sources']
        if not isinstance(rows, list):
            raise ValueError('Invalid source inventory')
        result = {}
        for row in rows:
            source_path, digest = row['path'], row['sha256']
            if (not isinstance(source_path, str) or source_path in result
                    or (digest is not None and not isinstance(digest, str))):
                raise ValueError('Invalid source inventory')
            result[source_path] = digest
        return result

    try:
        old, new = inventory(previous), inventory(current)
        changes = []
        if previous['base_sha256'] != current['base_sha256']:
            changes.append({'kind': 'target content changed'})
        if previous['findings'] != current['findings']:
            changes.append({'kind': 'structural findings changed'})
        for path in sorted(old.keys() | new.keys()):
            if path not in old:
                kind = 'source added'
            elif path not in new:
                kind = 'source removed'
            elif old[path] == new[path]:
                continue
            elif new[path] is None:
                kind = ('statistics absent, invalid or stale' if path == STATISTICS_PATH
                        else 'source now missing')
            elif old[path] is None:
                kind = 'source now present'
            else:
                kind = 'source modified'
            # Keep JSON-escaped, bounded paths even in the display records.
            changes.append({'kind': kind, 'path': json.dumps(path[:160], ensure_ascii=True)})
        if not changes:
            return [{'kind': 'report metadata or source snapshot differs'}]
        return changes[:8] + ([{'kind': f'{len(changes) - 8} more differences'}]
                              if len(changes) > 8 else [])
    except (KeyError, TypeError, ValueError):
        return [{'kind': 'invalid evidence report structure'}]


def _describe_evidence_items(items: list[dict]) -> str:
    return '; '.join(item['kind'] + (': ' + item['path'] if 'path' in item else '')
                     for item in items)


def describe_evidence_difference(previous: dict, current: dict) -> str:
    """Preserve the concise CLI and manifest diagnostic format."""
    return _describe_evidence_items(evidence_difference_items(previous, current))


class EvidenceMismatch(ValueError):
    """The same freshness failure, with display-only structured diagnostics."""
    def __init__(self, summary: str, items: list[dict]):
        self.summary = summary
        self.items = items
        super().__init__(summary + ' (' + _describe_evidence_items(items) + ')')


def require_current_evidence(root: Path, target: DocumentTarget) -> dict:
    path = _safe_path(root, report_path(target))
    current = build_document_evidence(root, target)
    reason = f'Missing or stale document evidence: {target.target_id}'
    if not path.is_file():
        raise EvidenceMismatch(reason, [{'kind': 'report missing'}])
    previous = json.loads(_read(path))
    if previous != current:
        raise EvidenceMismatch(reason, evidence_difference_items(previous, current))
    if target.target_id in METRICS_TARGETS and STATISTICS_PATH not in document_source_bindings(target, current):
        raise EvidenceMismatch(reason, [{'kind': 'canonical statistics missing, invalid or stale'}])
    return current


def materialize_target_patch(root: Path, target: DocumentTarget, patch: str) -> str:
    """Reject cross-target patches, renames, deletions and nonregular candidates.

    Return the exact UTF-8 candidate for independent auditing. Apply exclusively
    in an isolated temporary repo; never modify the source document.
    """
    if target != get_document_target(target.target_id):
        raise ValueError('Unregistered document target')
    original = _safe_path(root, target.path)
    _read(original)
    data = patch.encode('utf-8')
    if len(data) > MAX_FILE_BYTES:
        raise ValueError('Document proposal exceeds size limit')
    with tempfile.TemporaryDirectory(prefix='harness-document-scope-') as tmp:
        directory = Path(tmp)
        _git(directory, 'init', '-q')
        rows = _git(directory, 'apply', '--numstat', '-z', '-', data=data).split(b'\0')
        if len(rows) != 2 or rows[-1] != b'' or rows[0].split(b'\t', 2)[-1] != target.path.as_posix().encode():
            raise ValueError('Document proposal must affect exactly ' + target.path.as_posix())
        if rows[0].split(b'\t', 2)[:2].count(b'-'):
            raise ValueError('Binary document proposals are not supported')
        candidate = directory / target.path
        candidate.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, candidate)
        mode = stat.S_IMODE(candidate.stat().st_mode)
        _git(directory, 'apply', '--check', '--whitespace=error', '-', data=data)
        _git(directory, 'apply', '--whitespace=error', '-', data=data)
        if (candidate.is_symlink() or not candidate.is_file()
                or stat.S_IMODE(candidate.stat().st_mode) != mode):
            raise ValueError('Document proposal must preserve a regular Markdown file and its mode')
        content = _read(candidate).decode('utf-8')
        if '\0' in content:
            raise ValueError('Document proposal contains NUL bytes')
        return content


def validate_target_patch(root: Path, target: DocumentTarget, patch: str) -> None:
    """Compatibility scope guard; callers need not inspect the candidate."""
    materialize_target_patch(root, target, patch)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True, choices=tuple(DOCUMENT_TARGETS))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    target = get_document_target(args.target)
    try:
        if args.check:
            report = require_current_evidence(ROOT, target)
        else:
            prepare_document_statistics(ROOT, target)
            report = build_document_evidence(ROOT, target)
            if target.target_id in METRICS_TARGETS and STATISTICS_PATH not in document_source_bindings(target, report):
                raise ValueError('Canonical statistics changed before document evidence could be written')
            atomic_write_json(_safe_path(ROOT, report_path(target)), report)
        print(f'Document evidence {target.target_id}: {len(report["sources"])} sources, '
              f'{len(report["findings"])} candidate findings')
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Document evidence failed: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
