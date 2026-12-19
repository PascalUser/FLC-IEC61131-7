#!/usr/bin/env python3
"""0044: resolve a narrow allowlist of source-backed metric/diagram requests.

The input inventory is rebuilt from source before use. Unsatisfied requests
remain DEFERRED, never replaced by guessed counts or cached legacy PNGs.
Generated artifacts live in output/requests/artifacts, not tracked doc/assets.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import io
import json
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from diagram_evidence import SUBJECTS, COMPOSITE_SOURCES, package_imports, render_subject
    from evidence_requests import (
        ROOT, _safe_output_dir, _write_json, list_requests, read_request,
        transition_request,
    )
else:
    _diagram_ev = importlib.import_module(f"{__package__}.diagram_evidence")
    _evidence_req = importlib.import_module(f"{__package__}.evidence_requests")

    SUBJECTS = _diagram_ev.SUBJECTS
    COMPOSITE_SOURCES = _diagram_ev.COMPOSITE_SOURCES
    package_imports = _diagram_ev.package_imports
    render_subject = _diagram_ev.render_subject
    ROOT = _evidence_req.ROOT
    _safe_output_dir = getattr(_evidence_req, "_safe_output_dir")
    _write_json = getattr(_evidence_req, "_write_json")
    list_requests = _evidence_req.list_requests
    read_request = _evidence_req.read_request
    transition_request = _evidence_req.transition_request

ARTIFACTS = Path("output/requests/artifacts")
SUPPORTED_METRICS = {"java_file_inventory", "java_file_count_by_package"}
SUPPORTED_DIAGRAMS = SUBJECTS


class EvidenceUnavailable(ValueError):
    """Evidence is absent or stale: no supported result can be claimed."""


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _verified_evidence(root: Path, module: str) -> dict:
    """Compare the cached 0042 JSON to a fresh extraction of current sources."""
    path = root / "output/evidence/modules" / (module + ".json")
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
        raise EvidenceUnavailable("Canonical module evidence missing; run 0042 extractor")
    # The extractor is imported only after discovering the required inventory.
    if TYPE_CHECKING or not __package__:
        from extract_module_evidence import build_module_evidence
    else:
        _extract_ev = importlib.import_module(f"{__package__}.extract_module_evidence")
        build_module_evidence = _extract_ev.build_module_evidence
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise EvidenceUnavailable("Invalid module evidence JSON") from exc
    try:
        current = build_module_evidence(root, module)
    except (OSError, ValueError) as exc:
        raise EvidenceUnavailable("Could not rebuild current module evidence: " + str(exc)) from exc
    if cached != current:
        raise EvidenceUnavailable("Module evidence is stale; rerun 0042 extractor")
    return current


def _check_request_sources(root: Path, request: dict) -> None:
    """A resolved request must still refer to the bytes recorded at registration."""
    sources = request.get("sources")
    if not isinstance(sources, list) or not sources:
        raise EvidenceUnavailable("Request has no source fingerprints")
    for item in sources:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise EvidenceUnavailable("Malformed source fingerprint")
        path = root / item["path"]
        if (path.is_symlink() or not path.is_file() or
                not path.resolve().is_relative_to(root) or
                _sha(path.read_bytes()) != item.get("sha256")):
            raise EvidenceUnavailable("Request source changed: " + item["path"])


def _metrics(evidence: dict, subject: str) -> dict:
    files = evidence["production_files"]
    if subject == "java_file_inventory":
        return {"name": subject, "value": len(files), "unit": "Java source files",
                "method": "Count listed compiler module Java files; includes generated code"}
    if subject == "java_file_count_by_package":
        counts = Counter(f["package"] for f in files)
        return {"name": subject, "values": dict(sorted(counts.items())),
                "unit": "Java source files",
                "method": "Group explicitly declared Java source packages; generated files included"}
    raise EvidenceUnavailable("Metric has no verified implementation: " + subject)


def _diagram(evidence: dict) -> str:
    """Compatibility wrapper for the source-backed package diagram."""
    return package_imports(evidence)


def _chart(values: dict[str, int]) -> bytes:
    """Render only exact source-backed package counts, using matplotlib defaults."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(values)
    fig, ax = plt.subplots(figsize=(max(6.0, len(names) * 0.65), 4.2))
    try:
        ax.bar(range(len(names)), [values[name] for name in names])
        ax.set_xticks(range(len(names)), names, rotation=65, ha="right")
        ax.set_ylabel("Java source files")
        ax.set_title("Source-backed Java files by package")
        fig.tight_layout()
        memory = io.BytesIO()
        fig.savefig(memory, format="png", dpi=120)
        return memory.getvalue()
    finally:
        plt.close(fig)


