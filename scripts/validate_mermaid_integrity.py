#!/usr/bin/env python3
"""Check Mermaid generator evidence, freshness, and Mermaid CLI syntax.

A definitive status is emitted once for each persistent diagram or attestation.
Generator drift is a review finding, not a syntax failure or a publication requirement.
All rendering artifacts are temporary; tracked files are never modified.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import generate_diagrams
from diagram_reviews import review_index
from render_mermaid import find_chrome_executable


def _render_mermaid(content: str, cli: str, chrome: str) -> str | None:
    """Return an error string or None when Mermaid renders successfully."""
    try:
        with tempfile.TemporaryDirectory(prefix='flc-mermaid-') as tmp:
            source = Path(tmp) / 'diagram.mmd'
            target = Path(tmp) / 'diagram.svg'
            config = Path(tmp) / 'puppeteer.json'
            source.write_text(content, encoding='utf-8')
            config.write_text(
                '{"args":["--no-sandbox","--disable-setuid-sandbox"]}',
                encoding='utf-8',
            )
            env = os.environ.copy()
            env['PUPPETEER_EXECUTABLE_PATH'] = str(chrome)
            result = subprocess.run(
                [cli, '-i', str(source), '-o', str(target), '-p', str(config)],
                capture_output=True, text=True, timeout=60, env=env,
            )
            if result.returncode:
                detail = (result.stderr or result.stdout).strip().replace('\n', ' ')
                return f'Mermaid render FAILED: {detail[:350]}'
            if not target.is_file():
                return 'Mermaid CLI succeeded but did not produce SVG'
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f'Mermaid validation unavailable: {exc}'
    return None


def inspect_diagrams(
        root: Path | str | None = None,
        diagrams: Mapping[str, Callable[[], str] | None] | None = None,
        cli: str | None = None,
        chrome: str | None = None,
        on_result: Callable[[str, str, str], None] | None = None,
) -> list[tuple[str, Any]]:
    """Inspect diagram sources once and return (name, status, detail) tuples.

    If ``on_result`` is provided, call it immediately as each definitive
    status becomes available; rendering uses at most two parallel workers.
    """
    resolved_root = Path(root) if root is not None else generate_diagrams.ROOT
    source_diagrams: Mapping[str, Callable[[], str] | None] = (
        generate_diagrams.DIAGRAMS if diagrams is None else diagrams
    )
    # noinspection PyDeprecation
    resolved_cli = shutil.which('mmdc') if cli is None else cli
    resolved_chrome = find_chrome_executable() if chrome is None else chrome
    results: dict[str, tuple[str, str]] = {}
    protected, reviewed = review_index(resolved_root)

    # Only persistent diagrams and attestations determine publication inventory.
    # A generator without a published target is not an error.
    directory = resolved_root / 'doc/diagrams'
    names = {path.stem for path in directory.glob('*.mmd')}
    names.update(Path(path).stem for path in protected)

    def record(diagram_name: str, diagram_status: str, diagram_message: str = '') -> None:
        results[diagram_name] = (diagram_status, diagram_message)
        if on_result is not None:
            on_result(diagram_name, diagram_status, diagram_message)

    with ThreadPoolExecutor(max_workers=2) as executor:
        pending: dict[Future[str | None], tuple[str, str, str]] = {}
        for name in sorted(names):
            relative = f'doc/diagrams/{name}.mmd'
            path = resolved_root / relative
            try:
                if any(part.is_symlink() for part in (resolved_root / 'doc', directory, path)):
                    record(name, 'FAILED', 'unsafe Mermaid symlink')
                    continue
                if not path.is_file():
                    record(name, 'ORPHANED_APPROVAL' if relative in protected else 'MISSING',
                           'approval refers to missing Mermaid' if relative in protected else str(path))
                    continue
                if relative in protected and relative not in reviewed:
                    record(name, 'STALE', 'author review no longer matches source or diagram bytes; re-review')
                    continue
                actual = path.read_bytes().decode('utf-8')
                if not actual.strip():
                    record(name, 'INVALID', 'empty Mermaid source')
                    continue
                if not resolved_cli or not resolved_chrome:
                    record(name, 'UNAVAILABLE', 'Mermaid CLI or headless Chromium missing')
                    continue
                if relative in reviewed:
                    status, detail = 'OK', 'author-reviewed; diagram hash and applicable evidence match'
                else:
                    status, detail = 'REVIEW_REQUIRED', 'existing Mermaid has no current author approval or generator match'
                    generator = source_diagrams.get(name)
                    if generator is not None:
                        try:
                            expected = generator()
                            if expected == actual:
                                status, detail = 'OK', 'generator match; not author approval'
                            else:
                                detail = 'differs from generator; review architectural purpose'
                        except Exception as exc:
                            detail = f'generator comparison unavailable: {type(exc).__name__}: {exc}'
                pending[executor.submit(_render_mermaid, actual, resolved_cli, resolved_chrome)] = (name, status, detail)
            except Exception as exc:
                record(name, 'FAILED', f'{type(exc).__name__}: {exc}')
        for future in as_completed(pending):
            name, status, message = pending[future]
            try:
                detail = future.result()
                record(name, 'INVALID' if detail else status, detail or message)
            except Exception as exc:
                record(name, 'UNAVAILABLE', f'{type(exc).__name__}: {exc}')

    return [(name, *results[name]) for name in sorted(results)]


def validate_diagrams(
        root: Path | str | None = None,
        diagrams: Mapping[str, Callable[[], str] | None] | None = None,
        cli: str | None = None,
        chrome: str | None = None,
) -> list[str]:
    """Return blocking validation findings, excluding pending author review."""
    return [
        f'{name}: {status}: {detail}'
        for name, status, detail in inspect_diagrams(root, diagrams, cli, chrome)
        if status not in {'OK', 'REVIEW_REQUIRED'}
    ]