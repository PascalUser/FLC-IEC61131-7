#!/usr/bin/env python3
"""
The auditor compares a stored candidate against a fresh source extraction,
recomputed reproducible assets, and an exact independently rebuilt patch.
This proves a *limited set of mechanically checkable facts*, not arbitrary
natural-language correctness. Previous Markdown is never evidence of a fact.
No tracked file is modified and no agent success is accepted as verification.
"""
from __future__ import annotations

import argparse
import importlib
import json
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from document_proposal_audit import INLINE_MERMAID
    from evidence_requests import ROOT, _write_json
    from rebuild_module_documentation import (
        DRAFTS, MODULE_FILE, PATCHES, SAFE_MODULE, _review, _unified_patch,
        _verified_fulfillments, draft_document,
    )
    from resolve_evidence_requests import _verified_evidence
else:
    _proposal_audit = importlib.import_module(f"{__package__}.document_proposal_audit")
    _evidence_requests = importlib.import_module(f"{__package__}.evidence_requests")
    _rebuild = importlib.import_module(f"{__package__}.rebuild_module_documentation")
    _resolve = importlib.import_module(f"{__package__}.resolve_evidence_requests")

    INLINE_MERMAID = _proposal_audit.INLINE_MERMAID
    ROOT = _evidence_requests.ROOT
    _write_json = getattr(_evidence_requests, "_write_json")
    DRAFTS = _rebuild.DRAFTS
    MODULE_FILE = _rebuild.MODULE_FILE
    PATCHES = _rebuild.PATCHES
    SAFE_MODULE = _rebuild.SAFE_MODULE
    _review = getattr(_rebuild, "_review")
    _unified_patch = getattr(_rebuild, "_unified_patch")
    _verified_fulfillments = getattr(_rebuild, "_verified_fulfillments")
    draft_document = _rebuild.draft_document
    _verified_evidence = getattr(_resolve, "_verified_evidence")

AUDITS = Path("output/document_audits")
STATUS = {"EVIDENCE_VALIDATED", "REVIEW_REQUIRED", "BLOCKED"}
CHECK_SCOPE = (
    "Fresh Java/test/Bison/JFlex snapshot; source paths, package declarations and top-level types",
    "Fulfilled metrics and diagrams recalculated from source-bound requests",
    "Entire draft and patch are exactly reproducible from the current evidence",
    "Git can apply the proposed patch without modifying the working tree",
)
LIMITATIONS = (
    "Evidence validation does not prove semantic interpretations, runtime call flows or test coverage.",
    "Missing historical sections are review items, not trustworthy sources to copy from.",
    "This audit covers only docs_rebuild_<module>.patch; agent proposals use a separate structural report.",
)


def _read_safe(root: Path, relative: Path, *, required: bool = True) -> str | None:
    """Read only a regular file beneath this repository; never follow symlinks."""
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Unsafe symlink: " + relative.as_posix())
    if not current.resolve().is_relative_to(root):
        raise ValueError("File escapes repository: " + relative.as_posix())
    if not current.is_file():
        if not required and not current.exists():
            return None
        raise ValueError("Missing audit input: " + relative.as_posix())
    return current.read_text(encoding="utf-8")