def _write_asset(root: Path, name: str, payload: bytes) -> dict:
    directory = _safe_output_dir(root, ARTIFACTS)
    path = directory / name
    if path.is_symlink():
        raise ValueError("Unsafe artifact symlink")
    # Keep the generated artifact under output/ only; never edit doc/assets.
    path.write_bytes(payload)
    return {"path": (ARTIFACTS / name).as_posix(), "sha256": _sha(payload)}


def process_request(root: Path, request_id: str) -> dict:
    """Resolve a supported request, or retain a justified deferred state."""
    root = Path(root).resolve()
    req = read_request(root, request_id)
    if req["status"] in {"FULFILLED", "BLOCKED"}:
        return req  # Terminal states cannot be rewritten.
    if req["type"] == "GENERATOR_CORRECTION_REQUEST":
        return req if req["status"] == "DEFERRED" else transition_request(
            root, request_id, "DEFERRED", "Generator corrections require a reviewed code patch")
    if (req["type"] == "METRIC_REQUEST" and req["subject"] not in SUPPORTED_METRICS or
            req["type"] == "DIAGRAM_REQUEST" and req["subject"] not in SUPPORTED_DIAGRAMS):
        return req if req["status"] == "DEFERRED" else transition_request(
            root, request_id, "DEFERRED",
            "No deterministic generator for this subject; do not invent data")

    mermaid: str | None = None
    try:
        _check_request_sources(root, req)
        evidence = _verified_evidence(root, req["module"])
        if req["type"] == "DIAGRAM_REQUEST":
            if req["subject"] == "initialization_composite" and not set(COMPOSITE_SOURCES).issubset(req["source_files"]):
                raise EvidenceUnavailable("Composite request must cite all five implementation files")
            mermaid = render_subject(root, evidence, req["subject"])
    except (ValueError, OSError, KeyError) as exc:
        return req if req["status"] == "DEFERRED" else transition_request(
            root, request_id, "DEFERRED", str(exc)[:500])

    if req["status"] in {"PROPOSED", "DEFERRED"}:
        req = transition_request(root, request_id, "SUPPORTED", "Fresh source evidence verified")
    report: dict = {
        "schema_version": 1, "request_id": request_id,
        "module": req["module"], "type": req["type"], "subject": req["subject"],
        "source_snapshot_sha256": evidence["snapshot"]["sha256"],
        "sources": req["sources"], "generator": "scripts/src/resolve_evidence_requests.py",
    }
    if req["type"] == "METRIC_REQUEST":
        report["result"] = _metrics(evidence, req["subject"])
        if req["subject"] == "java_file_count_by_package":
            png = _chart(report["result"]["values"])
            report["visualization"] = _write_asset(root, request_id + ".png", png)
    else:
        if mermaid is None:
            raise EvidenceUnavailable("Diagram content was not generated")
        composite = req["subject"] == "initialization_composite"
        report["result"] = {"kind": "mermaid", "type": "classDiagram" if composite else "flowchart",
                            "claim": ("Verified Composite declarations, containment and lookup delegation; no performance claim"
                                      if composite else "Explicit Java imports only; no runtime call-flow claim")}
        report["visualization"] = _write_asset(root, request_id + ".mmd",
                                               mermaid.encode("utf-8"))
    relative = ARTIFACTS / (request_id + ".json")
    _write_json(root, relative, report)
    payload = (root / relative).read_bytes()
    return transition_request(root, request_id, "FULFILLED",
                              "Generated from current verified 0042 module inventory",
                              artifact={"path": relative.as_posix(), "sha256": _sha(payload)})


def resolve_document_requests(root: Path, registered: list[dict]) -> list[dict]:
    """Refresh only relevant module inventories and resolve this turn's IDs."""
    if TYPE_CHECKING or not __package__:
        from extract_module_evidence import discover_modules, write_module_evidence
    else:
        _extract_ev = importlib.import_module(f"{__package__}.extract_module_evidence")
        discover_modules = _extract_ev.discover_modules
        write_module_evidence = _extract_ev.write_module_evidence

    supported = {"METRIC_REQUEST": SUPPORTED_METRICS, "DIAGRAM_REQUEST": SUPPORTED_DIAGRAMS}
    modules = {item["module"] for item in registered
               if item["status"] not in {"FULFILLED", "BLOCKED"}
               and item["subject"] in supported.get(item["type"], ())}
    if modules:
        available = modules.intersection(discover_modules(root))
        if available:
            write_module_evidence(root, sorted(available))
    return [process_request(root, item["id"]) for item in registered]


def resolve_all(root: Path, *, module: str | None = None) -> list[dict]:
    """Process existing proposals only; no agent calls or automatic requests."""
    selected = [req for req in list_requests(root)
                if module is None or req["module"] == module]
    return [process_request(root, req["id"]) for req in selected]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", help="Limit to one module")
    args = parser.parse_args()
    for record in resolve_all(ROOT, module=args.module):
        print(record["id"], record["status"], record["resolution"] or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
