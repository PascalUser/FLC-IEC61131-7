#!/usr/bin/env python3
"""Prepare 0048b for the relocated unit suite; never edit tracked files."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PATCH_NAME = '0048b-unit-suite-relocation-and-isolation.patch'
UNIT = Path('scripts/tests/unit')
# These are the two path conventions used by the published unit tests before
# moving from scripts/tests/ to scripts/tests/unit/. Replace simultaneously.
PARENT = re.compile(r'Path\(__file__\)\.resolve\(\)\.parents\[([12])\]')


def git(root: Path, *args: str) -> bytes:
    p = subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode:
        raise ValueError(f'git {args[0]} failed: {p.stderr.decode(errors="replace").strip()}')
    return p.stdout


def safe_file(root: Path, relative: Path) -> Path:
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f'Symlink not supported: {relative}')
    if not path.is_file():
        raise ValueError(f'Missing expected file: {relative}')
    return path


def replace_once(text: str, old: str, new: str, name: str) -> str:
    old_count, new_count = text.count(old), text.count(new)
    if old_count == 1 and new_count == 0:
        return text.replace(old, new, 1)
    if old_count == 0 and new_count == 1:
        return text
    raise ValueError(f'{name}: unexpected source context for {old!r} (old={old_count}, new={new_count})')


def plan(root: Path) -> tuple[dict[Path, tuple[bytes, bytes]], dict[str, list[str]]]:
    if not (root / 'run_all_agents.py').is_file() or not (root / UNIT).is_dir():
        raise ValueError('Run at the repository root after moving the tests to scripts/tests/unit/')
    changes = {}
    reasons = {}
    def update(rel: Path, transforms):
        original = safe_file(root, rel).read_bytes()
        # Preserve line endings, including the final newline (or lack thereof).
        source = original.decode('utf-8')
        new = source
        applied = []
        for reason, transform in transforms:
            changed = transform(new)
            if changed != new:
                applied.append(reason)
                new = changed
        if new != source:
            changes[rel] = (original, new.encode('utf-8'))
            reasons[rel.as_posix()] = applied

    def root_paths(text: str) -> str:
        # A [2] ROOT assignment now needs [3], whereas SCRIPTS and sys.path
        # additions previously used [1] and now need [2]. Do not increment a
        # previously corrected [2] scripts path on a subsequent invocation.
        lines = []
        for line in text.splitlines(keepends=True):
            # ROOT/repo assignments identify the repository root. SCRIPTS and
            # the direct sys.path insertion identify the scripts directory.
            m = PARENT.search(line)
            if m:
                if re.match(r'\s*(ROOT|repo)\s*=', line) and m.group(1) == '2':
                    line = line[:m.start(1)] + '3' + line[m.end(1):]
                elif (re.match(r'\s*SCRIPTS\s*=', line) or 'sys.path.insert(' in line) and m.group(1) == '1':
                    line = line[:m.start(1)] + '2' + line[m.end(1):]
                elif not (re.match(r'\s*(ROOT|repo|SCRIPTS)\s*=', line) or 'sys.path.insert(' in line):
                    raise ValueError(f'Unrecognized repository path expression: {line.strip()}')
            lines.append(line)
        return ''.join(lines)

    targeted = {
        'test_harness_functional_pipeline.py': [
            ('Accept execute_step keyword arguments in mock', lambda s: replace_once(s, 'def fake_step(spec, rec):', 'def fake_step(spec, rec, **kwargs):', 'fake_step')),
        ],
        'test_documentation_evidence.py': [
            ('Patch the actual package module ROOT', lambda s: replace_once(s, "patch('audit_documentation_evidence.ROOT', self.root)", "patch('scripts.audit_documentation_evidence.ROOT', self.root)", 'documentation audit ROOT')),
        ],
        'test_validate_mermaid_integrity.py': [
            ('Patch the actual package renderer', lambda s: s.replace("patch('validate_mermaid_integrity.", "patch('scripts.validate_mermaid_integrity.")),
        ],
    }
    for name in targeted:
        safe_file(root, UNIT / name)
    for path in sorted((root / UNIT).glob('test_*.py')):
        rel = path.relative_to(root)
        update(rel, [('Correct moved test path', root_paths), *targeted.get(path.name, [])])

    def add_json(text: str) -> str:
        if re.search(r'^import json(?:\s|$)', text, re.M):
            return text
        if len(re.findall(r'^import re\r?$', text, re.M)) != 1:
            raise ValueError('Unexpected import context in synthesize_thesis_context.py')
        return re.sub(r'^import re(\r?)$', lambda m: 'import json' + m[1] + '\nimport re' + m[1], text, count=1, flags=re.M)
    update(Path('scripts/synthesize_thesis_context.py'), [('Restore missing json import', add_json)])
    return changes, reasons


def build_patch(root: Path, changes: dict[Path, tuple[bytes, bytes]]) -> bytes:
    if not changes:
        return b''
    with tempfile.TemporaryDirectory(prefix='flc-0048b-') as td:
        sandbox = Path(td)
        git(sandbox, 'init', '-q')
        for rel, (before, _) in changes.items():
            target = sandbox / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before)
            shutil.copymode(root / rel, target)
        git(sandbox, 'add', '--', '.')
        for rel, (_, after) in changes.items():
            (sandbox / rel).write_bytes(after)
        diff = git(sandbox, 'diff', '--binary', '--no-ext-diff', '--no-color', '--')
        if not diff:
            raise ValueError('Expected changes but Git generated an empty diff')
        # Verify using the true before-images and then the real working tree.
        for rel, (before, _) in changes.items():
            (sandbox / rel).write_bytes(before)
        patch = sandbox / 'candidate.patch'
        patch.write_bytes(diff)
        git(sandbox, 'apply', '--check', '--whitespace=error', str(patch))
        git(sandbox, 'apply', '--whitespace=error', str(patch))
        for rel, (_, after) in changes.items():
            if (sandbox / rel).read_bytes() != after:
                raise ValueError(f'Applied bytes do not match proposed bytes: {rel}')
        git(root, 'apply', '--check', '--whitespace=error', str(patch))
        return diff


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        changes, reasons = plan(root)
        diff = build_patch(root, changes)
        out = root / 'output' / 'regression_fixes'
        for path in (out.parent, out):
            if path.is_symlink():
                raise ValueError(f'Unsafe output directory: {path}')
        out.mkdir(parents=True, exist_ok=True)
        patch = out / PATCH_NAME
        report = out / '0048b-report.json'
        for path in (patch, report):
            if path.is_symlink():
                raise ValueError(f'Unsafe output file: {path}')
        patch.write_bytes(diff)
        report.write_text(json.dumps({'changed_files': reasons, 'patch_checked': bool(diff)}, indent=2) + '\n', encoding='utf-8')
        print(f'{len(changes)} files to change. No tracked files modified.')
        print(f'Patch: {patch.relative_to(root)}')
        print(f'Report: {report.relative_to(root)}')
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(1, f'0048b preparation blocked: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
