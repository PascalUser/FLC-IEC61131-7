"""Cooperative exclusion for a local Harness workspace on a shared filesystem."""
from __future__ import annotations

from contextlib import contextmanager
import errno
import fcntl
import os
from pathlib import Path
import stat
from typing import Iterator

LOCK_NAME = '.harness.lock'


class WorkspaceLockError(ValueError):
    """The workspace lock could not be acquired safely."""


class WorkspaceBusyError(WorkspaceLockError):
    """Another cooperating process owns the workspace lock."""


def _open_lock(root: Path) -> int:
    output = root.resolve() / 'output'
    output.mkdir(exist_ok=True)
    # Reject directory and lock-file symlinks. Opening via the directory fd
    # also avoids following a replaced path between the two open calls.
    directory = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW |
                     os.O_NONBLOCK | os.O_CLOEXEC, 0o660, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise WorkspaceLockError('Unsafe workspace lock file')
        except BaseException:
            os.close(fd)
            raise
        return fd
    finally:
        os.close(directory)


@contextmanager
def workspace_lock(root: Path) -> Iterator[None]:
    """Hold one nonblocking exclusive lock until the operation exits.

    Never unlink the lock file: its stable inode is the shared coordination
    point. No PID or timestamp is used to decide whether a lock is stale.
    All callers must use the same local output mount and honor this protocol.
    """
    try:
        fd = _open_lock(root)
    except OSError as exc:
        raise WorkspaceLockError(f'Cannot open Harness workspace lock: {exc}') from exc
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                raise WorkspaceBusyError('Harness workspace is busy') from exc
            raise WorkspaceLockError(f'Cannot acquire Harness workspace lock: {exc}') from exc
        yield
    finally:
        # Closing the non-inherited fd releases the kernel lock even if the
        # operation raised. On process death the kernel closes it for us.
        os.close(fd)


def workspace_busy(root: Path) -> bool:
    """A point-in-time observation, never authorization to mutate the workspace."""
    try:
        with workspace_lock(root):
            return False
    except WorkspaceBusyError:
        return True
