#!/usr/bin/env python3
"""
This is opt-in because it makes an additional paid/provider-limited request.
Only the new assistant turn is returned for independent contract verification.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Optional, Sequence

from scripts.src.agent_feedback import feedback_prompt
from scripts.src.live_process_log import LiveProcessLog
from scripts.src.opencode_sessions import (
    SessionIdentityError, extract_json_event_errors, parse_json_events, session_ids,
)
from scripts.src.provider_errors import AgentTurnError, classify_provider_failure
from scripts.src.process_runner import (
    DEFAULT_AGENT_TIMEOUT, DEFAULT_TERMINATE_GRACE, ProcessCancelled, ProcessTimedOut,
    check_cancel, run_bounded,
)

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def repair_agent_turn(
    original_command: Sequence[str], step_id: str, root: Path,
    session_id: str, model: Optional[str], failure: str, *,
    logs_dir: Path, capture_logs: bool,
    timeout: int = DEFAULT_AGENT_TIMEOUT,
    terminate_grace: int = DEFAULT_TERMINATE_GRACE,
    on_activity: Optional[Callable[[], None]] = None,
    on_heartbeat: Optional[Callable[[dict], None]] = None,
    cancel_requested: Optional[Callable[[], bool]] = None,
) -> str:
    """Request one corrected answer in the same session; never accept old output.

    The caller must validate the returned turn using validate_agent_output.
    We never modify tracked files, run git apply, or retry an API failure.
    """
    check_cancel(cancel_requested)
    # Original argv always ends in the user's task prompt.
    if len(original_command) < 4 or original_command[:2] != ["opencode", "run"]:
        raise ValueError("repair requires a configured OpenCode command")
    hint = ANSI.sub("", failure).replace("\n", " ")[:360]
    prompt = (
        "Your immediately preceding HARNESS answer FAILED validation: " + hint + ". "
        "Reinspect the current source where necessary. Emit a single NEW "
        "HARNESS_RESULT_JSON line for this turn, containing reason, inspected_sources, "
        "evidence and metadata. For PATCH_PROPOSED prefer 'edits': a JSON array of "
        "objects with exactly path, old (literal unique current-file text), new. "
        "Escape embedded line breaks inside JSON strings. Do NOT hand-write a unified diff when "
        "using edits; do NOT repeat your prior diff or earlier result markers. "
        "Follow .opencode/agents/PATCH_POLICY.md; do not edit tracked files."
    )
    # Preserve the registered-document inventory and target restrictions in
    # every repair, not just in the initial turn.
    prompt += "\nOriginal task:\n" + original_command[-1] + feedback_prompt(failure)
    cmd = list(original_command[:-1])
    if model:
        cmd += ["--model", model]
    cmd += ["--session", session_id, "--format", "json", prompt]
    print(f"[REPAIR] {step_id}: one additional turn in session {session_id}", flush=True)
    live = LiveProcessLog(step_id, jsonl=True,
                          logs_dir=logs_dir if capture_logs else None, phase="repair",
                          on_activity=on_activity)
    try:
        proc = run_bounded(cmd, cwd=str(root), capture_output=True,
                           timeout=timeout, terminate_grace=terminate_grace,
                           on_output=live.observe,
                           **({"on_tick": lambda remaining: live.heartbeat(remaining, timeout, on_heartbeat)}
                              if on_heartbeat is not None else {}),
                           **({"cancel_requested": cancel_requested} if cancel_requested is not None else {}))
    except (ProcessTimedOut, ProcessCancelled) as exc:
        # Retain assistant text and diagnostic events, never raw tool output.
        _, partial_text = parse_json_events(exc.stdout)
        diagnostics = ANSI.sub("", exc.stderr)
        errors = extract_json_event_errors(exc.stdout)
        if capture_logs:
            logs_dir.mkdir(parents=True, exist_ok=True)
            with (logs_dir / f"{step_id}.log").open("a", encoding="utf-8") as log:
                label = "CANCELLED" if isinstance(exc, ProcessCancelled) else "TIMEOUT"
                log.write(f"\n--- REPAIR {label} ---\n" + ANSI.sub("", partial_text))
                log.write("\n" + diagnostics + "\n" + errors + "\n")
        raise
    finally:
        live.finish()
    ids = session_ids(proc.stdout or "")
    _, new_text = parse_json_events(proc.stdout or "")
    diagnostics = ANSI.sub("", proc.stderr or "")
    events_error = extract_json_event_errors(proc.stdout or "")
    if events_error:
        diagnostics = diagnostics.rstrip() + "\n" + events_error
    if capture_logs:
        logs_dir.mkdir(parents=True, exist_ok=True)
        with (logs_dir / f"{step_id}.log").open("a", encoding="utf-8") as log:
            log.write("\n--- ONE-TURN REPAIR ---\n" + ANSI.sub("", new_text))
            if diagnostics.strip():
                log.write("\n--- REPAIR STDERR ---\n" + diagnostics.strip() + "\n")
    if new_text.strip():
        print(ANSI.sub("", new_text))
    if diagnostics.strip():
        print("[REPAIR] " + diagnostics.strip()[:500])
    if ids and ids != {session_id}:
        raise SessionIdentityError("repair returned a different OpenCode session or ambiguous session IDs")
    if proc.returncode or events_error:
        reason = classify_provider_failure(diagnostics) or (
            "opencode-error-event" if events_error else f"exit-code-{proc.returncode}")
        raise AgentTurnError(reason)
    check_cancel(cancel_requested)
    return new_text
