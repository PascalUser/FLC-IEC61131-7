"""Bounded subprocess execution for the Linux documentation harness."""
from __future__ import annotations

import argparse
import math
import os
import signal
import subprocess
from typing import Sequence

DEFAULT_AGENT_TIMEOUT = 1800
DEFAULT_STEP_TIMEOUT = 600
DEFAULT_TERMINATE_GRACE = 10
TIMEOUT_EXIT_CODE = 124


def positive_seconds(value: str) -> int:
    try:
        seconds = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('expected a positive integer (seconds)') from exc
    if seconds <= 0:
        raise argparse.ArgumentTypeError('expected a positive integer (seconds)')
    return seconds


def _text(value: str | bytes | None) -> str:
    # TimeoutExpired may carry bytes even when Popen uses text mode.
    if isinstance(value, bytes):
        return value.decode('utf-8', errors='replace')
    return value or ''


class ProcessTimedOut(TimeoutError):
    """Timeout with diagnostic output, never a successful agent result."""

    def __init__(self, timeout: float, stdout=None, stderr=None):
        super().__init__(f'process-timeout ({timeout:g}s)')
        self.stdout = _text(stdout)
        self.stderr = _text(stderr)


def _signal_group(proc: subprocess.Popen, sig: int) -> None:
    # The group was created by start_new_session, not inherited from the caller.
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass


def _terminate(proc: subprocess.Popen, grace: float, partial: tuple) -> tuple:
    """Terminate the group, even if its leader exits before its descendants."""
    _signal_group(proc, signal.SIGTERM)
    try:
        partial = proc.communicate(timeout=grace)
    except subprocess.TimeoutExpired as exc:
        partial = (exc.output, exc.stderr)
    else:
        return partial
    finally:
        # A descendant might ignore TERM while the leader has already exited.
        _signal_group(proc, signal.SIGKILL)
    try:
        return proc.communicate(timeout=grace)
    except subprocess.TimeoutExpired as exc:
        # A process that escaped the group may still hold a pipe open. Do not
        # wait indefinitely for EOF; retain the last available diagnostic bytes.
        partial = (exc.output if exc.output is not None else partial[0],
                   exc.stderr if exc.stderr is not None else partial[1])
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()
        proc.wait(timeout=grace)
        return partial


def run_bounded(command: Sequence[str], *, cwd: str, capture_output: bool,
                timeout: float, terminate_grace: float) -> subprocess.CompletedProcess:
    """Run one command in its own POSIX process group; preserve separate streams.

    The timeout applies to this invocation, not to the entire harness run.
    No shell is used. In uncaptured mode the child inherits stdout/stderr.
    """
    if any(not math.isfinite(x) or x <= 0 for x in (timeout, terminate_grace)):
        raise ValueError('timeout and terminate_grace must be finite and positive')
    if os.name != 'posix':
        raise RuntimeError('bounded execution requires a POSIX environment (use docs container)')
    pipe = subprocess.PIPE if capture_output else None
    proc = subprocess.Popen(command, cwd=cwd, text=True, encoding='utf-8',
                            errors='replace', stdout=pipe, stderr=pipe,
                            start_new_session=True)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = _terminate(proc, terminate_grace, (exc.output, exc.stderr))
        raise ProcessTimedOut(timeout, stdout, stderr) from None
    except BaseException:
        # In particular, Ctrl+C must not abandon a child process group.
        _terminate(proc, terminate_grace, (None, None))
        raise
    finally:
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()
    return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
