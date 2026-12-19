#!/usr/bin/env python3
"""
Deterministic, state-tracked documentation harness orchestrator for FLC-IEC61131-7.

Lifecycle per step:
    PENDING -> RUNNING -> SUCCEEDED | FAILED | SKIPPED

Persists an auditable JSON manifest (default: output/harness_state.json) so runs
can be inspected, filtered, dry-run, or resumed without mutating tracked files.
Under the P1 patch-first policy, OpenCode subagents run read-only and any
unified diff emitted on stdout is captured into output/proposed_patches/.

Usage examples:
    python3 run_all_agents.py
    python3 run_all_agents.py --list-steps
    python3 run_all_agents.py --dry-run
    python3 run_all_agents.py --skip-opencode --skip-thesis
    python3 run_all_agents.py --only general_statistics,generate_diagrams,validate_docs
    python3 run_all_agents.py --resume
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

from scripts.src.agent_edits import build_patch_from_edits
from scripts.src.agent_feedback import feedback_prompt, require_iteration_feedback, result_markers
from scripts.src.agent_repair import repair_agent_turn
from scripts.src.document_evidence import (
    METRICS_TARGETS, report_path, require_current_evidence, require_gap_response, resolve_targets,
    step_token, validate_inspected_sources,
)
from scripts.src.document_targets import DocumentTarget, get_document_target
from scripts.src.document_target_audit import audit_target_proposal, proposal_path, write_target_audit
from scripts.src.document_proposals import (
    begin_proposal_attempt, record_path as proposal_record_path, store_document_proposal,
)
from scripts.src.audit_module_documentation import audit_module
from scripts.src.evidence_requests import normalize_request, register_requests
from scripts.src.execution_state import atomic_write_json, new_run_id, run_manifest_path
from scripts.src.live_process_log import LiveProcessLog
from scripts.src.run_cancellation import cancellation_requested
from scripts.src.workspace_lock import WorkspaceBusyError, WorkspaceLockError, workspace_lock
from scripts.src.opencode_sessions import (
    CONTINUE_PROMPT, SessionCheckpointObserver, SessionIdentityError, SessionStore,
    extract_json_event_errors, parse_json_events, repository_digest, session_ids,
)
from scripts.src.provider_errors import AgentTurnError, classify_provider_failure
from scripts.src.process_runner import (
    DEFAULT_AGENT_TIMEOUT, DEFAULT_STEP_TIMEOUT, DEFAULT_TERMINATE_GRACE,
    TIMEOUT_EXIT_CODE, CANCEL_EXIT_CODE, ProcessCancelled, ProcessTimedOut,
    check_cancel, positive_seconds, run_bounded,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_STATE_FILE = ROOT / "output" / "harness_state.json"
DEFAULT_LOGS_DIR = ROOT / "output" / "harness_logs"
DEFAULT_PATCHES_DIR = ROOT / "output" / "proposed_patches"

# OpenCode can emit ANSI styling even with NO_COLOR=1 / TERM=dumb.
# Sanitize only presentation and human-readable logs, never the agent's raw
# stdout used to parse HARNESS_RESULT_JSON and verify a proposed patch.
ANSI_CSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
ANSI_OSC = re.compile(r"\x1b][^\x07\x1b]*(?:\x07|\x1b\\)")


def clean_terminal_output(value: str) -> str:
    """Remove ANSI escape sequences and nonprinting terminal control chars."""
    cleaned = ANSI_OSC.sub("", ANSI_CSI.sub("", value))
    return cleaned.replace("\r\n", "\n").replace("\r", "\n")


# Current refactored compiler.* modules plus the test simulation harness.
SOURCE_FIRST_MODULES = frozenset({"compiler", "lexer", "parser", "ast", "generator", "repository"})

DEFAULT_MODULES: Sequence[str] = (
    "compiler",
    "lexer",
    "parser",
    "ast",
    "generator",
    "repository",
    "simulation",
)


class StepState(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"
    SKIPPED = "SKIPPED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


FAILURE_STATES = {StepState.FAILED, StepState.TIMED_OUT,
                  StepState.CANCELLED, StepState.INTERRUPTED}
TERMINAL_STATES = FAILURE_STATES | {StepState.SUCCEEDED, StepState.SKIPPED,
                                    StepState.REVIEW_REQUIRED}
ALLOWED_TRANSITIONS: Dict[StepState, Set[StepState]] = {
    StepState.PENDING: {StepState.RUNNING, StepState.SKIPPED, StepState.INTERRUPTED, StepState.FAILED, StepState.CANCELLED},
    StepState.RUNNING: TERMINAL_STATES,
    **{state: set() for state in TERMINAL_STATES},
}


@dataclass(frozen=True)
class StepSpec:
    step_id: str
    description: str
    command: List[str]
    kind: str
    blocking: bool = True
    opencode_command: Optional[str] = None
    opencode_args: List[str] = field(default_factory=list)
    document_target_id: Optional[str] = None


@dataclass
class StepRecord:
    step_id: str
    description: str
    kind: str
    blocking: bool
    command: List[str]
    state: StepState = StepState.PENDING
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_sec: Optional[float] = None
    returncode: Optional[int] = None
    reason: Optional[str] = None
    log_file: Optional[str] = None
    proposed_patch_file: Optional[str] = None
    agent_outcome: Optional[str] = None
    agent_reason: Optional[str] = None
    inspected_sources: List[str] = field(default_factory=list)
    evidence: List[dict] = field(default_factory=list)
    evidence_request_ids: List[str] = field(default_factory=list)
    opencode_session_id: Optional[str] = None
    resumed_session: bool = False

    document_audit_status: Optional[str] = None
    live_log_file: Optional[str] = None
    last_activity_at: Optional[str] = None
    heartbeat: Optional[dict] = None
    resumed_from_run_id: Optional[str] = None
    document_target_id: Optional[str] = None
    document_proposal_id: Optional[str] = None
    document_proposal_file: Optional[str] = None

    # Runtime-only hooks: excluded from manifest serialization via leading underscore.
    _checkpoint: Optional[Callable[[], None]] = field(
        default=None, init=False, repr=False, compare=False
    )
    _last_activity_checkpoint: float = field(
        default=float("-inf"), init=False, repr=False, compare=False
    )

    def set_checkpoint(self, fn: Optional[Callable[[], None]]) -> None:
        self._checkpoint = fn

    def note_activity(self) -> None:
        self.last_activity_at = utc_now_iso()
        now = time.monotonic()
        if self._checkpoint is not None and now - self._last_activity_checkpoint >= 1:
            self._checkpoint()
            self._last_activity_checkpoint = now

    def note_heartbeat(self, metrics: dict) -> None:
        # Do not touch last_activity_at: this is the supervisor, not the agent.
        self.heartbeat = {**metrics, "at": utc_now_iso()}
        if self._checkpoint is not None:
            self._checkpoint()

    def transition_to(
            self,
            new_state: StepState,
            *,
            reason: Optional[str] = None,
            returncode: Optional[int] = None,
            duration_sec: Optional[float] = None,
    ) -> None:
        if new_state not in ALLOWED_TRANSITIONS[self.state]:
            raise ValueError(
                f"Invalid state transition for '{self.step_id}': "
                f"{self.state.value} -> {new_state.value}"
            )
        now = utc_now_iso()
        if new_state == StepState.RUNNING:
            self.started_at = now
        elif new_state in TERMINAL_STATES:
            if self.started_at is None:
                self.started_at = now
            self.finished_at = now
        self.state = new_state
        if reason is not None:
            self.reason = reason
        if returncode is not None:
            self.returncode = returncode
        if duration_sec is not None:
            self.duration_sec = round(duration_sec, 3)
        if new_state == StepState.RUNNING and self._checkpoint is not None:
            self._checkpoint()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_opencode_argv(
        opencode_cmd: str,
        opencode_args: Sequence[str],
        mode: str,
) -> List[str]:
    """Build a headless OpenCode invocation without slash-command expansion.

    OpenCode 2.x does not reliably expand /commands in `opencode run`, and
    some versions reject `--command`. Resolve the configured agent/template
    locally and submit the expanded prompt using the supported `--agent` flag.
    The legacy mode selector remains accepted for CLI compatibility.
    """
    if mode not in {"slash", "command"}:
        raise ValueError(f"Unsupported OpenCode invocation mode: {mode}")
    config_path = ROOT / "opencode.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    entry = config.get("command", {}).get(opencode_cmd)
    if not isinstance(entry, dict):
        raise ValueError(f"OpenCode command is not configured: {opencode_cmd}")
    agent, template = entry.get("agent"), entry.get("template")
    if (not isinstance(agent, str) or not agent.strip()
            or agent not in config.get("agent", {})
            or not isinstance(template, str) or not template.strip()):
        raise ValueError(f"Invalid OpenCode agent/template for: {opencode_cmd}")
    arguments = " ".join(opencode_args)
    if "$ARGUMENTS" in template:
        prompt = template.replace("$ARGUMENTS", arguments)
    else:
        prompt = template + ("\n\n" + arguments if arguments else "")
    prompt += ("\n\nFollow .opencode/agents/PATCH_POLICY.md. "
               "Emit exactly one HARNESS_RESULT_JSON line. For PATCH_PROPOSED, "
               "prefer exact JSON edits (path, old, new); no raw diff when "
               "edits are present. Do not edit tracked files.")
    return ["opencode", "run", "--agent", agent, prompt]


def build_pipeline(
        modules: Sequence[str],
        opencode_mode: str = "slash",
        source_first_docs: bool = False,
) -> List[StepSpec]:
    if source_first_docs:
        unsupported = sorted(set(modules) - SOURCE_FIRST_MODULES)
        if unsupported:
            raise ValueError("Unsupported source-first modules: " + ", ".join(unsupported))
    steps: List[StepSpec] = [StepSpec(
        step_id="general_statistics",
        description="Generate consolidated compiler.* inventory statistics",
        command=["python3", "scripts/src/generate_general_statistics.py"],
        kind="script",
        blocking=True,
    ), StepSpec(
        step_id="generate_diagrams",
        description="Generate reviewable Mermaid candidates under output/diagram_candidates/",
        command=["python3", "scripts/src/generate_diagrams.py", "all"],
        kind="script",
        blocking=True,
    ), StepSpec(
        step_id="documentation_inventory",
        description="Inventory stale code paths and build commands before documentation proposals",
        command=["python3", "scripts/src/audit_documentation_evidence.py"],
        kind="script",
        blocking=True,
    )]

    for pkg in modules:
        clean_pkg = pkg.strip()
        if not clean_pkg:
            continue
        if source_first_docs:
            steps.append(StepSpec(
                step_id=f"module_evidence_{clean_pkg}",
                description=f"Extract source-only module evidence for {clean_pkg}",
                command=["python3", "scripts/src/extract_module_evidence.py", "--modules", clean_pkg],
                kind="script", blocking=True,
            ))
        if source_first_docs:
            steps.append(StepSpec(
                step_id=f"docs_source_first_{clean_pkg}",
                description=f"Resolve requests, rebuild and independently audit {clean_pkg}",
                command=["python3", "scripts/src/source_first_workflow.py", "--module", clean_pkg],
                kind="source_first", blocking=True,
            ))

        steps.append(
            StepSpec(
                step_id=f"docs_update_{clean_pkg}",
                description=f"Propose module documentation patch for {clean_pkg}",
                command=build_opencode_argv("docs-update", [clean_pkg], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="docs-update",
                opencode_args=[clean_pkg],
            )
        )
        if source_first_docs:
            steps.append(StepSpec(
                step_id=f"docs_audit_{clean_pkg}",
                description=f"Independently audit source-first documentation for {clean_pkg}",
                command=["audit_module", clean_pkg], kind="audit", blocking=True,
            ))

    steps.extend(
        [
            StepSpec(
                step_id="synthesize_context",
                description="Synthesize existing documentation (proposals remain unapproved)",
                command=["python3", "scripts/src/synthesize_thesis_context.py"],
                kind="script",
                blocking=True,
            ),
            StepSpec(
                step_id="harness_documentation",
                description="Audit and propose HARNESS documentation and chapter 09",
                command=build_opencode_argv("harness-update", [], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="harness-update",
                opencode_args=[],
            ),
            StepSpec(
                step_id="readme_update",
                description="Propose README.md patch via readme-writer",
                command=build_opencode_argv("readme-update", [], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="readme-update",
                opencode_args=[],
            ),
            StepSpec(
                step_id="thesis_update",
                description="Audit thesis chapters and propose evidence-backed chapter patches",
                command=build_opencode_argv("thesis-build", ["all"], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="thesis-build",
                opencode_args=["all"],
            ),
            StepSpec(
                step_id="javadoc_inventory",
                description="Inventory handwritten Java/test Javadocs and Parser.y semantic actions",
                command=["python3", "scripts/src/audit_javadocs.py"],
                kind="script",
                blocking=True,
            ),
            StepSpec(
                step_id="javadoc_audit",
                description="Run read-only Javadoc audit via javadoc-updater",
                command=build_opencode_argv("javadoc-audit", [], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="javadoc-audit",
                opencode_args=[],
            ),
            StepSpec(
                step_id="javadoc_fix",
                description="Propose Javadoc repairs for handwritten Java and test sources",
                command=build_opencode_argv("javadoc-fix", [], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="javadoc-fix",
                opencode_args=[],
            ),
            StepSpec(
                step_id="parser_actions_audit",
                description="Audit Parser.y semantic actions and propose internal Javadoc comments",
                command=build_opencode_argv("parser-actions-audit", [], opencode_mode),
                kind="opencode",
                blocking=False,
                opencode_command="parser-actions-audit",
                opencode_args=[],
            ),
            StepSpec(
                step_id="validate_docs",
                description="Validate the current, approved documentation and Mermaid artifacts",
                command=["python3", "scripts/src/validate_docs.py"],
                kind="script",
                blocking=True,
            ),
            StepSpec(
                step_id="build_thesis",
                description="Compile the approved thesis only when no proposal is pending",
                command=["bash", "scripts/src/build_thesis.sh"],
                kind="script",
                blocking=True,
            ),
        ]
    )

    return steps


def build_document_pipeline(targets: Sequence[DocumentTarget]) -> List[StepSpec]:
    """Plan targeted work without implicitly invoking the legacy global pipeline."""
    steps = []
    for target in targets:
        token = step_token(target)
        steps.append(StepSpec(
            step_id=f"document_evidence_{token}",
            description=f"Collect evidence and audit current {target.path.as_posix()}",
            command=["python3", "scripts/src/document_evidence.py", "--target", target.target_id],
            kind="script", document_target_id=target.target_id,
        ))
        if target.agent is not None:
            prompt = (
                f"REGISTERED DOCUMENT MODE. Update ONLY {target.path.as_posix()} (target {target.target_id}). "
                f"Read {report_path(target).as_posix()} first. This report is the exhaustive evidence inventory. "
                "Inspect the target and only relevant listed sources with a non-null sha256. "
                "For inspected_sources and evidence paths, use exact repository-relative file paths from "
                "that set, plus the target and this report; include the target and only files actually inspected. "
                "Do not read other generated output, old session artifacts, unlisted files or missing sources. "
                "Do not regenerate global inventories, run legacy evidence workflows or repository-wide "
                "validation/formatting; the Harness independently audits the proposed candidate. "
                "Registered document mode overrides legacy agent workflow instructions, not patch safety rules. "
                "Preserve valid content and verified references; do not invent claims, metrics or citations. "
                "Follow .opencode/agents/PATCH_POLICY.md. Emit exactly one HARNESS_RESULT_JSON line. "
                "For PATCH_PROPOSED, prefer exact JSON edits (path, old, new); no raw diff when edits "
                "are present. Do not modify tracked files or propose changes to any other path. "
                "Check for missing measurements, figures and explicit gaps in findings. Reuse current reviewed "
                "evidence where available. Otherwise include evidence_requests in HARNESS_RESULT_JSON per "
                ".opencode/agents/EVIDENCE_REQUEST_POLICY.md. Use DIAGRAM_REQUEST for a missing view, "
                "METRIC_REQUEST for missing data (java_file_count_by_package also generates a chart). "
                f"Use requested_by={target.agent} and only inspected listed implementation sources. "
                "Return BLOCKED with requests for essential gaps, NO_CHANGES for requests alone, or "
                "PATCH_PROPOSED with requests for independent improvements. Never publish placeholders."
            )
            if target.target_id in METRICS_TARGETS:
                prompt += (
                    " Read and cite the required listed output/evidence/stats_general.json in "
                    "inspected_sources and evidence. Interpret only measurements relevant to this chapter. "
                    "Keep the full quantitative analysis in chapters 07, 08 and 10. Preserve the measurement "
                    "scope and distinguish a dated experimental run from a regenerated inventory."
                )
            steps.append(StepSpec(
                step_id=f"document_update_{token}",
                description=f"Propose a patch for {target.path.as_posix()} only",
                command=["opencode", "run", "--agent", target.agent, prompt],
                kind="opencode", blocking=False, document_target_id=target.target_id,
            ))
    return steps


def document_coverage_area(target_id: str) -> str:
    category = get_document_target(target_id).category
    return {"project": "readme", "thesis": "thesis"}.get(category, "technical_documentation")


# A completed subprocess is not proof that its functional responsibility was
# fulfilled. Report the independently verified step states for all six areas.
FUNCTIONAL_AREAS = {
    "statistics": ("general_statistics",),
    "diagrams": ("generate_diagrams",),
    "technical_documentation": ("documentation_inventory", "harness_documentation",
                                "docs_update_", "module_evidence_", "docs_source_first_"),
    "readme": ("readme_update",),
    "thesis": ("thesis_update",),
    "javadocs_and_parser_actions": ("javadoc_inventory", "javadoc_audit", "javadoc_fix", "parser_actions_audit"),
}


def functional_coverage(records: Sequence[StepRecord]) -> dict:
    """Summarize execution coverage, not semantic correctness of generated prose."""
    coverage = {}
    for area, prefixes in FUNCTIONAL_AREAS.items():
        matched = [rec for rec in records if (
            document_coverage_area(rec.document_target_id) == area if rec.document_target_id else any(
                rec.step_id == prefix or
                (prefix.endswith("_") and rec.step_id.startswith(prefix))
                for prefix in prefixes
            )
        )]
        states = {rec.step_id: rec.state.value for rec in matched}
        if not matched:
            status = "NOT_CONFIGURED"
        elif any(rec.state in FAILURE_STATES for rec in matched):
            status = "FAILED"
        elif any(rec.state == StepState.REVIEW_REQUIRED for rec in matched):
            status = "REVIEW_REQUIRED"
        elif all(rec.state == StepState.SUCCEEDED for rec in matched):
            status = "EXECUTED"
        else:
            status = "INCOMPLETE"
        coverage[area] = {"status": status, "steps": states}
    return coverage


def extract_unified_diff(output_text: str) -> Optional[str]:
    """Extract unified diff content if an OpenCode agent emitted a patch."""
    match = re.search(r"(^diff --git a/.+)", output_text, flags=re.MULTILINE | re.DOTALL)
    if not match:
        return None
    diff_body = match.group(1)
    diff_body = re.sub(r"\n```\s*$", "\n", diff_body)
    if not diff_body.endswith("\n"):
        diff_body += "\n"
    return diff_body


AGENT_RESULT_PREFIX = "HARNESS_RESULT_JSON:"
AGENT_OUTCOMES = {"NO_CHANGES", "PATCH_PROPOSED", "BLOCKED"}
PATCH_METADATA_FIELDS = (
    "id", "objective", "motivation", "scope", "changes",
    "risks", "validation", "dependencies",
)


def validate_agent_output(output_text: str, repo_root: Path) -> dict:
    """Validate an agent's explicit result and return its evidence and patch.

    This checks structural evidence, not the truth of natural-language claims.
    A Git dry-run never applies or commits an agent's proposed changes.
    """
    markers = result_markers(output_text, AGENT_RESULT_PREFIX)
    try:
        report = json.loads(markers[0])
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid agent JSON: {exc}") from exc
    if not isinstance(report, dict) or report.get("outcome") not in AGENT_OUTCOMES:
        raise ValueError("agent outcome must be NO_CHANGES, PATCH_PROPOSED or BLOCKED")
    if not isinstance(report.get("reason"), str) or not report["reason"].strip():
        raise ValueError("agent result must explain its reason")

    outcome = report["outcome"]
    patch = extract_unified_diff(output_text)
    edits = report.get("edits")
    if edits is not None:
        if outcome != "PATCH_PROPOSED" or patch:
            raise ValueError("structured edits require PATCH_PROPOSED and no raw diff")
        patch = build_patch_from_edits(edits, repo_root)
    proposed_requests = report.get("evidence_requests", [])
    if not isinstance(proposed_requests, list) or len(proposed_requests) > 100:
        raise ValueError("evidence_requests must be a list of at most 100 requests")
    try:
        for proposal in proposed_requests:
            normalize_request(repo_root, proposal)  # No registration or side effects.
    except (TypeError, KeyError) as exc:
        raise ValueError("Invalid evidence request field type") from exc
    if outcome == "BLOCKED" and not proposed_requests:
        if patch:
            raise ValueError("BLOCKED result cannot include a patch")
        return {"outcome": outcome, "reason": report["reason"], "inspected_sources": [], "evidence": [], "patch": None, "evidence_requests": []}

    paths = report.get("inspected_sources")
    evidence = report.get("evidence")
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) for p in paths):
        raise ValueError("inspected_sources must list at least one source path")
    if not isinstance(evidence, list) or not evidence:
        raise ValueError("evidence must contain at least one cited finding")
    base = repo_root.resolve()
    for path in paths:
        source = (base / path).resolve()
        if source == base or base not in source.parents or not source.is_file():
            raise ValueError(f"inspected source is missing or outside repository: {path}")
    for item in evidence:
        if not isinstance(item, dict) or item.get("path") not in paths or not isinstance(item.get("detail"), str) or not item["detail"].strip():
            raise ValueError("each evidence entry needs an inspected path and explanation")

    for proposal in proposed_requests:
        if any(source not in paths for source in proposal["source_files"]):
            raise ValueError("Evidence request sources must be among inspected_sources")
    if edits is not None:
        for edit in edits:
            if edit["path"] not in paths:
                raise ValueError("structured edit path must be among inspected_sources")
    if outcome in {"NO_CHANGES", "BLOCKED"}:
        if patch:
            raise ValueError(f"{outcome} result cannot include a patch")
    else:
        metadata = report.get("metadata")
        if not isinstance(metadata, dict) or any(
                not isinstance(metadata.get(key), str) or not metadata[key].strip()
                for key in PATCH_METADATA_FIELDS
        ):
            raise ValueError("PATCH_PROPOSED requires all patch metadata fields")
        if not patch:
            raise ValueError("PATCH_PROPOSED requires a unified diff or structured edits")
        result = subprocess.run(
            ["git", "apply", "--check", "--whitespace=error", "-"],
            cwd=str(base), input=patch, text=True, capture_output=True,
        )
        if result.returncode:
            raise ValueError("proposed patch does not apply: " +
                             (result.stderr or result.stdout).strip()[:400])
    validated = {"outcome": outcome, "reason": report["reason"],
                 "inspected_sources": paths, "evidence": evidence, "patch": patch,
                 "evidence_requests": proposed_requests}
    if validated["outcome"] == "PATCH_PROPOSED":
        validated["metadata"] = {key: report["metadata"][key] for key in PATCH_METADATA_FIELDS}
    return validated



def load_previous_succeeded(state_file: Path) -> Dict[str, StepRecord]:
    if not state_file.exists():
        return {}
    try:
        payload = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    recovered: Dict[str, StepRecord] = {}
    for item in payload.get("steps", []):
        if item.get("state") == StepState.SUCCEEDED.value and "step_id" in item:
            rec = StepRecord(
                step_id=item["step_id"],
                description=item.get("description", ""),
                kind=item.get("kind", "script"),
                blocking=bool(item.get("blocking", True)),
                command=list(item.get("command", [])),
                state=StepState.SUCCEEDED,
                started_at=item.get("started_at"),
                finished_at=item.get("finished_at"),
                duration_sec=item.get("duration_sec"),
                returncode=item.get("returncode", 0),
                reason=item.get("reason") or "resumed-from-previous-run",
                log_file=item.get("log_file"),
                proposed_patch_file=item.get("proposed_patch_file"),
                agent_outcome=item.get("agent_outcome"),
                agent_reason=item.get("agent_reason"),
                inspected_sources=list(item.get("inspected_sources") or []),
                evidence=list(item.get("evidence") or []),
                evidence_request_ids=list(item.get("evidence_request_ids") or []),
                opencode_session_id=item.get("opencode_session_id"),
                resumed_session=bool(item.get("resumed_session", False)),
                document_audit_status=item.get("document_audit_status"),
                live_log_file=item.get("live_log_file"),
                last_activity_at=item.get("last_activity_at"),
                heartbeat=item.get("heartbeat"),
                resumed_from_run_id=item.get("resumed_from_run_id") or payload.get("run_id"),
            )
            recovered[rec.step_id] = rec
    return recovered


def persist_manifest(
        state_file: Path,
        run_id: str,
        started_at: str,
        opencode_available: bool,
        records: Sequence[StepRecord],
        *, run_status: Optional[str] = None,
) -> None:
    counts = {s.value: 0 for s in StepState}
    for rec in records:
        counts[rec.state.value] += 1
    now = utc_now_iso()
    current = next((rec.step_id for rec in records if rec.state == StepState.RUNNING), None)
    status = run_status or "RUNNING"
    activity = [rec.last_activity_at for rec in records
                if rec.last_activity_at and not rec.resumed_from_run_id]
    archive = run_manifest_path(state_file, run_id)

    manifest = {
        "schema_version": 2,
        "run_id": run_id,
        "run_status": status,
        "current_step": current,
        "started_at": started_at,
        "updated_at": now,
        "finished_at": now if status != "RUNNING" else None,
        "last_activity_at": max(activity, default=None),
        "archive_file": str(archive.relative_to(ROOT) if archive.is_relative_to(ROOT) else archive),
        "repo_root": str(ROOT),
        "opencode_available": opencode_available,
        "summary": counts,
        "functional_coverage": functional_coverage(records),
        "review_required": any(rec.agent_outcome == "PATCH_PROPOSED" or
                               rec.state == StepState.REVIEW_REQUIRED or
                               rec.proposed_patch_file for rec in records),
        "steps": [
            {
                **{f.name: getattr(rec, f.name) for f in fields(rec) if not f.name.startswith("_")},
                "state": rec.state.value,
            }
            for rec in records
        ],
    }
    # Each file is atomic; the archive remains authoritative for that run if
    # the process stops between the two replacements.
    atomic_write_json(archive, manifest)
    atomic_write_json(state_file, manifest)


def run_source_first_audit(spec: StepSpec, rec: StepRecord,
                           *, agent_record: Optional[StepRecord] = None) -> None:
    """Refresh new evidence, then audit deterministic and current agent candidates."""
    from scripts.src.evidence_requests import list_requests
    module = spec.step_id.removeprefix("docs_audit_")
    rec.transition_to(StepState.RUNNING)
    started = time.monotonic()
    try:
        agent_status = None
        if agent_record is not None and agent_record.state == StepState.SUCCEEDED:
            from scripts.src.source_first_workflow import run_module
            from scripts.src.document_proposal_audit import safe_file, write_agent_audit
            if agent_record.evidence_request_ids:
                refreshed = run_module(ROOT, module)
                if refreshed["status"] == "BLOCKED":
                    raise ValueError("Post-agent evidence rebuild is blocked")
            proposal = None
            if agent_record.agent_outcome == "PATCH_PROPOSED":
                if not agent_record.proposed_patch_file:
                    raise ValueError("Current agent proposal is missing")
                proposal = safe_file(ROOT, agent_record.proposed_patch_file).read_text(encoding="utf-8")
            if agent_record.agent_outcome in {"PATCH_PROPOSED", "NO_CHANGES"}:
                agent_status = write_agent_audit(ROOT, module, proposal)["status"]
        result = audit_module(ROOT, module)
        if not isinstance(result, dict):
            raise ValueError("0046 auditor must return a JSON dict")
        status = next((result[k] for k in ("status", "outcome", "audit_status", "state")
                       if result.get(k) is not None), None)
        if status not in {"EVIDENCE_VALIDATED", "REVIEW_REQUIRED", "BLOCKED"}:
            raise ValueError("Unknown independent documentation audit status: " + repr(status))
        report_name = next((result[k] for k in ("audit_path", "report_path", "audit_file")
                            if result.get(k)), None)
        if report_name is not None:
            if not isinstance(report_name, (str, Path)):
                raise ValueError("Invalid independent audit report path")
            candidate = ROOT / report_name
            if candidate.is_symlink():
                raise ValueError("Unsafe independent audit report symlink")
            path = candidate.resolve()
            out = (ROOT / "output").resolve()
            if not path.is_relative_to(out) or not path.is_file():
                raise ValueError("Independent audit report missing or outside output/")
            saved = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(saved, dict):
                raise ValueError("Stored audit is not a dictionary")
            saved_status = next((saved[k] for k in ("status", "outcome", "audit_status", "state")
                                 if saved.get(k) is not None), None)
            if saved_status != status:
                raise ValueError("Independent audit disagrees with stored audit status")
            for key in saved.keys() & result.keys():
                if key not in {"audit_path", "report_path", "audit_file"} and saved[key] != result[key]:
                    raise ValueError("Independent audit disagrees with stored audit: " + key)
        comparison = ROOT / "output/document_drafts" / (module + ".comparison.json")
        if comparison.is_symlink():
            raise ValueError("Unsafe document comparison symlink")
        lost = []
        if comparison.is_file():
            lost = json.loads(comparison.read_text(encoding="utf-8")).get("possibly_lost_sections", [])
        pending = any(req.get("module") == module and req.get("status") != "FULFILLED"
                      for req in list_requests(ROOT))
        if agent_status == "BLOCKED":
            status = "BLOCKED"
        elif status == "EVIDENCE_VALIDATED" and (lost or pending or agent_status == "REVIEW_REQUIRED"):
            status = "REVIEW_REQUIRED"
        rec.document_audit_status = status
        if status == "BLOCKED":
            rec.transition_to(StepState.FAILED, reason="document-evidence-blocked",
                              returncode=1, duration_sec=time.monotonic()-started)
        elif status == "REVIEW_REQUIRED":
            rec.transition_to(StepState.REVIEW_REQUIRED, reason="pending-evidence-review",
                              returncode=0, duration_sec=time.monotonic()-started)
        else:
            rec.transition_to(StepState.SUCCEEDED, reason="evidence-validated",
                              returncode=0, duration_sec=time.monotonic()-started)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        rec.document_audit_status = "BLOCKED"
        rec.transition_to(StepState.FAILED, reason="document-audit-error: " + str(exc),
                          returncode=1, duration_sec=time.monotonic()-started)
    print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")


def execute_step(
        spec: StepSpec,
        rec: StepRecord,
        *,
        logs_dir: Path,
        patches_dir: Path,
        capture_logs: bool,
        session_store: Optional[SessionStore] = None,
        model_override: Optional[str] = None,
        repair_invalid_result: bool = False,
        iteration_feedback: Optional[dict] = None,
        jsonl_output: bool = False,
        agent_record: Optional[StepRecord] = None,
        agent_timeout: int = DEFAULT_AGENT_TIMEOUT,
        step_timeout: int = DEFAULT_STEP_TIMEOUT,
        terminate_grace: int = DEFAULT_TERMINATE_GRACE,
        cancel_requested: Optional[Callable[[], bool]] = None,
        run_id: Optional[str] = None,
) -> None:
    check_cancel(cancel_requested)
    if spec.kind == "audit":
        run_source_first_audit(spec, rec, agent_record=agent_record)
        return
    command = list(spec.command)
    snapshot = None
    target = get_document_target(spec.document_target_id) if spec.document_target_id else None
    target_evidence = None
    target_audit = None
    proposal_run_id = (run_id or new_run_id()) if target is not None and spec.kind == "opencode" else None
    use_jsonl = spec.kind == "opencode" and (session_store is not None or jsonl_output or target is not None)
    if spec.kind == "opencode":
        if target is not None:
            try:
                begin_proposal_attempt(ROOT, target, proposal_run_id)
                target_evidence = require_current_evidence(ROOT, target)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                rec.transition_to(StepState.FAILED, reason=f"document-evidence-invalid: {exc}", returncode=1)
                return
        if model_override:
            command = command[:-1] + ["--model", model_override, command[-1]]
        if session_store is not None:
            snapshot = repository_digest(ROOT)
            if snapshot is None:
                print("WARNING: Git snapshot unavailable; session checkpoint disabled", file=sys.stderr)
            else:
                previous = session_store.load(spec.step_id, spec.command, snapshot)
                # An explicit retry belongs to the rejected attempt, not to
                # another checkpoint that happens to use the same task.
                if isinstance(previous, dict) and (
                        iteration_feedback is None
                        or previous["session_id"] == iteration_feedback.get("session_id")):
                    rec.resumed_session = True
                    if previous.get("provisional") is True:
                        print("WARNING: Resuming an early session checkpoint; "
                              "the previous turn did not finish identity reconciliation", file=sys.stderr)
                    rec.opencode_session_id = str(previous["session_id"])
                    continuation = CONTINUE_PROMPT
                    if target is not None:
                        continuation += "\n" + spec.command[-1]
                    if iteration_feedback is None:
                        continuation += feedback_prompt(previous.get("validation_failure"))
                    command = command[:-1] + ["--session", rec.opencode_session_id, continuation]
            if not rec.resumed_session:
                # A newer attempt supersedes any obsolete checkpoint, even if
                # the new process never produces a session ID.
                session_store.invalidate(spec.step_id)
        if iteration_feedback is not None:
            # New session if the previous source/task identity no longer matches.
            # In either case the new turn receives the rejected result diagnostic.
            command[-1] += feedback_prompt(iteration_feedback["reason"])
            print(f"[ITERATE] {spec.step_id}: " +
                  ("compatible session resumed" if rec.resumed_session else "new session with feedback"),
                  flush=True)
    expected_session = rec.opencode_session_id
    session_observer = None
    if session_store is not None and snapshot and use_jsonl:
        def checkpoint_session(sid: Optional[str]) -> None:
            if sid is None:
                session_store.invalidate(spec.step_id)
            else:
                session_store.save(spec.step_id, spec.command, snapshot, sid,
                                   "PAUSED", model_override, provisional=True)
            rec.opencode_session_id = sid

        session_observer = SessionCheckpointObserver(checkpoint_session, expected_session)
    if use_jsonl:
        command = command[:-1] + ["--format", "json", command[-1]]
    print(f"\n{'=' * 68}")
    print(f"[{StepState.RUNNING.value}] {spec.step_id}: {spec.description}")
    print(f"  $ {' '.join(command)}", flush=True)
    if capture_logs:
        rec.live_log_file = str((logs_dir / f"{spec.step_id}.live.log").relative_to(ROOT))
    rec.transition_to(StepState.RUNNING)

    t0 = time.monotonic()
    process_failure = None
    capture = capture_logs or spec.kind == "opencode"
    live = LiveProcessLog(spec.step_id, jsonl=use_jsonl,
                          logs_dir=logs_dir if capture_logs else None,
                          on_activity=rec.note_activity) if capture else None

    def observe_output(stream: str, chunk: bytes) -> None:
        if session_observer is not None:
            session_observer.observe(stream, chunk)
        if live is not None:
            live.observe(stream, chunk)

    try:
        proc = run_bounded(
            command,
            cwd=str(ROOT),
            capture_output=capture,
            timeout=agent_timeout if spec.kind == "opencode" else step_timeout,
            terminate_grace=terminate_grace,
            on_output=observe_output if capture else None,
            cancel_requested=cancel_requested,
            on_tick=(lambda remaining: live.heartbeat(
                remaining, agent_timeout if spec.kind == "opencode" else step_timeout,
                rec.note_heartbeat)) if live is not None else None,
        )
    except (ProcessTimedOut, ProcessCancelled) as exc:
        process_failure = exc
        code = CANCEL_EXIT_CODE if isinstance(exc, ProcessCancelled) else TIMEOUT_EXIT_CODE
        proc = subprocess.CompletedProcess(command, code, exc.stdout, exc.stderr)
    except FileNotFoundError as exc:
        elapsed = time.monotonic() - t0
        if spec.kind == "opencode":
            rec.transition_to(
                StepState.SKIPPED,
                reason=f"opencode-binary-not-found ({exc.filename})",
                duration_sec=elapsed,
            )
            print(f"[{StepState.SKIPPED.value}] {spec.step_id}: {rec.reason}")
            return
        rec.transition_to(
            StepState.FAILED,
            reason=f"executable-not-found ({exc.filename})",
            returncode=127,
            duration_sec=elapsed,
        )
        print(f"[{StepState.FAILED.value}] {spec.step_id}: {rec.reason}")
        return
    finally:
        if live is not None:
            live.finish()

    elapsed = time.monotonic() - t0

    # JSONL carries an explicit session ID and assistant text. Tool event output
    # cannot substitute for HARNESS_RESULT_JSON or provide an unchecked patch.
    agent_stdout = proc.stdout or ""
    session_conflict = False
    json_errors = ""
    if use_jsonl:
        ids = session_ids(agent_stdout)
        session_id, agent_stdout = parse_json_events(agent_stdout)
        session_conflict = len(ids) > 1 or bool(
            expected_session and ids and ids != {expected_session})
        if session_store is not None:
            if session_conflict:
                session_store.invalidate(spec.step_id)
                rec.opencode_session_id = None
            elif snapshot:
                # Missing identity may retain an explicitly resumed session;
                # ambiguous identity must never use that fallback.
                rec.opencode_session_id = session_id or expected_session
                if rec.opencode_session_id:
                    session_store.save(spec.step_id, spec.command, snapshot,
                                       rec.opencode_session_id, "PAUSED", model_override)
                else:
                    session_store.invalidate(spec.step_id)
    # The result contract receives unmodified assistant text, not terminal ANSI
    # cleaning or JSONL tool outputs. Legacy mode retains raw stdout as before.
    display_stdout = clean_terminal_output(agent_stdout)
    display_stderr = clean_terminal_output(proc.stderr or "")
    if use_jsonl:
        # With --format JSON, OpenCode may put the provider failure in a JSONL
        # error event on stdout rather than in stderr. Keep tool output out.
        json_errors = extract_json_event_errors(proc.stdout or "")
        if json_errors:
            display_stderr = "\n".join(
                part for part in (display_stderr.rstrip(), json_errors) if part
            ) + "\n"
        elif proc.returncode and not display_stderr and not display_stdout:
            display_stderr = (
                f"OpenCode exited with code {proc.returncode} without an "
                "error message in its JSON events or stderr.\n"
            )
    if capture_logs or spec.kind == "opencode":
        if display_stdout:
            print(display_stdout, end="" if display_stdout.endswith("\n") else "\n")
        if display_stderr:
            print(display_stderr, end="" if display_stderr.endswith("\n") else "\n", file=sys.stderr)

    if capture_logs:
        combined = display_stdout
        if display_stderr:
            combined += "\n--- STDERR ---\n" + display_stderr
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / f"{spec.step_id}.log"
        log_path.write_text(combined, encoding="utf-8")
        rec.log_file = str(log_path.relative_to(ROOT))

    if process_failure is not None:
        terminal = StepState.CANCELLED if isinstance(process_failure, ProcessCancelled) else StepState.TIMED_OUT
        rec.transition_to(terminal, reason=str(process_failure),
                          returncode=proc.returncode, duration_sec=elapsed)
        print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")
        return

    check_cancel(cancel_requested)
    if spec.kind == "opencode" and (session_conflict or json_errors):
        reason = ("opencode-session-conflict" if session_conflict else
                  classify_provider_failure(display_stderr) or "opencode-error-event")
        rec.transition_to(StepState.FAILED, reason=reason,
                          returncode=proc.returncode or 1, duration_sec=elapsed)
        print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")
        return
    if spec.kind == "opencode" and proc.returncode == 0:
        agent_result: Dict[str, Any] = {}
        try:
            agent_result = validate_agent_output(agent_stdout, ROOT)
            require_gap_response(agent_result, target_evidence)
        except (ValueError, OSError) as exc:
            # At most one explicit repair call. The previous assistant text is
            # never concatenated with the repair turn's result contract.
            if (repair_invalid_result and session_store is not None and snapshot
                    and rec.opencode_session_id):
                try:
                    if target is not None and require_current_evidence(ROOT, target) != target_evidence:
                        raise ValueError("Document evidence changed before repair")
                    repaired = repair_agent_turn(
                        spec.command, spec.step_id, ROOT,
                        rec.opencode_session_id, model_override, str(exc),
                        logs_dir=logs_dir, capture_logs=capture_logs,
                        timeout=agent_timeout, terminate_grace=terminate_grace,
                        on_activity=rec.note_activity,
                        on_heartbeat=rec.note_heartbeat,
                        cancel_requested=cancel_requested,
                    )
                    check_cancel(cancel_requested)
                    agent_result = validate_agent_output(repaired, ROOT)
                    require_gap_response(agent_result, target_evidence)
                except ProcessCancelled as repair_error:
                    rec.transition_to(StepState.CANCELLED, reason=f"repair-{repair_error}",
                                      returncode=CANCEL_EXIT_CODE,
                                      duration_sec=time.monotonic() - t0)
                    print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")
                    return
                except ProcessTimedOut as repair_error:
                    rec.transition_to(StepState.TIMED_OUT,
                                      reason=f"repair-{repair_error}",
                                      returncode=TIMEOUT_EXIT_CODE,
                                      duration_sec=time.monotonic() - t0)
                    print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")
                    return
                except (AgentTurnError, SessionIdentityError) as repair_error:
                    if isinstance(repair_error, SessionIdentityError):
                        session_store.invalidate(spec.step_id)
                        rec.opencode_session_id = None
                        reason = "repair-opencode-session-conflict"
                    else:
                        reason = "repair-" + repair_error.reason
                    rec.transition_to(StepState.FAILED, reason=reason, returncode=1,
                                      duration_sec=time.monotonic() - t0)
                    print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")
                    return
                except (ValueError, OSError, subprocess.SubprocessError) as repair_error:
                    exc = repair_error
                else:
                    exc = None
            if exc is not None:
                failure = f"invalid-agent-result: {exc}"
                if session_store is not None and snapshot and rec.opencode_session_id:
                    session_store.save(spec.step_id, spec.command, snapshot,
                                       rec.opencode_session_id, "PAUSED", model_override,
                                       validation_failure=failure)
                rec.transition_to(StepState.FAILED,
                                  reason=failure,
                                  returncode=1, duration_sec=time.monotonic() - t0)
                print(f"[{StepState.FAILED.value}] {spec.step_id}: {rec.reason}")
                return
        check_cancel(cancel_requested)
        if target is not None:
            try:
                if require_current_evidence(ROOT, target) != target_evidence:
                    raise ValueError("Document evidence changed during the agent turn")
                requests = agent_result["evidence_requests"]
                if any(req["requested_by"] != target.agent for req in requests):
                    raise ValueError("Evidence request actor does not match the document agent")
                if requests or agent_result["outcome"] != "BLOCKED":
                    validate_inspected_sources(target, target_evidence, agent_result["inspected_sources"])
                if agent_result["outcome"] == "PATCH_PROPOSED":
                    report = audit_target_proposal(ROOT, target, agent_result["patch"],
                                                   expected_evidence=target_evidence)
                    check_cancel(cancel_requested)
                    write_target_audit(ROOT, target, report)
                    rec.document_audit_status = report["status"]
                    target_audit = report
                    if report["status"] == "BLOCKED":
                        rec.transition_to(StepState.FAILED, reason="document-proposal-audit-blocked",
                                          returncode=1, duration_sec=time.monotonic() - t0)
                        return
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                rec.transition_to(StepState.FAILED, reason=f"document-scope-invalid: {exc}",
                                  returncode=1, duration_sec=time.monotonic() - t0)
                return
            check_cancel(cancel_requested)
        elapsed = time.monotonic() - t0
        rec.agent_outcome = agent_result["outcome"]
        rec.agent_reason = agent_result.get("reason")
        rec.inspected_sources = agent_result["inspected_sources"]
        rec.evidence = agent_result["evidence"]
        if agent_result.get("evidence_requests", []):
            try:
                registered = register_requests(ROOT, agent_result["evidence_requests"])
                rec.evidence_request_ids = [item["id"] for item in registered]
                if target is not None or spec.step_id == "thesis_update":
                    from scripts.src.resolve_evidence_requests import resolve_document_requests
                    for item in resolve_document_requests(ROOT, registered):
                        detail = f"{item['id']} {item['subject']}: {item['status']}"
                        rec.agent_reason += "\n" + detail
                        print(f"  -> {detail}")
            except (ValueError, OSError) as exc:
                rec.transition_to(StepState.FAILED,
                                  reason=f"evidence-request-rejected: {exc}",
                                  returncode=1, duration_sec=elapsed)
                print(f"[{StepState.FAILED.value}] {spec.step_id}: {rec.reason}")
                return
            print(f"  -> Registered {len(registered)} source-bound evidence requests")
        if rec.agent_outcome == "BLOCKED":
            rec.transition_to(StepState.FAILED, reason="agent-blocked: " + agent_result["reason"],
                              returncode=1, duration_sec=time.monotonic() - t0)
            print(f"[{StepState.FAILED.value}] {spec.step_id}: {rec.reason}")
            return
        if rec.agent_outcome == "PATCH_PROPOSED":
            if target is not None:
                try:
                    check_cancel(cancel_requested)
                    # Requests belong to the run registry, never to the publishable patch.
                    proposal = {k: v for k, v in agent_result.items() if k != "evidence_requests"}
                    bundle = store_document_proposal(ROOT, target, proposal_run_id,
                                                     proposal, target_evidence, target_audit,
                                                     cancel_requested=cancel_requested)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    rec.agent_outcome = None
                    rec.transition_to(StepState.FAILED, reason=f"document-proposal-storage-invalid: {exc}",
                                      returncode=1, duration_sec=time.monotonic() - t0)
                    return
                rec.document_proposal_id = bundle["proposal_id"]
                rec.document_proposal_file = proposal_record_path(target).as_posix()
                rec.proposed_patch_file = proposal_path(target).as_posix()
            else:
                patches_dir.mkdir(parents=True, exist_ok=True)
                patch_path = patches_dir / f"{spec.step_id}.patch"
                patch_path.write_text(agent_result["patch"], encoding="utf-8")
                rec.proposed_patch_file = str(patch_path.relative_to(ROOT))
            print(f"  -> Validated proposed patch: {rec.proposed_patch_file}")

    if proc.returncode == 0 and spec.kind == "source_first":
        module = spec.step_id.removeprefix("docs_source_first_")
        try:
            # A successful subprocess alone cannot certify the candidate.
            audit_path = ROOT / "output/document_audits" / (module + ".json")
            stored = json.loads(audit_path.read_text(encoding="utf-8"))
            checked = audit_module(ROOT, module)
            if stored != checked or checked["status"] == "BLOCKED":
                raise ValueError("Document audit is blocked or inconsistent")
            patch_path = ROOT / "output/proposed_patches" / ("docs_rebuild_" + module + ".patch")
            if patch_path.is_file() and patch_path.stat().st_size:
                rec.proposed_patch_file = str(patch_path.relative_to(ROOT))
            if checked["status"] == "REVIEW_REQUIRED":
                rec.transition_to(StepState.REVIEW_REQUIRED,
                                  reason="source-first:unresolved-evidence-or-section-review",
                                  returncode=0, duration_sec=elapsed)
                print(f"[{StepState.REVIEW_REQUIRED.value}] {spec.step_id}: "
                      "see output/document_audits/" + module + ".json")
                return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            rec.transition_to(StepState.FAILED,
                              reason=f"source-first-audit-invalid: {str(exc)[:240]}",
                              returncode=1, duration_sec=elapsed)
            print(f"[{StepState.FAILED.value}] {spec.step_id}: {rec.reason}")
            return

    if proc.returncode == 0:
        rec.transition_to(
            StepState.SUCCEEDED,
            reason=("agent-" + rec.agent_outcome.lower()) if rec.agent_outcome else "ok",
            returncode=0,
            duration_sec=elapsed,
        )
        if spec.kind == "opencode" and session_store and snapshot and rec.opencode_session_id:
            session_store.save(spec.step_id, spec.command, snapshot,
                               rec.opencode_session_id, "COMPLETED", model_override)
        print(f"[{StepState.SUCCEEDED.value}] {spec.step_id} ({rec.duration_sec}s)")
    else:
        rec.transition_to(
            StepState.FAILED,
            reason=(classify_provider_failure(display_stderr)
                    if spec.kind == "opencode" else None)
                   or f"exit-code-{proc.returncode}",
            returncode=proc.returncode,
            duration_sec=elapsed,
        )
        print(f"[{StepState.FAILED.value}] {spec.step_id}: {rec.reason} ({rec.duration_sec}s)")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Deterministic state-tracked orchestrator for the FLC documentation harness."
    )
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument(
        "--modules",
        default=",".join(DEFAULT_MODULES),
        help="Comma-separated module names for /docs-update (default: %(default)s)",
    )
    scope.add_argument(
        "--documents",
        help="Comma-separated registered document IDs; run only their evidence and proposal steps.",
    )
    parser.add_argument(
        "--only",
        default=None,
        help="Comma-separated list of step IDs to execute; all others are marked SKIPPED.",
    )
    parser.add_argument(
        "--from-step",
        default=None,
        help="Start execution at this step ID; earlier steps are marked SKIPPED.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Preserve SUCCEEDED steps from --state-file and execute remaining steps.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Plan and validate step transitions without executing external commands.",
    )
    parser.add_argument(
        "--skip-opencode",
        action="store_true",
        help="Skip steps requiring the OpenCode CLI.",
    )
    parser.add_argument(
        "--skip-thesis",
        action="store_true",
        help="Skip both the thesis-writing agent and DOCX compilation.",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Continue executing independent steps even if a blocking step fails.",
    )
    parser.add_argument(
        "--opencode-mode",
        choices=("slash", "command"),
        default="slash",
        help="Deprecated compatibility selector; both values use direct --agent prompts (OpenCode 2.x).",
    )
    parser.add_argument(
        "--resume-agent-sessions",
        action="store_true",
        help="Opt in to OpenCode JSONL session checkpoints; resume PAUSED agents across runs.",
    )
    parser.add_argument(
        "--agent-session-dir",
        type=Path,
        default=Path("output/agent_sessions"),
        help="Checkpoint directory (default: output/agent_sessions).",
    )
    parser.add_argument(
        "--opencode-model",
        default=None,
        help="Optional provider/model override; can switch models within a resumed session.",
    )
    parser.add_argument(
        "--repair-invalid-agent-result",
        action="store_true",
        help="Spend at most one extra model call to repair an invalid response; requires --resume-agent-sessions.",
    )
    parser.add_argument(
        "--iterate-agent-result", nargs=2, metavar=("STEP", "RUN_ID"),
        help="Explicitly retry the latest rejected Review Manager agent result with its diagnostic.",
    )
    parser.add_argument(
        "--source-first-docs",
        action="store_true",
        help="Opt in to module evidence, request resolution, reconstruction and independent audit (0042–0047).",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=DEFAULT_STATE_FILE,
        help="Path to JSON state manifest (default: output/harness_state.json).",
    )
    parser.add_argument(
        "--no-capture-logs",
        action="store_true",
        help="Stream subprocess output directly without writing output/harness_logs/*.log.",
    )
    parser.add_argument(
        "--list-steps",
        action="store_true",
        help="Print ordered pipeline step IDs and exit.",
    )
    parser.add_argument("--agent-timeout", type=positive_seconds,
                        default=DEFAULT_AGENT_TIMEOUT,
                        help="Maximum seconds per OpenCode turn (default: %(default)s).")
    parser.add_argument("--step-timeout", type=positive_seconds,
                        default=DEFAULT_STEP_TIMEOUT,
                        help="Maximum seconds per external non-agent step (default: %(default)s).")
    parser.add_argument("--terminate-grace", type=positive_seconds,
                        default=DEFAULT_TERMINATE_GRACE,
                        help="Seconds for process termination grace (default: %(default)s).")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.documents is not None:
        if args.source_first_docs:
            print("ERROR: --documents has its own evidence pipeline; do not combine with --source-first-docs", file=sys.stderr)
            return 2
        try:
            specs = build_document_pipeline(resolve_targets(args.documents))
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    else:
        modules = [m.strip() for m in args.modules.split(",") if m.strip()]
        if args.source_first_docs:
            supported = {"lexer", "parser", "ast", "generator", "repository"}
            unsupported = sorted(set(modules) - supported)
            if unsupported:
                print("ERROR: --source-first-docs currently supports production modules only: "
                      + ", ".join(unsupported), file=sys.stderr)
                return 2
        specs = build_pipeline(
            modules=modules,
            opencode_mode=args.opencode_mode,
            source_first_docs=args.source_first_docs,
        )

    if args.list_steps:
        for idx, spec in enumerate(specs, 1):
            print(f"{idx:02d}. {spec.step_id:<26} [{spec.kind:<8}] {spec.description}")
        return 0

    known_ids = {s.step_id for s in specs}
    only_ids: Optional[Set[str]] = None
    if args.only:
        only_ids = {s.strip() for s in args.only.split(",") if s.strip()}
        unknown = sorted(only_ids - known_ids)
        if unknown:
            print(f"ERROR: Unknown step IDs in --only: {', '.join(unknown)}", file=sys.stderr)
            return 2

    if args.from_step and args.from_step not in known_ids:
        print(f"ERROR: Unknown step ID in --from-step: {args.from_step}", file=sys.stderr)
        return 2

    if args.iterate_agent_result:
        step_id, _ = args.iterate_agent_result
        order = [s.step_id for s in specs]
        if (not args.resume_agent_sessions or args.skip_opencode or args.dry_run or args.resume
                or not any(s.step_id == step_id and s.kind == "opencode" for s in specs)
                or (only_ids is not None and step_id not in only_ids)
                or (args.from_step and order.index(step_id) < order.index(args.from_step))):
            print("ERROR: Iteration requires a selected live agent step and session checkpoints", file=sys.stderr)
            return 2

    # Acquire before reading previous state or touching any shared artifacts.
    # The lock belongs to this process in the actual execution environment,
    # not to a Docker CLI wrapper or an in-memory review server.
    try:
        with workspace_lock(ROOT):
            return _execute_pipeline(args, specs, only_ids)
    except WorkspaceBusyError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 75
    except WorkspaceLockError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def _execute_pipeline(args: argparse.Namespace, specs: Sequence[StepSpec],
                      only_ids: Optional[Set[str]]) -> int:
    iteration = None
    if args.iterate_agent_result:
        try:
            # Recheck inside the authoritative workspace lock, before the new
            # run writes its manifest or invalidates any proposal.
            iteration = require_iteration_feedback(ROOT, *args.iterate_agent_result)
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    state_file = args.state_file if args.state_file.is_absolute() else (ROOT / args.state_file)
    resumed_map = load_previous_succeeded(state_file) if args.resume else {}

    opencode_available = shutil.which("opencode") is not None
    run_id = new_run_id()

    def cancel_requested() -> bool:
        return cancellation_requested(ROOT, run_id)

    run_logs_dir = DEFAULT_LOGS_DIR / run_id
    run_started_at = utc_now_iso()

    records: List[StepRecord] = []
    for spec in specs:
        # Always recheck source-first evidence and drafts even with --resume.
        # A previous command match does not establish current source integrity.
        rerun_source_first = args.source_first_docs and (
                spec.kind in {"source_first", "opencode", "audit"} or
                spec.step_id.startswith("module_evidence_"))
        previous = None if rerun_source_first or spec.document_target_id else resumed_map.get(spec.step_id)
        # A command change invalidates the previous step result.
        # This does not yet detect source or tool-version changes.
        if (previous is not None and previous.command == spec.command
                and (spec.kind != "opencode" or previous.agent_outcome in
                     {"NO_CHANGES", "PATCH_PROPOSED"})):
            records.append(previous)
        else:
            records.append(
                StepRecord(
                    step_id=spec.step_id,
                    description=spec.description,
                    kind=spec.kind,
                    blocking=spec.blocking,
                    command=list(spec.command),
                    document_target_id=spec.document_target_id,
                )
            )

    persist_manifest(state_file, run_id, run_started_at, opencode_available, records)

    # Revoke selected live attempts before earlier evidence stages can fail or
    # cancellation can skip the agent. Offline and dry runs do not revoke.
    if not args.dry_run and not args.skip_opencode:
        reached = args.from_step is None
        for spec, rec in zip(specs, records):
            reached = reached or spec.step_id == args.from_step
            if not reached or spec.kind != "opencode" or not spec.document_target_id:
                continue
            if only_ids is not None and spec.step_id not in only_ids:
                continue
            target = get_document_target(spec.document_target_id)
            if args.skip_thesis and target.category == "thesis":
                continue
            try:
                begin_proposal_attempt(ROOT, target, run_id)
            except (OSError, ValueError) as exc:
                rec.transition_to(StepState.FAILED, reason=f"document-proposal-invalidation-invalid: {exc}",
                                  returncode=1)
                for pending in records:
                    if pending.state == StepState.PENDING:
                        pending.transition_to(StepState.SKIPPED, reason="run-aborted")
                persist_manifest(state_file, run_id, run_started_at, opencode_available, records,
                                 run_status="FAILED")
                return 1

    reached_from_step = args.from_step is None
    aborted_by_step: Optional[str] = None

    def finish_cancelled() -> int:
        for pending_rec in records:
            if pending_rec.state == StepState.PENDING:
                pending_rec.transition_to(StepState.SKIPPED, reason="run-cancelled")
        persist_manifest(state_file, run_id, run_started_at, opencode_available, records,
                         run_status="CANCELLED")
        print(f"[CANCELLED] {run_id}: cancellation-requested", flush=True)
        return CANCEL_EXIT_CODE

    for spec, rec in zip(specs, records):
        if cancel_requested():
            return finish_cancelled()
        if rec.state == StepState.SUCCEEDED:
            print(f"[{StepState.SUCCEEDED.value}] {spec.step_id} (resumed)")
            continue

        if not reached_from_step:
            if spec.step_id == args.from_step:
                reached_from_step = True
            else:
                rec.transition_to(StepState.SKIPPED, reason=f"before-from-step:{args.from_step}")
                persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
                continue

        if aborted_by_step is not None:
            rec.transition_to(StepState.SKIPPED, reason=f"blocked-by-failed-step:{aborted_by_step}")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        if only_ids is not None and spec.step_id not in only_ids:
            rec.transition_to(StepState.SKIPPED, reason="filtered-by-only")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        if args.skip_thesis and (spec.step_id in {"thesis_update", "build_thesis"}
                                or (spec.document_target_id and spec.kind == "opencode"
                                    and get_document_target(spec.document_target_id).category == "thesis")):
            rec.transition_to(StepState.SKIPPED, reason="skipped-by-flag:--skip-thesis")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        # A proposed chapter or source-document change has NOT been applied.
        # Never compile the old chapters and imply the new proposal is included.
        if spec.step_id == "build_thesis" and any(
                item.agent_outcome == "PATCH_PROPOSED" or
                item.state == StepState.REVIEW_REQUIRED or
                item.proposed_patch_file for item in records
        ):
            rec.transition_to(StepState.SKIPPED, reason="pending-human-approval")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        if spec.kind == "opencode" and args.skip_opencode:
            rec.transition_to(StepState.SKIPPED, reason="skipped-by-flag:--skip-opencode")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        if spec.kind == "opencode" and not opencode_available and not args.dry_run:
            rec.transition_to(StepState.SKIPPED, reason="opencode-cli-not-found")
            print(f"[{StepState.SKIPPED.value}] {spec.step_id}: opencode CLI not found on PATH")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        if args.dry_run:
            rec.transition_to(StepState.SKIPPED, reason="dry-run")
            print(f"[DRY-RUN -> {StepState.SKIPPED.value}] {spec.step_id}: {' '.join(spec.command)}")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)
            continue

        def checkpoint():
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records)

        rec.set_checkpoint(checkpoint)
        step_started = time.monotonic()
        try:
            execute_step(
                spec,
                rec,
                logs_dir=run_logs_dir,
                patches_dir=DEFAULT_PATCHES_DIR,
                capture_logs=not args.no_capture_logs,
                agent_timeout=args.agent_timeout,
                step_timeout=args.step_timeout,
                terminate_grace=args.terminate_grace,
                cancel_requested=cancel_requested,
                session_store=(SessionStore(args.agent_session_dir if args.agent_session_dir.is_absolute()
                                            else ROOT / args.agent_session_dir)
                               if args.resume_agent_sessions else None),
                model_override=args.opencode_model,
                repair_invalid_result=args.repair_invalid_agent_result,
                jsonl_output=args.source_first_docs,
                **({"iteration_feedback": iteration} if iteration and
                   iteration["step_id"] == spec.step_id else {}),
                **({"run_id": run_id} if spec.document_target_id else {}),
                agent_record=(next((item for item in records if item.step_id ==
                                    "docs_update_" + spec.step_id.removeprefix("docs_audit_")), None)
                              if spec.kind == "audit" else None),
            )
        except ProcessCancelled as exc:
            if rec.state in {StepState.PENDING, StepState.RUNNING}:
                rec.transition_to(StepState.CANCELLED, reason=str(exc),
                                  returncode=CANCEL_EXIT_CODE,
                                  duration_sec=time.monotonic() - step_started)
            return finish_cancelled()
        except (KeyboardInterrupt, Exception) as exc:
            # The runner has already cleaned up its process group. Persist the
            # failure before unwinding; a hard kill cannot execute this handler.
            interrupted = isinstance(exc, KeyboardInterrupt)
            failure = StepState.INTERRUPTED if interrupted else StepState.FAILED
            if rec.state in {StepState.PENDING, StepState.RUNNING}:
                rec.transition_to(failure,
                                  reason="keyboard-interrupt" if interrupted else
                                  f"execution-error:{type(exc).__name__}",
                                  returncode=130 if interrupted else 1,
                                  duration_sec=time.monotonic() - step_started)
            for pending in records:
                if pending.state == StepState.PENDING:
                    pending.transition_to(StepState.SKIPPED, reason="run-aborted")
            persist_manifest(state_file, run_id, run_started_at, opencode_available, records,
                             run_status=str(failure.value))
            if interrupted:
                return 130
            raise
        finally:
            rec.set_checkpoint(None)
        persist_manifest(state_file, run_id, run_started_at, opencode_available, records)

        if rec.state == StepState.CANCELLED or cancel_requested():
            return finish_cancelled()

        if rec.state in FAILURE_STATES and spec.blocking and not args.continue_on_error:
            aborted_by_step = spec.step_id

    if cancel_requested():
        return finish_cancelled()

    print(f"\n{'=' * 68}")
    print(f"HARNESS RUN SUMMARY ({run_id})")
    for rec in records:
        detail = f" ({rec.reason})" if rec.reason and rec.reason != "ok" else ""
        print(f"  - {rec.step_id:<26} {rec.state.value:<10}{detail}")
    try:
        rel_state: object = state_file.relative_to(ROOT)
    except ValueError:
        rel_state = state_file
    print(f"Manifest written to: {rel_state}")
    print("Functional coverage (execution only, not content quality):")
    for area, item in functional_coverage(records).items():
        print(f"  - {area:<28} {item['status']}")
    if any(r.agent_outcome == "PATCH_PROPOSED" or
           r.state == StepState.REVIEW_REQUIRED or r.proposed_patch_file
           for r in records):
        print("REVIEW REQUIRED: proposed patches have not been applied or committed")

    any_failed = any(r.state in FAILURE_STATES for r in records)
    # Skips caused by missing OpenCode are not user-requested skips.
    unexpected_skip = any(
        r.state == StepState.SKIPPED
        and (
                r.reason == "opencode-cli-not-found"
                or (r.reason or "").startswith("opencode-binary-not-found")
        )
        for r in records
    )
    status = "FAILED" if any_failed or unexpected_skip else "SUCCEEDED"
    if any(r.state == StepState.TIMED_OUT for r in records):
        status = "TIMED_OUT"
    persist_manifest(state_file, run_id, run_started_at, opencode_available, records,
                     run_status=status)
    return 1 if any_failed or unexpected_skip else 0


if __name__ == "__main__":
    sys.exit(main())