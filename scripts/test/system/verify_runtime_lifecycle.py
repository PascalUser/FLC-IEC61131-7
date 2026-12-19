"""Offline runtime acceptance: real supervisor, synthetic JSONL child."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

from scripts.src.live_process_log import LiveProcessLog
from scripts.src.process_runner import run_bounded


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def main() -> int:
    # Keep the production heartbeat interval. The child is deliberately silent
    # until the supervisor has emitted two pulses, so a fast host cannot race
    # past the assertion and a stalled supervisor is bounded by the deadline.
    with tempfile.TemporaryDirectory(prefix='harness-runtime-') as temp:
        root = Path(temp)
        release = root / 'release'
        metrics = []
        activity = []
        payload = 'synthetic-private-payload'
        events = [
            {'type': 'step_start', 'sessionID': 'ses_runtime_fixture'},
            {'type': 'text', 'part': {'text': payload}},
            {'type': 'step_finish', 'part': {'reason': 'stop'}},
        ]
        expected = ''.join(json.dumps(event) + '\n' for event in events)
        live = LiveProcessLog('runtime_acceptance', jsonl=True, logs_dir=root,
                              on_activity=lambda: activity.append(True))
        timeout = 20

        def pulse(snapshot):
            metrics.append(snapshot)
            if len(metrics) == 2:
                require(not activity, 'Silent child falsely reported output activity')
                require(all(row['stdout_bytes'] == row['stderr_bytes'] == 0
                            and not row['events'] for row in metrics),
                        'Silent heartbeat contains unexpected output')
                require(metrics[1]['idle_sec'] > metrics[0]['idle_sec'] and
                        metrics[1]['remaining_sec'] < metrics[0]['remaining_sec'],
                        'Heartbeat timing did not advance')
                release.touch()

        program = (
            'import sys, time\nfrom pathlib import Path\n'
            'if sys.stdin.read(): sys.exit(2)\n'
            'while not Path("release").exists(): time.sleep(0.02)\n'
            f'sys.stdout.write({expected!r}); sys.stdout.flush()\n'
        )
        try:
            result = run_bounded([sys.executable, '-u', '-c', program], cwd=str(root),
                                 capture_output=True, timeout=timeout, terminate_grace=1,
                                 on_output=live.observe,
                                 on_tick=lambda remaining: live.heartbeat(remaining, timeout, pulse))
        finally:
            live.finish()
        require(result.returncode == 0, 'Synthetic child failed')
        require(len(metrics) >= 2, 'No periodic heartbeat while silent')
        require(bool(activity), 'Real subprocess output did not trigger activity')
        require(result.stdout == expected and result.stderr == '', 'Captured output changed')
        require(dict(live.events) == {'step_start': 1, 'text': 1, 'step_finish': 1},
                'Unexpected JSONL event counts')
        log = (root / 'runtime_acceptance.live.log').read_text(encoding='utf-8')
        require(log.count('[HEARTBEAT]') >= 2 and '[LIVE]' in log,
                'Missing safe supervision or output summary')
        require(payload not in log and 'ses_runtime_fixture' not in log,
                'Live log exposed synthetic payload or session ID')
    print('Offline runtime lifecycle verification passed (no provider calls).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
