#!/usr/bin/env python3
"""0047: deterministic source-first documentation pipeline for one module.

Evidence -> resolve registered requests -> rebuild -> independent audit. This
workflow never modifies tracked files or silently promotes unresolved claims.
OpenCode requests are registered by the orchestrator after contract validation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from .audit_module_documentation import write_audit
    from .diagram_evidence import write_catalog
    from .evidence_requests import ROOT, _write_json
    from .extract_module_evidence import write_module_evidence
    from .rebuild_module_documentation import build_rebuild, _verified_fulfillments
    from .resolve_evidence_requests import resolve_all, _verified_evidence
else:
    from audit_module_documentation import write_audit
    from diagram_evidence import write_catalog
    from evidence_requests import ROOT, _write_json
    from extract_module_evidence import write_module_evidence
    from rebuild_module_documentation import build_rebuild, _verified_fulfillments
    from resolve_evidence_requests import resolve_all, _verified_evidence

REPORTS = Path("output/source_first_harness")


def run_module(root: Path, module: str) -> dict:
    """Run reproducible stages, record limited audit status, never apply diff."""
    root = Path(root).resolve()
    write_module_evidence(root, [module])
    requests = resolve_all(root, module=module)
    evidence = _verified_evidence(root, module)
    fulfillments, _ = _verified_fulfillments(root, evidence)
    write_catalog(root, evidence, fulfillments)
    draft = build_rebuild(root, module)
    audit = write_audit(root, module)
    report = {
        "schema_version": 1,
        "module": module,
        "diagram_catalog": f"output/diagram_catalogs/{module}.json",
        "status": audit["status"],
        "source_snapshot_sha256": audit["source_snapshot_sha256"],
        "registered_requests": [{"id": item["id"], "status": item["status"],
                                 "subject": item["subject"]} for item in requests],
        "draft": draft["draft"], "proposed_patch": draft["patch"],
        "comparison": draft["review"],
        "audit": (Path("output/document_audits") / (module + ".json")).as_posix(),
        "review_item_count": len(audit["findings"]),
        "auto_applied": False,
    }
    _write_json(root, REPORTS / (module + ".json"), report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", required=True)
    args = parser.parse_args()
    try:
        result = run_module(ROOT, args.module)
    except (ValueError, OSError) as exc:
        parser.exit(1, "Source-first workflow blocked: " + str(exc) + "\n")
    print("SOURCE_FIRST_RESULT_JSON: " + json.dumps(result, sort_keys=True))
    return 1 if result["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
