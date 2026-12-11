"""Incremental, payload-free activity logs for captured harness commands.

Full diagnostic and assistant output still follows the existing end-of-step
log and result-validation path. A live log never exposes raw tool output,
assistant text, provider error bodies, commands, environment or session IDs.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import time

HEARTBEAT_SECONDS = 5.0
_MAX_EVENT_BYTES = 65536
_EVENT_TYPES = frozenset(('step_start', 'step_finish', 'tool_use', 'text',
                          'error', 'reasoning'))


class LiveProcessLog:
    """Publish throttled byte counts and complete JSONL event categories.

    The byte counts are observations, not evidence that a step is succeeding.
    No output means no observed activity, not proof of a stalled provider.
    Repair appends a separate phase to the same live log. Final diagnostic logs
    remain separate and are written/validated by the orchestrator.
    """

    def __init__(self, step_id: str, *, jsonl: bool, logs_dir: Path | None,
                 phase: str = 'initial', clock=time.monotonic, on_activity=None):
        self.step_id = step_id
        self.jsonl = jsonl
        self.phase = phase
        self.clock = clock
        self.on_activity = on_activity
        self.counts = {'stdout': 0, 'stderr': 0}
        self.events: Counter[str] = Counter()
        self.pending = bytearray()
        self.discard = False
        self.last = None
        self.emitted = None
        self.last_heartbeat = None
        self.last_observed = None
        self.path = None
        if logs_dir is not None:
            logs_dir.mkdir(parents=True, exist_ok=True)
            self.path = logs_dir / f'{step_id}.live.log'
            if phase == 'initial':
                self.path.write_text('', encoding='utf-8')

    def _event(self, line: bytes) -> None:
        if not line.strip():
            return
        try:
            item = json.loads(line)
        except (ValueError, UnicodeError, RecursionError):
            self.events['invalid'] += 1
            return
        kind = item.get('type') if isinstance(item, dict) else None
        self.events[kind if isinstance(kind, str) and kind in _EVENT_TYPES else 'other'] += 1

    def _jsonl(self, data: bytes) -> None:
        # Never retain an unbounded pending event in the observer. Oversized
        # events are counted, not interpreted; the raw result is unaffected.
        parts = data.split(b'\n')
        for index, part in enumerate(parts):
            complete = index < len(parts) - 1
            if not self.discard:
                if len(self.pending) + len(part) > _MAX_EVENT_BYTES:
                    self.events['oversize'] += 1
                    self.pending.clear()
                    self.discard = True
                else:
                    self.pending.extend(part)
            if complete:
                if not self.discard:
                    self._event(bytes(self.pending))
                self.pending.clear()
                self.discard = False

    def _emit(self, *, force: bool = False) -> None:
        now = self.clock()
        state = (self.counts['stdout'], self.counts['stderr'], tuple(sorted(self.events.items())))
        if not any(state[:2]) or state == self.emitted:
            return
        if not force and self.last is not None and now - self.last < 1:
            return
        message = (f'[LIVE] {self.step_id} ({self.phase}): '
                   f'stdout={state[0]}B stderr={state[1]}B')
        if self.jsonl:
            categories = ','.join(f'{kind}:{count}' for kind, count in state[2])
            message += ' events=' + (categories or 'none')
        self._write(message)
        self.emitted, self.last = state, now

    def _write(self, message: str) -> None:
        print(message, flush=True)
        if self.path is not None:
            with self.path.open('a', encoding='utf-8') as log:
                log.write(message + '\n')

    def heartbeat(self, remaining: float, timeout: float, on_heartbeat=None) -> None:
        """Supervisor pulse, never an output event or proof of provider progress."""
        now = self.clock()
        if self.last_heartbeat is not None and now - self.last_heartbeat < HEARTBEAT_SECONDS:
            return
        elapsed = max(0.0, timeout - remaining)
        idle = elapsed if self.last_observed is None else max(0.0, now - self.last_observed)
        metrics = {
            'phase': self.phase, 'elapsed_sec': round(elapsed, 3),
            'remaining_sec': round(max(0.0, remaining), 3),
            'timeout_sec': timeout, 'idle_sec': round(idle, 3),
            'stdout_bytes': self.counts['stdout'], 'stderr_bytes': self.counts['stderr'],
            'events': dict(sorted(self.events.items())),
        }
        self._write(f'[HEARTBEAT] {self.step_id} ({self.phase}): '
                    f'elapsed={elapsed:.1f}s remaining={remaining:.1f}s idle={idle:.1f}s '
                    f"stdout={metrics['stdout_bytes']}B stderr={metrics['stderr_bytes']}B "
                    '(supervising; not proof of provider progress)')
        self.last_heartbeat = now
        if on_heartbeat is not None:
            on_heartbeat(metrics)

    def observe(self, stream: str, data: bytes) -> None:
        if not data:
            return
        self.counts[stream] += len(data)
        self.last_observed = self.clock()
        if self.on_activity is not None:
            self.on_activity()
        if self.jsonl and stream == 'stdout':
            self._jsonl(data)
        self._emit()

    def finish(self) -> None:
        # A trailing incomplete JSONL record cannot certify an event. Retain
        # only its observed byte count; the normal parser sees the raw stream.
        self._emit(force=True)
