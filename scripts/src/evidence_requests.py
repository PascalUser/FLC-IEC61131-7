#!/usr/bin/env python3
"""
Agents may *propose* measurements, diagrams or generator repairs, but never
claim a value or mark a request fulfilled. The registry writes only to output/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = Path("output/requests/registry")
KINDS = {"METRIC_REQUEST", "DIAGRAM_REQUEST", "GENERATOR_CORRECTION_REQUEST"}
STATES = {"PROPOSED", "SUPPORTED", "FULFILLED", "BLOCKED", "DEFERRED"}
TRANSITIONS = {
    "PROPOSED": {"SUPPORTED", "DEFERRED", "BLOCKED"},
    "SUPPORTED": {"FULFILLED", "DEFERRED", "BLOCKED"},
    "DEFERRED": {"SUPPORTED", "BLOCKED"},
    "FULFILLED": set(), "BLOCKED": set(),
}
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*\Z")
ACTOR = re.compile(r"[a-z][a-z0-9_-]*\Z")
SOURCE_EXTENSIONS = {".java", ".y", ".flex", ".py"}
FIELDS = {"type", "module", "subject", "requested_by", "purpose", "source_files", "priority"}


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def _safe_output_dir(root: Path, directory: Path) -> Path:
    """Refuse symlink traversal into tracked files or outside the project."""
    root = Path(root).resolve()
    if not directory.is_relative_to(Path("output")):
        raise ValueError("Registry paths must stay under output/")
    current = root
    for part in directory.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Unsafe output symlink: " + str(current))
    if not current.resolve().is_relative_to(root):
        raise ValueError("Output directory escapes repository")
    current.mkdir(parents=True, exist_ok=True)
    return current


def _write_json(root: Path, relative: Path, value: dict) -> None:
    dest_dir = _safe_output_dir(root, relative.parent)
    dest = dest_dir / relative.name
    if dest.is_symlink():
        raise ValueError("Refusing to overwrite output symlink")
    payload = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=dest_dir,
                                     prefix=".request-", delete=False) as handle:
        handle.write(payload)
        staged = Path(handle.name)
    try:
        os.replace(staged, dest)
    finally:
        staged.unlink(missing_ok=True)


def _safe_source(root: Path, source: str, kind: str) -> dict:
    if (not isinstance(source, str) or source.startswith("/") or "\\" in source
            or not source.isascii() or any(p in ("", ".", "..") for p in source.split("/"))):
        raise ValueError("Unsafe source path")
    path = Path(source)
    allowed = (source.startswith("src/main/java/compiler/") or
               source.startswith("src/test/java/"))
    if kind == "GENERATOR_CORRECTION_REQUEST" or (
            kind == "DIAGRAM_REQUEST" and path.suffix == ".py"):
        allowed = allowed or source.startswith("scripts/") or source == "run_all_agents.py"
    if not allowed or path.suffix not in SOURCE_EXTENSIONS:
        raise ValueError("Unsupported evidence source path: " + source)
    full = root / path
    if full.is_symlink() or not full.is_file() or not full.resolve().is_relative_to(root):
        raise ValueError("Source not found or unsafe: " + source)
    return {"path": source, "sha256": hashlib.sha256(full.read_bytes()).hexdigest()}


def normalize_request(root: Path, raw: object) -> dict:
    """Validate proposed intent and bind all cited source files to current bytes."""
    if not isinstance(raw, dict) or set(raw) != FIELDS:
        raise ValueError("Request requires exactly: " + ", ".join(sorted(FIELDS)))
    kind, module, subject, actor = (raw[k] for k in ("type", "module", "subject", "requested_by"))
    if kind not in KINDS:
        raise ValueError("Unknown evidence request type")
    if (not isinstance(module, str) or not IDENTIFIER.fullmatch(module) or
            not isinstance(subject, str) or not IDENTIFIER.fullmatch(subject) or
            not isinstance(actor, str) or not ACTOR.fullmatch(actor)):
        raise ValueError("Invalid module, subject or requesting actor")
    purpose = raw["purpose"]
    if (not isinstance(purpose, str) or not purpose.strip() or len(purpose) > 500
            or any(ord(x) < 32 and x not in "\n\t" for x in purpose)):
        raise ValueError("Purpose must be meaningful and bounded")
    priority = raw["priority"]
    if priority not in {"LOW", "NORMAL", "HIGH"}:
        raise ValueError("Invalid priority")
    sources = raw["source_files"]
    if (not isinstance(sources, list) or not 1 <= len(sources) <= 30 or
            len(sources) != len(set(str(s) for s in sources))):
        raise ValueError("Expected unique, nonempty source_files")
    normalized_sources = sorted((_safe_source(Path(root).resolve(), s, kind) for s in sources),
                                key=lambda e: e["path"])
    intent = {"type": kind, "module": module, "subject": subject,
              "requested_by": actor, "purpose": purpose.strip(),
              "source_files": [s["path"] for s in normalized_sources],
              "priority": priority}
    request_id = "req_" + hashlib.sha256(_canonical(intent)).hexdigest()[:24]
    return {**intent, "id": request_id, "status": "PROPOSED",
            "sources": normalized_sources, "resolution": None, "artifact": None}


def registry_path(request_id: str) -> Path:
    if not isinstance(request_id, str) or not re.fullmatch(r"req_[a-f0-9]{24}", request_id):
        raise ValueError("Invalid request ID")
    return REGISTRY / (request_id + ".json")


def read_request(root: Path, request_id: str) -> dict:
    path = Path(root).resolve() / registry_path(request_id)
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Request not found or unsafe")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("id") != request_id or report.get("status") not in STATES:
        raise ValueError("Invalid registry record")
    return report


def register_requests(root: Path, proposals: list[dict]) -> list[dict]:
    """Deduplicate by intent; never erase previous decisions on repeated runs."""
    if not isinstance(proposals, list) or not proposals or len(proposals) > 100:
        raise ValueError("Expected 1..100 proposals")
    root = Path(root).resolve()
    prepared = [normalize_request(root, raw) for raw in proposals]
    for report in prepared:
        dest = root / registry_path(report["id"])
        if dest.is_symlink():
            raise ValueError("Unsafe registry destination")
        if dest.exists():
            existing = read_request(root, report["id"])
            same = all(existing.get(k) == report[k] for k in FIELDS)
            if not same:
                raise ValueError("Conflicting request identifier")
        else:
            _write_json(root, registry_path(report["id"]), report)
    return [read_request(root, report["id"]) for report in prepared]


def transition_request(root: Path, request_id: str, state: str, reason: str,
                       *, artifact: dict | None = None) -> dict:
    """Apply a bounded resolver transition; no agent-provided status is trusted."""
    record = read_request(root, request_id)
    if state not in TRANSITIONS[record["status"]]:
        raise ValueError("Invalid request state transition")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Nonempty bounded resolution reason required")
    if state == "FULFILLED" and not (isinstance(artifact, dict) and artifact.get("path") and artifact.get("sha256")):
        raise ValueError("FULFILLED requires an artifact and digest")
    if state != "FULFILLED" and artifact is not None:
        raise ValueError("Only fulfilled requests can reference artifacts")
    record.update(status=state, resolution=reason.strip(), artifact=artifact)
    _write_json(Path(root).resolve(), registry_path(request_id), record)
    return record


def list_requests(root: Path) -> list[dict]:
    path = Path(root).resolve() / REGISTRY
    if not path.exists():
        return []
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Unsafe registry")
    return [read_request(root, f.stem) for f in sorted(path.glob("req_*.json"))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["register", "list"])
    parser.add_argument("--input", type=Path, help="JSON list of proposals; register only")
    args = parser.parse_args()
    if args.command == "register":
        if args.input is None:
            parser.error("register requires --input")
        proposals = json.loads(args.input.read_text(encoding="utf-8"))
        for report in register_requests(ROOT, proposals):
            print(report["id"], report["status"], report["subject"])
    else:
        for report in list_requests(ROOT):
            print(report["id"], report["status"], report["subject"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
