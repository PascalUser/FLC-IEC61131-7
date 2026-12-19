#!/usr/bin/env python3
"""Run offline Harness acceptance from the host in a disposable source snapshot.

No provider calls, no publication, no changes to the original Git index or HEAD.
The snapshot and per-stage logs are kept in ignored output/ for inspection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ROOT_FILES = {"README.md", "pom.xml", "run_all_agents.py", "opencode.json",
              "Dockerfile", "docker-compose.yml", "entrypoint.sh", "requirements.txt",
              ".gitignore", ".dockerignore", ".env.example"}
SOURCE_DIRS = {"src", "scripts", "doc", "config", ".opencode"}
PARSER_STEPS = ("module_evidence_parser", "docs_source_first_parser", "docs_audit_parser")
APPROVED = ("parser_class_diagram_initialization_composite.mmd", "parser_package_flowchart.mmd")
REQUESTS = {"java_file_count_by_package": "FULFILLED", "package_imports": "FULFILLED",
            "grammar_production_count": "DEFERRED", "acceptance_generator_correction": "DEFERRED"}


def git(root: Path, *args: str) -> bytes:
    # Do not let an inherited GIT_DIR/GIT_WORK_TREE redirect snapshot commands.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    result = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *args],
                            env=env, capture_output=True, check=True, timeout=120)
    return result.stdout


def names(root: Path, *args: str) -> set[str]:
    return {os.fsdecode(value) for value in git(root, "ls-files", "-z", *args).split(b"\0") if value}


def source_path(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"Unsafe source path: {relative}")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Unsafe source symlink: {relative}")
    return current


def source_names(root: Path) -> list[str]:
    tracked = names(root, "--cached")
    forbidden = sorted(p for p in tracked if p.startswith(("output/", "handoff/", "doc/assets/rendered_diagrams/"))
                       or p in {"doc/stats.json", "doc/stats_general.json", "doc/_synthesis_context.json"})
    if forbidden:
        raise ValueError("Generated or handoff paths still tracked: " + ", ".join(forbidden))
    if any(p != ".env.example" and any(part == ".env" or part.startswith(".env.")
                                       for part in Path(p).parts) for p in tracked):
        raise ValueError("A real environment file is tracked; remove it from the index before acceptance")
    # Include current unstaged edits and new non-ignored source files, not HEAD's old bytes.
    candidates = tracked | names(root, "--others", "--exclude-standard")
    selected = []
    for relative in sorted(candidates):
        path = Path(relative)
        if relative not in ROOT_FILES and path.parts[0] not in SOURCE_DIRS:
            continue
        if relative != ".env.example" and any(p == ".env" or p.startswith(".env.") for p in path.parts):
            if relative in tracked:
                raise ValueError(f"Environment file is tracked: {relative}")
            continue
        if any(p in {".git", "output", "target", "node_modules", "__pycache__", ".venv"} for p in path.parts):
            continue
        file = source_path(root, relative)
        if file.is_file():
            selected.append(relative)
        elif file.exists():
            raise ValueError(f"Not a regular source file: {relative}")
        # A tracked file deleted in the working tree must remain absent in the copy.
    return selected


def fingerprint(root: Path, paths: list[str]) -> dict[str, str]:
    result = {}
    for relative in paths:
        path = source_path(root, relative)
        mode = stat.S_IMODE(path.stat().st_mode)
        result[relative] = f"{mode:o}:" + hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def make_snapshot(root: Path, target: Path) -> dict[str, str]:
    paths = source_names(root)
    missing = ROOT_FILES - set(paths)
    if missing:
        raise ValueError("Required source/configuration files missing: " + ", ".join(sorted(missing)))
    before = fingerprint(root, paths)
    target.mkdir()
    for relative in paths:
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path(root, relative), dest)
    if fingerprint(target, paths) != before or fingerprint(root, source_names(root)) != before:
        raise ValueError("Source changed during snapshot; stop concurrent editing and retry")
    # Private baseline only. No original history, remotes, hooks, or credentials copied.
    git(target, "init", "-q", "--template=")
    git(target, "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false", "add", "-f", "--", ".")
    git(target, "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
        "-c", "user.name=Harness acceptance", "-c", "user.email=acceptance@invalid",
        "commit", "-qm", "Isolated acceptance source snapshot")
    return before


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_requests(workspace: Path) -> None:
    common = {"module": "parser", "requested_by": "acceptance", "priority": "NORMAL"}
    parser = "src/main/java/compiler/parser/Parser.y"
    source = "src/main/java/compiler/parser/Parser.java"
    proposals = [
        {**common, "type": "METRIC_REQUEST", "subject": "java_file_count_by_package",
         "purpose": "Check reproducible package counts and generated chart", "source_files": [source]},
        {**common, "type": "DIAGRAM_REQUEST", "subject": "package_imports",
         "purpose": "Check source-bound import graph without publication", "source_files": [source]},
        {**common, "type": "METRIC_REQUEST", "subject": "grammar_production_count",
         "purpose": "Check unsupported measurement is deferred, not guessed", "source_files": [parser]},
        {**common, "type": "GENERATOR_CORRECTION_REQUEST", "subject": "acceptance_generator_correction",
         "purpose": "Check generator corrections remain reviewable proposals", "source_files": [parser]},
    ]
    out = workspace / "output"
    out.mkdir(exist_ok=True)
    (out / "acceptance-requests.json").write_text(json.dumps(proposals, indent=2) + "\n", encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify_results(workspace: Path) -> dict:
    output = workspace / "output"
    manifest = read_json(output / "acceptance-parser.json")
    steps = {row["step_id"]: row["state"] for row in manifest["steps"]}
    for step in PARSER_STEPS:
        require(steps.get(step) in {"SUCCEEDED", "REVIEW_REQUIRED"}, f"Parser step did not complete: {step}")
    require(steps.get("docs_update_parser") == "SKIPPED", "Offline agent step was not skipped")
    registry = {row["subject"]: row for path in (output / "requests/registry").glob("*.json")
                if (row := read_json(path))["requested_by"] == "acceptance"}
    require({name: row["status"] for name, row in registry.items()} == REQUESTS,
            "Unexpected evidence request outcomes")
    for subject, row in registry.items():
        if row["status"] == "DEFERRED":
            require(row["artifact"] is None, f"Deferred request has an artifact: {subject}")
            continue
        artifact = row["artifact"]
        path = source_path(workspace, artifact["path"])
        require(path.is_relative_to(output / "requests/artifacts"), "Evidence artifact outside registry output")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == artifact["sha256"], "Evidence hash mismatch")
    catalog = read_json(output / "diagram_catalogs/parser.json")
    by_path = {row["path"]: row for row in catalog["diagrams"]}
    for name in APPROVED:
        require(by_path.get("doc/diagram/" + name, {}).get("status") == "PUBLISHED_REVIEWED",
                f"Expected current author approval: {name}")
    audit = read_json(output / "document_audits/parser.json")
    require(audit["status"] in {"EVIDENCE_VALIDATED", "REVIEW_REQUIRED"}, "Independent audit blocked")
    require(not any(item.get("severity") == "BLOCKER" for item in audit["findings"]), "Audit contains blockers")
    stats = read_json(output / "evidence/stats_general.json")
    context = read_json(output / "synthesis/context.json")
    require(context["thesis_view"]["stats"] == stats, "Synthesis statistics disagree with canonical snapshot")
    require((output / "charts/general_statistics.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),
            "Canonical chart is not PNG")
    with zipfile.ZipFile(output / "Tesis.docx") as document:
        require(document.testzip() is None and "word/document.xml" in document.namelist(), "Invalid thesis DOCX")
        require(any(name.startswith("word/media/") for name in document.namelist()), "Thesis has no embedded figures")
    return {"parser_steps": {key: steps[key] for key in PARSER_STEPS}, "request_states": REQUESTS,
            "document_audit": audit["status"], "current_approved_diagrams": list(APPROVED),
            "jacoco_line_coverage_available": stats.get("jacoco_line_coverage") is not None}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven", action="store_true", help="Also run Maven verify in the isolated copy (may download dependencies)")
    args = parser.parse_args(argv)
    root = ROOT.resolve()
    require(Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel")).strip()).resolve() == root,
            "Run against the repository root")
    for relative in ("output", "output/final_acceptance"):
        source_path(root, relative).mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=root / "output/final_acceptance"))
    workspace = run / "workspace"
    report: dict[str, Any] = {
        "schema_version": 1, "status": "FAILED", "provider_calls_requested": False,
        "maven_requested": args.maven, "stages": [], "limitations": [
            "No live provider or browser UI interaction; unit tests cover review operations.",
            "Review-required results are not semantic approval.",
            "Maven verification is optional; no existing target/ coverage report is copied."]}
    print("Acceptance report:", run.relative_to(root) / "report.json", flush=True)

    def save():
        (run / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    def stage(name, command, timeout=1200):
        print(f"[RUNNING] {name}", flush=True)
        log = run / (name + ".log")
        row = {"name": name, "log": log.name}
        try:
            with log.open("xb") as stream:
                completed = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                           stdout=stream, stderr=subprocess.STDOUT,
                                           timeout=timeout, check=False)
            row.update(returncode=completed.returncode, status="PASSED" if completed.returncode == 0 else "FAILED")
        except (OSError, subprocess.TimeoutExpired) as stage_exc:
            row.update(status="FAILED", error=type(stage_exc).__name__)
        report["stages"].append(row)
        print(f"[{row['status']}] {name} — {log.relative_to(root)}", flush=True)
        save()
        return row["status"] == "PASSED"

    before = None
    try:
        before = make_snapshot(root, workspace)
        report["snapshot_source_count"] = len(before)
        report["snapshot_fingerprint"] = hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()
        write_requests(workspace)
        docker = ["docker", "compose"]
        prefix = docker + ["exec", "-T", "--interactive=false", "-u", "devuser"]
        isolated = prefix + ["-w", "/workspace/" + workspace.relative_to(root).as_posix(), "docs",
                             "env", "-u", "GOOGLE_GENERATIVE_AI_API_KEY", "-u", "OPENROUTER_API_KEY",
                             "FLC_HARNESS_SKIP_MAVEN=1"]
        require(stage("compose_config", docker + ["config", "--quiet"], 60), "Invalid Compose configuration")
        require(stage("container_smoke", prefix + ["docs", "bash", "scripts/test/system/smoke_docs_container.sh"], 180),
                "Container smoke failed")
        require(stage("workspace_evidence_parity", ["python3", "-m",
                                                     "scripts.test.system.verify_workspace_evidence"], 180),
                "Host and container document evidence differ")
        # Confirm the mounted snapshot is the one created on the host, not a stale image copy.
        marker = workspace / "output/acceptance-marker"
        marker.write_text(report["snapshot_fingerprint"], encoding="ascii")
        require(stage("snapshot_mount", isolated + ["python3", "-c",
                                                    "from pathlib import Path; import sys; sys.exit(Path('output/acceptance-marker').read_text() != sys.argv[1])",
                                                    report["snapshot_fingerprint"]], 60), "Snapshot not visible in the docs service")
        stage("unit_tests", isolated + ["python3", "-m", "unittest", "discover", "-s", "scripts/test/unit", "-p", "test_*_unit.py", "-q"])
        stage("integration_tests", isolated + ["python3", "-m", "unittest", "discover", "-s", "scripts/test/integration", "-p", "test_*_integration.py", "-q"])
        stage("runtime_lifecycle_verification", isolated + ["python3", "-m",
                                                             "scripts.test.system.verify_runtime_lifecycle"], 60)
        if args.maven:
            stage("maven_verify", isolated + ["mvn", "verify"], 1800)
        stage("statistics", isolated + ["python3", "scripts/src/generate_general_statistics.py"])
        stage("synthesis", isolated + ["python3", "scripts/src/synthesize_thesis_context.py"])
        stage("diagram_candidates", isolated + ["python3", "scripts/src/generate_diagrams.py", "all"])
        stage("register_requests", isolated + ["python3", "scripts/src/evidence_requests.py", "register",
                                               "--input", "output/acceptance-requests.json"])
        stage("parser_offline", isolated + ["python3", "run_all_agents.py", "--source-first-docs", "--modules", "parser",
                                            "--only", ",".join(PARSER_STEPS), "--skip-opencode", "--skip-thesis", "--state-file", "output/acceptance-parser.json"])
        stage("documents_offline", isolated + ["python3", "run_all_agents.py", "--documents",
                                               "readme,thesis-09-harness,patch-protocol", "--skip-opencode",
                                               "--state-file", "output/acceptance-documents.json"])
        stage("document_lifecycle_verification", isolated + ["python3", "-m",
                                                              "scripts.test.system.verify_document_lifecycle"])
        stage("documentation_validation", isolated + ["python3", "scripts/src/validate_docs.py"])
        stage("repository_inventory", isolated + ["python3", "scripts/src/audit_repository_baseline.py"])
        stage("thesis_build", isolated + ["bash", "scripts/src/build_thesis.sh"])
        # Real review backend, no provider or publication.
        stage("review_inventory", isolated + ["python3", "-c",
                                              "from pathlib import Path; from scripts.src.review_manager import inventory; "
                                              "r=inventory(Path.cwd(), 'parser'); "
                                              "paths=[x['path'] for x in r['items'] if x['status']=='PUBLISHED_REVIEWED']; "
                                              "assert all('doc/diagram/'+x in paths for x in " + repr(APPROVED) + "); print(paths)"])
        report["evidence"] = verify_results(workspace)
        require(report["evidence"]["jacoco_line_coverage_available"] == args.maven,
                "JaCoCo coverage availability disagrees with --maven")
        require(all(row["status"] == "PASSED" for row in report["stages"]), "One or more acceptance stages failed")
        report["status"] = "PASSED_OFFLINE"
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if before is not None:
            try:
                original_unchanged = fingerprint(root, source_names(root)) == before
                snapshot_unchanged = fingerprint(workspace, list(before)) == before
                # Git status catches new persistent source paths as well as changes/deletions.
                snapshot_clean = not git(workspace, "status", "--porcelain", "--untracked-files=all").strip()
                report["source_protection"] = {"original_unchanged": original_unchanged,
                                               "snapshot_unchanged": snapshot_unchanged, "snapshot_git_clean": snapshot_clean}
                if not (original_unchanged and snapshot_unchanged and snapshot_clean):
                    report["status"] = "FAILED"
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                report["source_protection_error"] = str(exc)
                report["status"] = "FAILED"
        save()
    print(f"Acceptance: {report['status']} — {run.relative_to(root) / 'report.json'}", flush=True)
    return 0 if report["status"] == "PASSED_OFFLINE" else 1


if __name__ == "__main__":
    raise SystemExit(main())