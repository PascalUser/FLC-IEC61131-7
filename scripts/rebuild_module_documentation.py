#!/usr/bin/env python3
"""
The old Markdown is *never* an input to draft_document. It is opened only
AFTER the new draft exists, to calculate a diff and a possible-loss audit.
This tool never writes under doc/, src/ or any other tracked path.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import importlib
import json
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or not __package__:
    from diagram_evidence import publication, render_subject
    from diagram_reviews import PUBLISHED
    from evidence_requests import ROOT, _safe_output_dir, _write_json, list_requests
    from resolve_evidence_requests import (
        EvidenceUnavailable, _metrics, _verified_evidence,
    )
else:
    _diagram_ev = importlib.import_module(f"{__package__}.diagram_evidence")
    _diagram_rev = importlib.import_module(f"{__package__}.diagram_reviews")
    _evidence_req = importlib.import_module(f"{__package__}.evidence_requests")
    _resolve_req = importlib.import_module(f"{__package__}.resolve_evidence_requests")

    publication = _diagram_ev.publication
    render_subject = _diagram_ev.render_subject
    PUBLISHED = _diagram_rev.PUBLISHED
    ROOT = _evidence_req.ROOT
    _safe_output_dir = getattr(_evidence_req, "_safe_output_dir")
    _write_json = getattr(_evidence_req, "_write_json")
    list_requests = _evidence_req.list_requests
    EvidenceUnavailable = _resolve_req.EvidenceUnavailable
    _metrics = getattr(_resolve_req, "_metrics")
    _verified_evidence = getattr(_resolve_req, "_verified_evidence")

DRAFTS = Path("output/document_drafts")
PATCHES = Path("output/proposed_patches")
MODULE_FILE = Path("doc/modules")
SAFE_MODULE = re.compile(r"[a-z][a-z0-9_]*\Z")
HEADING = re.compile(r"^#{2,3} +(.+?)\s*$", re.MULTILINE)


def _relative_output(root: Path, value: str) -> Path:
    """Only accept artifacts in the request workspace, without symlinks."""
    path = Path(value)
    if (path.is_absolute() or any(part in ("", ".", "..") for part in path.parts)
            or not path.is_relative_to(Path("output/requests/artifacts"))):
        raise EvidenceUnavailable("Unsafe resolved artifact path")
    for parent in (Path("output"), Path("output/requests"),
                   Path("output/requests/artifacts"), path):
        if (root / parent).is_symlink():
            raise EvidenceUnavailable("Unsafe output link")
    full = root / path
    if not full.is_file() or not full.resolve().is_relative_to(root):
        raise EvidenceUnavailable("Missing fulfilled artifact")
    return full


def _verified_fulfillments(root: Path, evidence: dict) -> tuple[list[dict], list[dict]]:
    """Recheck artifact bytes, source snapshot and result independently."""
    supported = []
    pending = []
    for request in list_requests(root):
        if request["module"] != evidence["module"]:
            continue
        if request["status"] != "FULFILLED":
            pending.append({"request_id": request["id"], "type": request["type"],
                            "subject": request["subject"], "status": request["status"]})
            continue
        record = request.get("artifact")
        if not isinstance(record, dict) or not record.get("path") or not record.get("sha256"):
            raise EvidenceUnavailable("Fulfilled request missing manifest")
        data = _relative_output(root, record["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise EvidenceUnavailable("Fulfilled manifest hash mismatch")
        payload = json.loads(data)
        if (payload.get("request_id") != request["id"] or
                payload.get("source_snapshot_sha256") != evidence["snapshot"]["sha256"] or
                payload.get("module") != evidence["module"] or
                payload.get("subject") != request["subject"]):
            raise EvidenceUnavailable("Fulfilled evidence is stale or inconsistent")
        pub: dict | None = None
        if request["type"] == "METRIC_REQUEST":
            if payload["result"] != _metrics(evidence, request["subject"]):
                raise EvidenceUnavailable("Metric result does not match live source")
        elif request["type"] == "DIAGRAM_REQUEST":
            image = payload.get("visualization", {})
            content = _relative_output(root, image.get("path", "")).read_bytes()
            if hashlib.sha256(content).hexdigest() != image.get("sha256"):
                raise EvidenceUnavailable("Diagram artifact hash mismatch")
            expected = render_subject(root, evidence, request["subject"])
            if content.decode("utf-8") != expected:
                raise EvidenceUnavailable("Diagram does not match current source-backed generator")
            pub = publication(root, evidence["module"], request["subject"], expected,
                              evidence["snapshot"]["sha256"])
            if pub["status"] not in PUBLISHED:
                pending.append({"request_id": request["id"], "type": request["type"],
                                "subject": request["subject"], "status": "PENDING_PUBLICATION"})
        else:
            raise EvidenceUnavailable("Unexpected completed request type")
        if request["type"] == "METRIC_REQUEST" and "visualization" in payload:
            img = payload["visualization"]
            content = _relative_output(root, img.get("path", "")).read_bytes()
            if hashlib.sha256(content).hexdigest() != img.get("sha256"):
                raise EvidenceUnavailable("Chart artifact hash mismatch")
        record = {"request": request, "report": payload}
        if pub is not None:
            record["publication"] = pub
        supported.append(record)
    return supported, pending


def _table_row(*values: object) -> str:
    return "| " + " | ".join(str(v).replace("|", "\\|").replace("\n", " ") for v in values) + " |"


def draft_document(evidence: dict, fulfillments: list[dict]) -> str:
    """Rebuild a factual Markdown document without a previous-doc parameter."""
    module = evidence["module"]
    name = module[0].upper() + module[1:]
    lines = [f"# {name} Module", "", "## Source Scope", "",
             f"This module contains Java sources declared in the `compiler.{module}` package hierarchy.",
             "This inventory describes declarations and explicit imports, not execution behavior.", "",
             _table_row("Source root", "Snapshot SHA-256"), "|---|---|",
             _table_row(f'`{evidence["source_root"]}`', f'`{evidence["snapshot"]["sha256"]}`'),
             "", "## Verified Packages", "",
             _table_row("Package relative to compiler", "Java sources", "Source references"), "|---|---:|---|"]
    for pkg in evidence["packages"]:
        sources = pkg["source_files"]
        refs = ", ".join(f"`{p}`" for p in sources)
        label = pkg["name"].removeprefix("compiler.")
        lines.append(_table_row(f'`{label}`', len(sources), refs))
    lines += ["", "## Verified Top-Level Types", "",
              _table_row("Type", "Declaration", "Source location", "Generated"),
              "|---|---|---|---|"]
    for source in evidence["production_files"]:
        for decl in source["types"]:
            lines.append(_table_row(f'`{decl["qualified_name"]}`', decl["kind"],
                                    f'`{source["path"]}:{decl["line"]}`',
                                    source["generated_by"] or "No generator identified"))
    lines += ["", "## Explicit Imports", "",
              "The following dependencies are explicit import declarations only.", "",
              _table_row("Source", "Imported name", "Resolved package"), "|---|---|---|"]
    for edge in evidence["import_relations"]:
        lines.append(_table_row(f'`{edge["source_path"]}:{edge["source_line"]}`',
                                f'`{edge["import_name"]}`', f'`{edge["target_package"]}`'))
    lines += ["", "## Associated Tests", "",
              "Test associations are based on package names or imports; they do not demonstrate executed coverage.",
              "", _table_row("Test source", "Association evidence"), "|---|---|"]
    for item in evidence["related_tests"]:
        why = ", ".join(f'{link["kind"]}: {link["value"]}' for link in item["association_evidence"])
        lines.append(_table_row(f'`{item["path"]}`', why))
    lines += ["", "## Language Specifications", "",
              _table_row("Source", "Specification type"), "|---|---|"]
    for item in evidence["specifications"]:
        lines.append(_table_row(f'`{item["path"]}`', item["kind"]))
    lines += ["", "## Verified Measurements", "",
              _table_row("Measurement", "Value", "Evidence method"), "|---|---|---|"]
    # This value is obtained from actual Java source inventory, not old prose.
    lines.append(_table_row("Java source files", len(evidence["production_files"]),
                            "Count of inventory production_files; includes generated files"))
    for record in fulfillments:
        payload = record["report"]
        if payload["type"] == "METRIC_REQUEST":
            result = payload["result"]
            if "value" in result:
                lines.append(_table_row(result["name"], result["value"], result["method"]))
            else:
                for package, value in result["values"].items():
                    lines.append(_table_row(result["name"] + " / `" + package + "`", value,
                                            result["method"]))
    diagrams = [record for record in fulfillments if record["report"]["type"] == "DIAGRAM_REQUEST"]
    if diagrams:
        lines += ["", "## Diagram Evidence", "",
                  "Diagrams are separate artifacts; structural evidence is not a performance proof.", ""]
        for item in diagrams:
            subject = item["report"]["subject"]
            pub = item.get("publication", {})
            if pub.get("status") in PUBLISHED:
                name = Path(pub["path"]).name
                provenance = ("author-reviewed external diagram" if pub["status"] == "PUBLISHED_REVIEWED"
                              else "source-matched external diagram")
                lines.append(f"- [{subject}](../diagrams/{name}) — {provenance}.")
            else:
                lines.append(f"- {subject}: pending review and publication of a separate diagram patch.")
    lines += ["", "## Extraction Limitations", ""]
    lines.extend("- " + limit for limit in evidence["limitations"])
    lines += ["", "## Review Scope", "",
              "This document is a source-first inventory draft. It does not assert runtime call flows,",
              "test coverage, grammar production counts or performance results without separate evidence.", ""]
    return "\n".join(lines)


def _unified_patch(relative: Path, previous: str | None, current: str) -> str:
    path = relative.as_posix()
    if previous is not None and previous == current:
        return ""
    # Git counts LF-delimited lines, not every Unicode line separator.
    def git_lines(text: str) -> list[str]:
        parts = text.split("\n")
        return [line + "\n" for line in parts[:-1]] + ([parts[-1]] if parts[-1] else [])

    old = [] if previous is None else git_lines(previous)
    new = git_lines(current)
    diff = difflib.unified_diff(old, new,
                  fromfile="/dev/null" if previous is None else "a/" + path,
                  tofile="b/" + path, n=3)
    prefix = "diff --git a/" + path + " b/" + path + "\n"
    if previous is None:
        prefix += "new file mode 100644\n"
    # difflib preserves unterminated data lines but omits Git's EOF marker.
    # Emit it for deleted, added and context lines without changing their bytes.
    return prefix + "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for line in diff
    )


def _review(previous: str | None, draft: str, module: str,
            pending: list[dict], snapshot: str) -> dict:
    old_headings = sorted(set(HEADING.findall(previous or "")))
    new_headings = sorted(set(HEADING.findall(draft)))
    return {
        "schema_version": 1, "module": module, "source_snapshot_sha256": snapshot,
        "previous_document_read_only": previous is not None,
        "previous_heading_count": len(old_headings),
        "possibly_lost_sections": sorted(set(old_headings) - set(new_headings)),
        "new_headings": new_headings,
        "unresolved_requests": pending,
        "source_first": True,
        "warning": "Section comparison is not semantic validation; human review and 0046 audit are required.",
    }


def build_rebuild(root: Path, module: str) -> dict:
    """Produce complete draft and Git-compatible patch without changing tracked files."""
    root = Path(root).resolve()
    if not isinstance(module, str) or not SAFE_MODULE.fullmatch(module):
        raise ValueError("Invalid module")
    evidence = _verified_evidence(root, module)
    fulfillments, pending = _verified_fulfillments(root, evidence)
    draft = draft_document(evidence, fulfillments)
    # Strict ordering: only now may the previous Markdown be read for review.
    relative = MODULE_FILE / (module + ".md")
    source = root / relative
    if source.is_symlink() or not source.resolve().is_relative_to(root):
        raise ValueError("Unsafe existing document")
    previous = source.read_text(encoding="utf-8") if source.is_file() else None
    review = _review(previous, draft, module, pending, evidence["snapshot"]["sha256"])
    patch = _unified_patch(relative, previous, draft)
    if patch:
        test = subprocess.run(["git", "apply", "--check", "--whitespace=error", "-"],
                              input=patch, text=True, cwd=root, capture_output=True)
        if test.returncode:
            raise ValueError("Proposed draft patch failed Git check: " + test.stderr.strip()[:400])
    draft_path = DRAFTS / (module + ".md")
    report_path = DRAFTS / (module + ".comparison.json")
    patch_path = PATCHES / ("docs_rebuild_" + module + ".patch")
    for relative_out in (draft_path, report_path, patch_path):
        dest = root / relative_out
        if dest.is_symlink():
            raise ValueError("Unsafe draft destination")
        _safe_output_dir(root, relative_out.parent)
    (root / draft_path).write_text(draft, encoding="utf-8")
    _write_json(root, report_path, review)
    (root / patch_path).write_text(patch, encoding="utf-8")
    return {"draft": draft_path.as_posix(), "patch": patch_path.as_posix(),
            "review": report_path.as_posix(), "changes": bool(patch),
            "unresolved_request_count": len(pending),
            "possibly_lost_section_count": len(review["possibly_lost_sections"])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", required=True)
    args = parser.parse_args()
    result = build_rebuild(ROOT, args.module)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
