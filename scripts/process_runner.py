"""Bounded subprocess execution for the Linux documentation harness."""
from __future__ import annotations

import argparse
import math
import os
import selectors
import signal
import subprocess
import time
from typing import Callable, Sequence

DEFAULT_AGENT_TIMEOUT = 1800
DEFAULT_STEP_TIMEOUT = 600
DEFAULT_TERMINATE_GRACE = 10
TIMEOUT_EXIT_CODE = 124
CANCEL_EXIT_CODE = 130
CANCEL_POLL_SECONDS = 0.2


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


class ProcessCancelled(Exception):
    """Cooperative cancellation with diagnostic output, never a valid result."""

    def __init__(self, stdout=None, stderr=None):
        super().__init__('cancellation-requested')
        self.stdout = _text(stdout)
        self.stderr = _text(stderr)


CancelCheck = Callable[[], bool]
# Remaining seconds in the current invocation (monotonic deadline).
TickObserver = Callable[[float], None]


def check_cancel(cancel_requested: CancelCheck | None) -> None:
    if cancel_requested is not None and cancel_requested():
        raise ProcessCancelled()


def _wait(proc: subprocess.Popen, deadline: float, timeout: float,
          cancel_requested: CancelCheck | None,
          on_tick: TickObserver | None = None) -> None:
    if cancel_requested is None and on_tick is None:
        proc.wait(timeout=max(0.0, deadline - time.monotonic()))
        return
    while True:
        check_cancel(cancel_requested)
        if proc.poll() is not None:
            check_cancel(cancel_requested)
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        if on_tick is not None:
            on_tick(remaining)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        try:
            proc.wait(timeout=min(remaining, CANCEL_POLL_SECONDS))
        except subprocess.TimeoutExpired:
            continue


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
        partial = (exc.output if exc.output is not None else partial[0],
                   exc.stderr if exc.stderr is not None else partial[1])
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


# A byte observer cannot change the captured response used for validation.
OutputObserver = Callable[[str, bytes], None]


def _capture(proc: subprocess.Popen, timeout: float, grace: float,
             on_output: OutputObserver | None,
             cancel_requested: CancelCheck | None,
             on_tick: TickObserver | None) -> subprocess.CompletedProcess:
    """Drain both POSIX pipes incrementally while retaining the final text.

    Observers receive bytes from one pipe at a time; chunk boundaries are not
    line, Unicode or JSONL boundaries. The observer must return promptly.
    """
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    with selectors.DefaultSelector() as selector:
        def drain(deadline: float, observer: OutputObserver | None,
                  cancel: CancelCheck | None = None,
                  tick: TickObserver | None = None) -> None:
            while selector.get_map():
                check_cancel(cancel)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(proc.args, timeout)
                if tick is not None:
                    tick(remaining)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(proc.args, timeout)
                wait = (min(remaining, CANCEL_POLL_SECONDS)
                        if cancel is not None or tick is not None else remaining)
                for key, _ in selector.select(wait):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    buffers[key.data].extend(chunk)
                    if observer is not None:
                        observer(key.data, chunk)
            _wait(proc, deadline, timeout, cancel, tick)

        def stop() -> None:
            # On failure or timeout, do not invoke an observer during cleanup.
            # Still retain data from the grace period in the diagnostic result.
            _signal_group(proc, signal.SIGTERM)
            try:
                drain(time.monotonic() + grace, None)
            except subprocess.TimeoutExpired:
                pass
            finally:
                # The leader can exit while a descendant still holds a pipe.
                _signal_group(proc, signal.SIGKILL)
            try:
                drain(time.monotonic() + grace, None)
            except subprocess.TimeoutExpired:
                # An escaped descendant may hold a pipe open. Bound the wait
                # for EOF and reap the leader; the caller closes both pipes.
                proc.wait(timeout=grace)

        def captured_text(stream: str) -> str:
            # Match the previous Popen(text=True, encoding='utf-8',
            # errors='replace') behavior, including universal newlines.
            return buffers[stream].decode('utf-8', errors='replace').replace(
                '\r\n', '\n').replace('\r', '\n')

        try:
            selector.register(proc.stdout, selectors.EVENT_READ, 'stdout')
            selector.register(proc.stderr, selectors.EVENT_READ, 'stderr')
            drain(time.monotonic() + timeout, on_output, cancel_requested, on_tick)
            check_cancel(cancel_requested)
        except subprocess.TimeoutExpired:
            stop()
            raise ProcessTimedOut(timeout, captured_text('stdout'),
                                  captured_text('stderr')) from None
        except ProcessCancelled:
            stop()
            raise ProcessCancelled(captured_text('stdout'), captured_text('stderr')) from None
        except BaseException:
            stop()
            raise
        return subprocess.CompletedProcess(proc.args, proc.returncode,
                                           captured_text('stdout'),
                                           captured_text('stderr'))


def run_bounded(command: Sequence[str], *, cwd: str, capture_output: bool,
                timeout: float, terminate_grace: float,
                on_output: OutputObserver | None = None,
                cancel_requested: CancelCheck | None = None,
                on_tick: TickObserver | None = None) -> subprocess.CompletedProcess:
    """Run one command in its own POSIX process group; preserve separate streams.

    The timeout applies to this invocation, not to the entire harness run.
    No shell is used. Stdin is disconnected in both modes: bounded commands
    are non-interactive and must not wait on the launching terminal or pipe.
    In uncaptured mode the child inherits stdout/stderr and
    the observer is not invoked. Captured output is observed as bytes before
    exit, but the result always contains separately decoded text streams.
    An optional prompt-returning tick observer receives the remaining time
    while supervising the invocation, even with no output or after pipe EOF.
    It is never invoked during termination cleanup and cannot extend the deadline.
    """
    if any(not math.isfinite(x) or x <= 0 for x in (timeout, terminate_grace)):
        raise ValueError('timeout and terminate_grace must be finite and positive')
    if os.name != 'posix':
        raise RuntimeError('bounded execution requires a POSIX environment (use docs container)')
    check_cancel(cancel_requested)
    pipe = subprocess.PIPE if capture_output else None
    proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=pipe, stderr=pipe,
                            start_new_session=True)
    try:
        if capture_output:
            return _capture(proc, timeout, terminate_grace, on_output, cancel_requested, on_tick)
        try:
            _wait(proc, time.monotonic() + timeout, timeout, cancel_requested, on_tick)
            stdout, stderr = None, None
        except subprocess.TimeoutExpired as exc:
            stdout, stderr = _terminate(proc, terminate_grace, (exc.output, exc.stderr))
            raise ProcessTimedOut(timeout, stdout, stderr) from None
        except ProcessCancelled:
            stdout, stderr = _terminate(proc, terminate_grace, (None, None))
            raise ProcessCancelled(stdout, stderr) from None
        except BaseException:
            # In particular, Ctrl+C must not abandon a child process group.
            _terminate(proc, terminate_grace, (None, None))
            raise
        return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
    finally:
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()
