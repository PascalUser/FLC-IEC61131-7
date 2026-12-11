#!/usr/bin/env python3
"""Compare fresh host and docs-service evidence without writing reports or calling AI."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from scripts.document_evidence import build_document_evidence, describe_evidence_difference
from scripts.document_targets import get_document_target

ROOT = Path(__file__).resolve().parents[3]
# Representative targets cover each evidence profile and the policy category.
TARGETS = ('readme', 'harness', 'lexer', 'thesis-09-harness', 'patch-protocol')


def collect(root: Path) -> dict:
    return {target: build_document_evidence(root, get_document_target(target))
            for target in TARGETS}


def differences(host: dict, container: dict) -> list[str]:
    if not isinstance(container, dict) or set(host) != set(container):
        return ['Host and container evidence target sets differ']
    return [f'{target}: {describe_evidence_difference(container[target], report)}'
            for target, report in host.items() if report != container[target]]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        local = collect(ROOT)
        if args.emit:
            print(json.dumps(local, ensure_ascii=True, sort_keys=True))
            return 0
        remote = subprocess.run(
            ['docker', 'compose', 'exec', '-T', '--interactive=false', '-u', 'devuser',
             '-w', '/workspace', 'docs', 'python3', '-m',
             'scripts.tests.system.verify_workspace_evidence', '--emit'],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, check=False,
            text=True, encoding='utf-8', timeout=120)
        if remote.returncode != 0:
            print(f'Container evidence collection failed (exit {remote.returncode})', file=sys.stderr)
            return 1
        problems = differences(local, json.loads(remote.stdout))
        if problems:
            for problem in problems:
                print('Evidence parity failed (container -> host): ' + problem, file=sys.stderr)
            return 1
        print('Host/container evidence parity passed: ' + ', '.join(TARGETS))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Evidence parity failed: {type(exc).__name__}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