def audit_module(root: Path, module: str) -> dict:
    """Verify generated candidate; never apply patches or trust agent claims.

    A REVIEW_REQUIRED result is not a success claim about content completeness.
    A BLOCKED result cannot be promoted to reviewed merely by changing JSON.
    """
    root = Path(root).resolve()
    if not isinstance(module, str) or not SAFE_MODULE.fullmatch(module):
        raise ValueError("Invalid module identifier")
    checks: list[dict] = []
    findings: list[dict] = []
    snapshot: str | None = None
    lost: list[str] = []
    unresolved: list[dict] = []

    def checked(code: str, description: str, action):
        try:
            result = action()
        except (OSError, ValueError, KeyError, TypeError, UnicodeError,
                json.JSONDecodeError, subprocess.SubprocessError) as exc:
            detail = str(exc)[:280] or type(exc).__name__
            checks.append({"code": code, "passed": False, "description": description})
            findings.append({"severity": "BLOCKER", "code": code, "detail": detail})
            return None
        checks.append({"code": code, "passed": True, "description": description})
        return result

    evidence = checked("source_snapshot", "Canonical source evidence matches live files",
                       lambda: _verified_evidence(root, module))
    if evidence is not None:
        snapshot = evidence["snapshot"]["sha256"]
        resolved = checked("fulfilled_requests", "Fulfilled requests are source-backed and untampered",
                           lambda: _verified_fulfillments(root, evidence))
        if resolved is not None:
            fulfillments, unresolved = resolved
            expected = checked("recomputed_draft", "Candidate exactly matches a fresh deterministic rebuild",
                               lambda: draft_document(evidence, fulfillments))
            current = checked("stored_draft", "Stored candidate is safe and readable",
                              lambda: _read_safe(root, DRAFTS / (module + ".md")))
            if current is not None and INLINE_MERMAID.search(current):
                findings.append({"severity": "BLOCKER", "code": "inline_mermaid",
                                 "detail": "Module draft must reference external diagrams"})
            if expected is not None and current is not None:
                if expected != current:
                    findings.append({"severity": "BLOCKER", "code": "draft_mismatch",
                                     "detail": "Draft contains changes not reproduced by source-backed template"})
            previous = checked("original_document", "Previous document is read-only comparison material",
                               lambda: _read_safe(root, MODULE_FILE / (module + ".md"), required=False))
            # Previous may be absent for newly documented modules. We still
            # compute a valid new-file diff in that case.
            if expected is not None and not any(f["code"] == "original_document" for f in findings):
                expected_patch = _unified_patch(MODULE_FILE / (module + ".md"), previous, expected)
                patch = checked("stored_patch", "Proposed patch matches deterministic source-backed diff",
                                lambda: _read_safe(root, PATCHES / ("docs_rebuild_" + module + ".patch")))
                if patch is not None:
                    if patch != expected_patch:
                        findings.append({"severity": "BLOCKER", "code": "patch_mismatch",
                                         "detail": "Candidate patch differs from the deterministic rebuild"})
                    elif patch:
                        def dry_run():
                            result = subprocess.run(
                                ["git", "apply", "--check", "--whitespace=error", "-"],
                                cwd=root, input=patch, text=True, capture_output=True,
                                timeout=20,
                            )
                            if result.returncode:
                                raise ValueError("git apply --check failed: " + result.stderr.strip()[:280])
                            return True
                        checked("git_applicability", "Patch passes read-only git apply --check", dry_run)
                    elif previous != expected:
                        findings.append({"severity": "BLOCKER", "code": "missing_patch",
                                         "detail": "Changed document has no proposed patch"})
                review = checked("comparison_report", "Comparison metadata matches source-first rebuild",
                                 lambda: json.loads(_read_safe(root, DRAFTS / (module + ".comparison.json"))))
                expected_review = _review(previous, expected, module, unresolved, snapshot)
                if review is not None:
                    if review != expected_review:
                        findings.append({"severity": "BLOCKER", "code": "review_mismatch",
                                         "detail": "Review report is stale or inconsistent with source-backed draft"})
                    else:
                        lost = review["possibly_lost_sections"]
                        if lost:
                            findings.append({"severity": "REVIEW", "code": "possibly_lost_sections",
                                             "detail": str(len(lost)) + " older sections need independent evidence"})
                        if unresolved:
                            findings.append({"severity": "REVIEW", "code": "unresolved_requests",
                                             "detail": str(len(unresolved)) + " evidence requests remain unresolved"})
    if any(f["severity"] == "BLOCKER" for f in findings):
        status = "BLOCKED"
    elif any(f["severity"] == "REVIEW" for f in findings):
        status = "REVIEW_REQUIRED"
    else:
        status = "EVIDENCE_VALIDATED"
    return {"schema_version": 1, "module": module, "status": status,
            "source_snapshot_sha256": snapshot, "checks": checks, "findings": findings,
            "possibly_lost_sections": lost, "unresolved_requests": unresolved,
            "verified_scope": list(CHECK_SCOPE), "limitations": list(LIMITATIONS)}


def write_audit(root: Path, module: str) -> dict:
    """Persist only a JSON report beneath output/, even for a blocked draft."""
    result = audit_module(root, module)
    _write_json(Path(root).resolve(), AUDITS / (module + ".json"), result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", required=True)
    args = parser.parse_args()
    report = write_audit(ROOT, args.module)
    print("DOCUMENT_AUDIT_JSON: " + json.dumps({
        "module": report["module"], "status": report["status"],
        "blockers": sum(f["severity"] == "BLOCKER" for f in report["findings"]),
        "review_items": sum(f["severity"] == "REVIEW" for f in report["findings"]),
        "report": (AUDITS / (args.module + ".json")).as_posix(),
    }, sort_keys=True))
    return 1 if report["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
