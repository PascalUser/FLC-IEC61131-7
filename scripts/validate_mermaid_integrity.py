#!/usr/bin/env python3
"""Check Mermaid generator evidence, freshness, and Mermaid CLI syntax.

A definitive status is emitted once for each registered diagram. When a
source generator fails or the saved file is stale, skip costly rendering.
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

    # Include author-approved diagrams which have no legacy generator.
    diagrams_map: dict[str, Callable[[], str] | None] = dict(source_diagrams)
    for path in protected:
        diagrams_map.setdefault(Path(path).stem, None)

    def record(diagram_name: str, status: str, message: str = '') -> None:
        results[diagram_name] = (status, message)
        if on_result is not None:
            on_result(diagram_name, status, message)

    with ThreadPoolExecutor(max_workers=2) as executor:
        pending: dict[Future[str | None], str] = {}
        for name, generator in sorted(diagrams_map.items()):
            path = resolved_root / 'doc' / 'diagrams' / (name + '.mmd')
            try:
                relative = f'doc/diagrams/{name}.mmd'
                if relative in protected:
                    if relative not in reviewed:
                        record(name, 'STALE', 'author review no longer matches source or diagram bytes; re-review')
                        continue
                    if not resolved_cli or not resolved_chrome:
                        record(name, 'UNAVAILABLE', 'Mermaid CLI or headless Chromium missing')
                        continue
                    actual = path.read_text(encoding='utf-8')
                    pending[executor.submit(_render_mermaid, actual, resolved_cli, resolved_chrome)] = name
                    continue
                if generator is None:
                    record(name, 'FAILED', 'missing diagram generator')
                    continue
                expected = generator()
                if not isinstance(expected, str) or not expected.strip():
                    record(name, 'FAILED', 'generator produced empty or non-text content')
                    continue
                if not path.is_file():
                    record(name, 'MISSING', str(path))
                    continue
                actual = path.read_text(encoding='utf-8')
                if actual != expected:
                    record(name, 'STALE', 'differs from current source')
                    continue
                if not resolved_cli or not resolved_chrome:
                    record(name, 'UNAVAILABLE', 'Mermaid CLI or headless Chromium missing')
                    continue
                pending[executor.submit(_render_mermaid, actual, resolved_cli, resolved_chrome)] = name
            except Exception as exc:
                record(name, 'FAILED', f'{type(exc).__name__}: {exc}')

        for future in as_completed(pending):
            name = pending[future]
            try:
                detail = future.result()
                record(
                    name,
                    'INVALID' if detail else 'OK',
                    detail or (
                        'author-reviewed; current hash and source snapshot match'
                        if f'doc/diagrams/{name}.mmd' in reviewed
                        else ''
                    ),
                    )
            except Exception as exc:
                record(name, 'UNAVAILABLE', f'{type(exc).__name__}: {exc}')

    return [(name, *results[name]) for name in sorted(results)]


def validate_diagrams(
        root: Path | str | None = None,
        diagrams: Mapping[str, Callable[[], str] | None] | None = None,
        cli: str | None = None,
        chrome: str | None = None,
) -> list[str]:
    """Backward-compatible error-list API for existing test callers."""
    return [
        f'{name}: {status}: {detail}'
        for name, status, detail in inspect_diagrams(root, diagrams, cli, chrome)
        if status != 'OK'
    ]