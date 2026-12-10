"""Run-specific, cooperative cancellation on the shared output filesystem.

A request is a marker, not a signal to a host/container PID. The executing
Harness observes it while holding its workspace lock and owns termination.
Markers are retained for diagnosis; fresh run IDs never reuse old requests.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys

RUN_ID = re.compile(r'run-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{32}\Z')


def cancellation_path(root: Path, run_id: str) -> Path:
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise ValueError('Invalid cancellation run ID')
    output = root.resolve() / 'output'
    directory = output / 'harness_cancellations'
    if output.is_symlink() or directory.is_symlink():
        raise ValueError('Unsafe cancellation directory')
    return directory / (run_id + '.cancel')


def cancellation_requested(root: Path, run_id: str) -> bool:
    path = cancellation_path(root, run_id)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Unsafe cancellation marker')
    return True


def request_cancellation(root: Path, state_file: Path, run_id: str) -> None:
    """Request only the exact RUNNING manifest, never a subsequent run.

    The manifest is not liveness proof: a late request may remain unobserved.
    Creation is exclusive and idempotent. The executing process never waits
    for a caller to obtain the workspace lock to request cancellation.
    """
    path = cancellation_path(root, run_id)
    manifest = json.loads(state_file.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or manifest.get('run_id') != run_id or manifest.get('run_status') != 'RUNNING':
        raise ValueError('Cancellation requires the matching RUNNING manifest')
    path.parent.mkdir(parents=True, exist_ok=True)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fd = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                         os.O_NOFOLLOW | os.O_CLOEXEC, 0o660, dir_fd=directory)
        except FileExistsError:
            if not cancellation_requested(root, run_id):
                raise ValueError('Cancellation marker disappeared')
        else:
            os.close(fd)
    finally:
        os.close(directory)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--state-file', type=Path, default=Path('output/harness_state.json'))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    state = args.state_file if args.state_file.is_absolute() else root / args.state_file
    try:
        request_cancellation(root, state, args.run_id)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    print(f'Cancellation requested for {args.run_id}; inspect the manifest for its final status.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
