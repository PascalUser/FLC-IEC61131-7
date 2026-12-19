#!/usr/bin/env python3
"""Compare all host and docs-service evidence without writing reports or calling AI."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

# noinspection PyProtectedMember
from scripts.src.document_evidence import (_read, _safe_path, build_document_evidence,
                                           describe_evidence_difference)
from scripts.src.document_targets import DOCUMENT_TARGETS, get_document_target
from scripts.src.metrics_evidence import SHARED_COVERAGE_PATH, STATISTICS_PATH
from scripts.src.workspace_lock import workspace_lock

ROOT = Path(__file__).resolve().parents[3]
TARGETS = tuple(DOCUMENT_TARGETS)
# Exact individual bind mounts, including inputs outside document inventories.
# Never read or mount .env, the entire repository, or unrelated root files.
ROOT_MOUNTS = ('README.md', 'run_all_agents.py', 'pom.xml', 'opencode.json',
               'Dockerfile', 'docker-compose.yml', 'entrypoint.sh', 'requirements.txt',
               '.dockerignore', '.gitignore', '.env.example')
RECREATE = ['docker', 'compose', 'up', '-d', '--no-deps', '--no-build',
            '--force-recreate', 'docs']


def collect(root: Path) -> dict:
    return {target: build_document_evidence(root, get_document_target(target))
            for target in TARGETS}


def root_mounts(root: Path) -> dict:
    result = {}
    for name in ROOT_MOUNTS:
        path = _safe_path(root, Path(name))
        result[name] = hashlib.sha256(_read(path)).hexdigest() if path.exists() else None
    return result


def snapshot(root: Path) -> dict:
    return {'root_mounts': root_mounts(root), 'documents': collect(root)}


def differences(host: dict, container: dict) -> list[str]:
    if not isinstance(container, dict) or set(host) != set(container):
        return ['Host and container evidence target sets differ']
    return [f'{target}: {describe_evidence_difference(container[target], report)}'
            for target, report in host.items() if report != container[target]]


def _container_snapshot(root: Path) -> dict:
    remote = subprocess.run(
        ['docker', 'compose', 'exec', '-T', '--interactive=false', '-u', 'devuser',
         '-w', '/workspace', 'docs', 'python3', '-m',
         'scripts.test.system.verify_workspace_evidence', '--emit'],
        cwd=root, stdin=subprocess.DEVNULL, capture_output=True, check=False,
        text=True, encoding='utf-8', timeout=120)
    if remote.returncode != 0:
        raise ValueError(f'Container evidence collection failed (exit {remote.returncode})')
    value = json.loads(remote.stdout)
    if (not isinstance(value, dict) or set(value) != {'root_mounts', 'documents'}
            or not isinstance(value['root_mounts'], dict)
            or set(value['root_mounts']) != set(ROOT_MOUNTS)
            or not isinstance(value['documents'], dict)):
        raise ValueError('Unexpected container evidence response; update/recreate docs')
    return value


def check_workspace(root: Path) -> tuple[list[str], list[str]]:
    """Return mismatched root mounts and reports, rejecting concurrent host edits."""
    before = snapshot(root)
    missing = [name for name, digest in before['root_mounts'].items() if digest is None]
    if missing:
        raise ValueError('Required host mount inputs missing: ' + ', '.join(missing))
    remote = _container_snapshot(root)
    if snapshot(root) != before:
        raise ValueError('Host sources changed during workspace preflight; retry when idle')
    mounts = [name for name in ROOT_MOUNTS
              if before['root_mounts'][name] != remote['root_mounts'][name]]
    return mounts, differences(before['documents'], remote['documents'])


def ensure_workspace(root: Path, *, refresh: bool = False) -> bool:
    """Gate a host launch. Optionally refresh stale file mounts once under the lock.

    Returns True only when a container refresh was performed and parity verified.
    No report/proposal is written or reactivated. The caller's child still takes
    its own lock and must revalidate evidence; external editors are not locked.
    """
    with workspace_lock(root):
        mounts, problems = check_workspace(root)
        if not mounts and not problems:
            return False
        if refresh and mounts:
            # Explicit opt-in only; never restart for an arbitrary report mismatch.
            result = subprocess.run(RECREATE, cwd=root, stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=120, check=False)
            if result.returncode:
                raise ValueError(f'Docs container refresh failed (exit {result.returncode})')
            mounts, problems = check_workspace(root)
            if not mounts and not problems:
                return True
        messages = ['Workspace evidence parity failed; no Harness run launched.']
        if mounts:
            messages.append('Different individual mounts: ' + ', '.join(mounts))
        messages.extend(problems[:8])
        if len(problems) > 8:
            messages.append(f'{len(problems) - 8} additional target differences')
        if any(STATISTICS_PATH in issue for issue in problems):
            messages.append(f'Check the shared output/ mount, {STATISTICS_PATH} and '
                            f'{SHARED_COVERAGE_PATH}. Missing, invalid or stale statistics '
                            'cannot be bound. Regenerate in docs with python3 '
                            'scripts/src/generate_general_statistics.py --json-only.')
        if mounts:
            messages.append('Check host edits and run python3 -m '
                            'scripts.test.system.verify_workspace_evidence --refresh-stale-workspace '
                            'when no other container tasks are active.')
        raise ValueError('\n'.join(messages))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--refresh-stale-workspace', action='store_true',
                        help='Opt in to recreating docs once if individual mounts differ; no rebuild')
    args = parser.parse_args(argv)
    try:
        if args.emit:
            if args.refresh_stale_workspace:
                raise ValueError('Cannot refresh from the container collection mode')
            print(json.dumps(snapshot(ROOT), ensure_ascii=True, sort_keys=True))
            return 0
        refreshed = ensure_workspace(ROOT, refresh=args.refresh_stale_workspace)
        if refreshed:
            print('Docs container refreshed; no image rebuild performed.')
        print(f'Host/container evidence parity passed: {len(TARGETS)} registered targets, '
              f'{len(ROOT_MOUNTS)} individual mounts')
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        # Do not print captured Docker output or provider environment values.
        print(f'Evidence parity failed: {exc if isinstance(exc, ValueError) else type(exc).__name__}',
              file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
