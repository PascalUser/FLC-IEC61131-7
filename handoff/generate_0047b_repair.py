#!/usr/bin/env python3
"""Structural, patch-first repair generator for the 0047 HARNESS integration.

Reads CURRENT run_all_agents.py; writes a reviewable Git patch under handoff/.
Never edits tracked sources. Refuses ambiguous/incompatible Python structure.

Usage: python3 handoff/generate_0047b_repair_v3.py --root .
"""
from __future__ import annotations

import argparse
import ast
import copy
import difflib
import re
import subprocess
import sys
from pathlib import Path


class UnexpectedStructure(ValueError):
    pass


def single(nodes, name):
    if len(nodes) != 1:
        raise UnexpectedStructure(f"Expected exactly one {name}; found {len(nodes)}")
    return nodes[0]


def named_node(tree: ast.Module, name: str, kind):
    return single([n for n in tree.body if isinstance(n, kind) and getattr(n, "name", None) == name], name)


class Rewriter:
    def __init__(self, source: str):
        self.original = source
        self.lines = source.splitlines(keepends=True)
        self.tree = ast.parse(source)
        self.edits: list[tuple[int, int, str, str]] = []
        self.notes = []

    def text(self, node):
        return "".join(self.lines[node.lineno - 1:node.end_lineno])

    def replace(self, node, code: str, label: str):
        self.edit(node.lineno-1, node.end_lineno, code, label)

    def edit(self, start: int, end: int, code: str, label: str):
        if not code.endswith("\n"):
            code += "\n"
        if "".join(self.lines[start:end]) == code:
            self.notes.append(label + " (unchanged)")
            return
        self.edits.append((start, end, code, label))
        self.notes.append(label)

    def after(self, node, code: str, label: str):
        self.edit(node.end_lineno, node.end_lineno, code, label)

    def before(self, node, code: str, label: str):
        self.edit(node.lineno - 1, node.lineno - 1, code, label)

    def produce(self):
        items = sorted(self.edits, key=lambda e: (e[0], e[1]))
        for a, b in zip(items, items[1:]):
            if a[1] > b[0] or (a[0] == a[1] == b[0] == b[1]):
                raise UnexpectedStructure(f"Overlapping repairs: {a[3]} and {b[3]}")
        lines = self.lines[:]
        for start, end, code, _ in reversed(items):
            lines[start:end] = [code]
        result = "".join(lines)
        ast.parse(result, filename="run_all_agents.py")
        return result


def auditor_import(root: Path) -> str:
    scripts = root / "scripts"
    found = []
    for path in scripts.glob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SyntaxError):
            continue
        funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "audit_module"]
        if len(funcs) == 1:
            found.append("scripts." + path.stem)
    if len(found) != 1:
        raise UnexpectedStructure("Expected one top-level audit_module in scripts/*.py; found " + repr(found))
    return found[0]


def revise_module(source: str, module: str) -> tuple[str, list[str]]:
    r = Rewriter(source)
    tree = r.tree

    # Imports: insert before first program statement, preserving the original imports.
    if not any(isinstance(n, ast.ImportFrom) and n.module == module and any(a.name == "audit_module" for a in n.names) for n in tree.body):
        n = single([n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "scripts.agent_repair"], "agent_repair import")
        r.after(n, f"from {module} import audit_module\n", "auditor import")
    else:
        r.notes.append("auditor import already exists")
    if not any(isinstance(n, ast.ImportFrom) and n.module == "scripts.evidence_requests" for n in tree.body):
        n = single([n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "scripts.agent_edits"], "agent_edits import")
        r.after(n, "from scripts.evidence_requests import normalize_request, register_requests, list_requests\n", "request imports")

    state = named_node(tree, "StepState", ast.ClassDef)
    state_names = [n.targets[0].id for n in state.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)]
    if "REVIEW_REQUIRED" not in state_names:
        failed = single([n for n in state.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "FAILED" for t in n.targets)], "StepState.FAILED")
        r.before(failed, '    REVIEW_REQUIRED = "REVIEW_REQUIRED"\n', "review enum")

    transition_assign = single([n for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign)) and any(isinstance(t, ast.Name) and t.id == "ALLOWED_TRANSITIONS" for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))], "ALLOWED_TRANSITIONS assignment")
    original_expr = transition_assign.value
    if not isinstance(original_expr, ast.Dict):
        raise UnexpectedStructure("ALLOWED_TRANSITIONS must be a dictionary")
    new_expr = copy.deepcopy(original_expr)
    def state_ref(n):
        return n.attr if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "StepState" else None
    keys = [state_ref(k) for k in new_expr.keys]
    if "RUNNING" not in keys:
        raise UnexpectedStructure("ALLOWED_TRANSITIONS lacks RUNNING state")
    running = new_expr.values[keys.index("RUNNING")]
    if not isinstance(running, (ast.Set, ast.Call)) or not isinstance(running, ast.Set):
        raise UnexpectedStructure("RUNNING must use a static state set")
    changed_transition = False
    if "REVIEW_REQUIRED" not in [state_ref(n) for n in running.elts]:
        running.elts.append(ast.Attribute(value=ast.Name(id="StepState", ctx=ast.Load()), attr="REVIEW_REQUIRED", ctx=ast.Load()))
        changed_transition = True
    if "REVIEW_REQUIRED" not in keys:
        new_expr.keys.insert(keys.index("SUCCEEDED") + 1 if "SUCCEEDED" in keys else len(keys),
                             ast.Attribute(value=ast.Name(id="StepState", ctx=ast.Load()), attr="REVIEW_REQUIRED", ctx=ast.Load()))
        new_expr.values.insert(keys.index("SUCCEEDED") + 1 if "SUCCEEDED" in keys else len(keys),
                               ast.Call(func=ast.Name(id="set", ctx=ast.Load()), args=[], keywords=[]))
        changed_transition = True
    if changed_transition:
        oldstmt = r.text(transition_assign)
        prefix = oldstmt.split("=", 1)[0].rstrip() + " = "
        output = prefix + ast.unparse(ast.fix_missing_locations(new_expr)) + "\n"
        r.replace(transition_assign, output, "review transitions")

    record = named_node(tree, "StepRecord", ast.ClassDef)
    names = {n.target.id for n in record.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
    missing_fields = []
    if "evidence_request_ids" not in names:
        missing_fields.append("    evidence_request_ids: List[str] = field(default_factory=list)\n")
    if "document_audit_status" not in names:
        missing_fields.append("    document_audit_status: Optional[str] = None\n")
    if missing_fields:
        first_method = single([n for n in record.body if isinstance(n, ast.FunctionDef) and n.name == "transition_to"], "StepRecord.transition_to")
        r.before(first_method, "".join(missing_fields) + "\n", "request / audit dataclass fields")
    transition_method = single([n for n in record.body if isinstance(n, ast.FunctionDef) and n.name == "transition_to"], "transition_to")
    method_code = r.text(transition_method)
    if "StepState.REVIEW_REQUIRED" not in method_code:
        pat = r"(elif new_state in \{[^\n}]*)StepState\.SKIPPED"
        method_code, count = re.subn(pat, r"\1StepState.SKIPPED, StepState.REVIEW_REQUIRED", method_code)
        if count != 1:
            raise UnexpectedStructure("Cannot locate StepRecord terminal timestamp condition")
        r.replace(transition_method, method_code, "review completion timestamp")

    # Source-first module restriction. Insert before DEFAULT_MODULES, preserving existing defaults.
    if "SOURCE_FIRST_MODULES" not in source:
        base = single([n for n in tree.body if isinstance(n, (ast.AnnAssign, ast.Assign)) and any(isinstance(t, ast.Name) and t.id == "DEFAULT_MODULES" for t in ([n.target] if isinstance(n, ast.AnnAssign) else n.targets))], "DEFAULT_MODULES")
        r.before(base, 'SOURCE_FIRST_MODULES = frozenset({"compiler", "lexer", "parser", "ast", "generator", "repository"})\n\n', "supported modules")

    pipe = named_node(tree, "build_pipeline", ast.FunctionDef)
    pipeline = r.text(pipe)
    if "source_first_docs" not in [a.arg for a in pipe.args.args + pipe.args.kwonlyargs]:
        sig = pipeline.splitlines(keepends=True)
        sig_end = pipe.body[0].lineno - pipe.lineno
        header = "".join(sig[:sig_end]); body = "".join(sig[sig_end:])
        m = re.search(r"(?m)^\)\s*(?:->.*)?:\s*$", header)
        if not m:
            raise UnexpectedStructure("build_pipeline signature format not recognized")
        header = header[:m.start()] + '    source_first_docs: bool = False,\n' + header[m.start():]
        pipeline = header + body
    if "Unsupported source-first modules:" not in pipeline:
        m = re.search(r"(?m)^    steps(?:\s*:\s*[^=]+)?\s*=", pipeline)
        if not m:
            raise UnexpectedStructure("Missing first steps assignment in build_pipeline")
        prefix = ('    if source_first_docs:\n'
                  '        unsupported = sorted(set(modules) - SOURCE_FIRST_MODULES)\n'
                  '        if unsupported:\n'
                  '            raise ValueError("Unsupported source-first modules: " + ", ".join(unsupported))\n')
        pipeline = pipeline[:m.start()] + prefix + pipeline[m.start():]

    if 'step_id=f"module_evidence_{clean_pkg}"' not in pipeline:
        stephead = re.search(r"(?m)^        steps\.append\(\n\s*StepSpec\(\n\s*step_id=f[\"']docs_update_\{clean_pkg\}[\"']", pipeline)
        if not stephead:
            raise UnexpectedStructure("Unable to find module documentation step in build_pipeline")
        before_agent = '''        if source_first_docs:
            steps.extend([
                StepSpec(
                    step_id=f"module_evidence_{clean_pkg}",
                    description=f"Extract current code evidence for {clean_pkg}",
                    command=["python3", "scripts/extract_module_evidence.py", "--modules", clean_pkg],
                    kind="script", blocking=True,
                ),
                StepSpec(
                    step_id=f"docs_source_first_{clean_pkg}",
                    description=f"Rebuild {clean_pkg} documentation from current evidence",
                    command=["python3", "scripts/rebuild_module_documentation.py", "--module", clean_pkg],
                    kind="script", blocking=True,
                ),
            ])
'''
        pipeline = pipeline[:stephead.start()] + before_agent + pipeline[stephead.start():]
    if 'step_id=f"docs_audit_{clean_pkg}"' not in pipeline:
        # Insert after docs_update append, before the subsequent top-level steps.extend.
        m = re.search(r"(?m)^    steps\.extend\(\s*\[", pipeline)
        if not m:
            raise UnexpectedStructure("Unable to locate end of per-module steps")
        after_agent = '''        if source_first_docs:
            steps.append(StepSpec(
                step_id=f"docs_audit_{clean_pkg}",
                description=f"Independently audit source-first documentation for {clean_pkg}",
                command=["audit_module", clean_pkg], kind="audit", blocking=True,
            ))

'''
        pipeline = pipeline[:m.start()] + after_agent + pipeline[m.start():]
    if pipeline != r.text(pipe):
        ast.parse(pipeline)  # check as standalone function
        r.replace(pipe, pipeline, "source-first pipeline")

    # Coverage status is not SUCCESS when review is pending.
    areas = single([n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "FUNCTIONAL_AREAS" for t in n.targets)], "FUNCTIONAL_AREAS")
    area_text = r.text(areas)
    if '"module_evidence_"' not in area_text:
        pat = r'("technical_documentation"\s*:\s*\()([^)]*)(\))'
        def update(m):
            return m.group(1) + m.group(2).rstrip() + ', "module_evidence_", "docs_source_first_", "docs_audit_"' + m.group(3)
        area_text, k = re.subn(pat, update, area_text, count=1)
        if k != 1:
            raise UnexpectedStructure("Cannot locate technical_documentation coverage")
        r.replace(areas, area_text, "technical document coverage")

    validator = named_node(tree, "validate_agent_output", ast.FunctionDef)
    if not any(isinstance(n, ast.FunctionDef) and n.name == "_validate_agent_output_legacy" for n in tree.body):
        legacy = r.text(validator).replace("def validate_agent_output(", "def _validate_agent_output_legacy(", 1)
        wrapper = '''

def validate_agent_output(output_text: str, repo_root: Path) -> dict:
    """Check the legacy contract and validate all requests before writing a registry."""
    validated = _validate_agent_output_legacy(output_text, repo_root)
    lines = [line[len(AGENT_RESULT_PREFIX):].strip() for line in output_text.splitlines()
             if line.startswith(AGENT_RESULT_PREFIX)]
    if len(lines) != 1:
        raise ValueError("expected exactly one HARNESS_RESULT_JSON line")
    report = json.loads(lines[0])
    requests = report.get("evidence_requests", [])
    if not isinstance(requests, list) or len(requests) > 100:
        raise ValueError("evidence_requests must be a list of at most 100 requests")
    if validated["outcome"] == "BLOCKED" and requests:
        raise ValueError("BLOCKED result cannot include evidence requests")
    inspected = set(validated.get("inspected_sources", []))
    for request in requests:
        try:
            normalized = normalize_request(repo_root, request)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise ValueError("Invalid evidence request: " + str(exc)) from exc
        if not set(normalized["source_files"]).issubset(inspected):
            raise ValueError("Evidence request sources must be inspected_sources")
    validated["evidence_requests"] = requests
    return validated
'''
        r.replace(validator, legacy + wrapper + "\n", "validated evidence requests")

    resumed = named_node(tree, "load_previous_succeeded", ast.FunctionDef)
    recovered = r.text(resumed)
    if "evidence_request_ids=" not in recovered:
        recovered, num = re.subn(r'(?m)^(\s*)evidence=list\(item\.get\("evidence"\) or \[\]\),\s*$',
                                  r'\g<0>\n\1evidence_request_ids=list(item.get("evidence_request_ids") or []),\n\1document_audit_status=item.get("document_audit_status"),', recovered, count=1)
        if num != 1:
            raise UnexpectedStructure("Cannot find StepRecord restoration in load_previous_succeeded")
        r.replace(resumed, recovered, "restore evidence trace on resume")

    persist = named_node(tree, "persist_manifest", ast.FunctionDef)
    persist_text = r.text(persist)
    if '"review_required":' not in persist_text:
        raise UnexpectedStructure("persist_manifest missing review_required flag")
    if 'rec.state == StepState.REVIEW_REQUIRED' not in persist_text:
        persist_text, k = re.subn(r'"review_required":\s*any\(rec\.agent_outcome\s*==\s*"PATCH_PROPOSED"\s+for rec in records\)',
            '"review_required": any(rec.agent_outcome == "PATCH_PROPOSED" or\n                               rec.state == StepState.REVIEW_REQUIRED for rec in records)', persist_text, count=1)
        if k != 1:
            raise UnexpectedStructure("Unrecognized review_required manifest expression")
        r.replace(persist, persist_text, "manifest review flag")

    # New independent audit must use 0046, not the mere Git applicability check.
    audit = '''def run_source_first_audit(spec: StepSpec, rec: StepRecord) -> None:
    """Run an independent source audit. No proposed patch is applied here."""
    module = spec.step_id.removeprefix("docs_audit_")
    rec.transition_to(StepState.RUNNING)
    started = time.monotonic()
    try:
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
        if status == "EVIDENCE_VALIDATED" and (lost or pending):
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


'''
    execfn = named_node(tree, "execute_step", ast.FunctionDef)
    exec_text = r.text(execfn)
    if "run_source_first_audit(spec, rec)" not in exec_text:
        exec_text, k = re.subn(r'(?m)^(    command = list\(spec\.command\))',
                               '    if spec.kind == "audit":\n        run_source_first_audit(spec, rec)\n        return\n\\1', exec_text, count=1)
        if k != 1:
            raise UnexpectedStructure("Cannot find command initialization in execute_step")
    if "rec.evidence_request_ids" not in exec_text:
        needle = '        rec.evidence = agent_result["evidence"]'
        if exec_text.count(needle) != 1:
            raise UnexpectedStructure("Cannot find agent result assignment in execute_step")
        registration = '''        # validate_agent_output has already normalized every proposal without writes.
        try:
            proposals = agent_result.get("evidence_requests", [])
            if proposals:
                rec.evidence_request_ids = [req["id"] for req in register_requests(ROOT, proposals)]
        except (ValueError, KeyError, TypeError, OSError) as exc:
            rec.transition_to(StepState.FAILED,
                              reason="invalid-evidence-requests: " + str(exc),
                              returncode=1, duration_sec=elapsed)
            print(f"[{rec.state.value}] {spec.step_id}: {rec.reason}")
            return
'''
        exec_text = exec_text.replace(needle + "\n", needle + "\n" + registration, 1)
    if exec_text != r.text(execfn):
        r.replace(execfn, exec_text, "audit dispatch / request registration")
    if not any(isinstance(n, ast.FunctionDef) and n.name == "run_source_first_audit" for n in tree.body):
        r.before(execfn, audit, "independent 0046 audit bridge")

    parse = named_node(tree, "parse_args", ast.FunctionDef)
    parse_text = r.text(parse)
    if '"--source-first-docs"' not in parse_text:
        m = re.search(r'(?m)^    parser\.add_argument\(\s*\n\s*"--skip-opencode"', parse_text)
        if not m:
            raise UnexpectedStructure("Cannot locate --skip-opencode argument")
        parse_text = parse_text[:m.start()] + '''    parser.add_argument(
        "--source-first-docs", action="store_true",
        help="Enable source-first inventories, document rebuilds and independent audits.",
    )
''' + parse_text[m.start():]
        r.replace(parse, parse_text, "source-first CLI argument")

    main = named_node(tree, "main", ast.FunctionDef)
    main_text = r.text(main)
    if "source_first_docs=args.source_first_docs" not in main_text:
        m = re.search(r'(?ms)^    specs = build_pipeline\(.*?^    \)\n', main_text)
        if not m:
            raise UnexpectedStructure("Cannot locate build_pipeline invocation in main")
        orig = m.group(0)
        call = orig.replace('        include_legacy_stats=args.include_legacy_stats and not args.skip_legacy_stats,\n',
                            '        include_legacy_stats=args.include_legacy_stats and not args.skip_legacy_stats,\n        source_first_docs=args.source_first_docs,\n')
        if call == orig:
            raise UnexpectedStructure("Unrecognized build_pipeline keyword arguments")
        # Unsupported modules are normal input errors (not tracebacks).
        call = "    try:\n" + "".join("    " + line for line in call.splitlines(keepends=True)) + (
              '    except ValueError as exc:\n'
              '        print("ERROR: " + str(exc), file=sys.stderr)\n'
              '        return 2\n')
        main_text = main_text[:m.start()] + call + main_text[m.end():]
    # A review-required source-first audit also blocks building unapproved thesis output.
    thesis_guard = 'item.agent_outcome == "PATCH_PROPOSED" for item in records'
    if thesis_guard in main_text:
        main_text = main_text.replace(thesis_guard,
            'item.agent_outcome == "PATCH_PROPOSED" or item.state == StepState.REVIEW_REQUIRED\n            for item in records', 1)
    review_print = 'if any(r.agent_outcome == "PATCH_PROPOSED" for r in records):'
    if review_print in main_text:
        main_text = main_text.replace(review_print,
             'if any(r.agent_outcome == "PATCH_PROPOSED" or r.state == StepState.REVIEW_REQUIRED\n           for r in records):', 1)
    if main_text != r.text(main):
        r.replace(main, main_text, "source-first CLI orchestration / review")

    new = r.produce()
    # Ensure never delete the existing core functions by accident.
    after = ast.parse(new)
    for key in ("main", "execute_step", "parse_args", "build_pipeline", "persist_manifest", "StepRecord"):
        assert len([n for n in after.body if getattr(n, "name", None) == key]) == 1, key
    return new, r.notes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("handoff/0047b-repair-source-first-orchestration.patch"))
    args = parser.parse_args()
    root = args.root.resolve()
    source = root / "run_all_agents.py"
    if not source.is_file() or not (root / "scripts/rebuild_module_documentation.py").is_file():
        parser.error("Missing local run_all_agents.py or 0045b documentation rebuilder")
    try:
        updated, notes = revise_module(source.read_text(encoding="utf-8"), auditor_import(root))
    except (ValueError, SyntaxError) as exc:
        print("No patch generated: " + str(exc), file=sys.stderr)
        return 2
    original = source.read_text(encoding="utf-8")
    if updated == original:
        print("Already integrated; no patch needed")
        return 0
    patch = 'diff --git a/run_all_agents.py b/run_all_agents.py\n' + ''.join(
        difflib.unified_diff(original.splitlines(keepends=True), updated.splitlines(keepends=True),
                             fromfile='a/run_all_agents.py', tofile='b/run_all_agents.py', n=3))
    destination = args.output if args.output.is_absolute() else root / args.output
    # Check patch with Git *before* offering it for application, without writing it to tracked paths.
    validation = subprocess.run(["git", "apply", "--check", "--whitespace=error", "-"],
                                cwd=root, input=patch, text=True, capture_output=True)
    if validation.returncode:
        print("Patch failed git apply --check: " + validation.stderr.strip(), file=sys.stderr)
        return 2
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(patch, encoding="utf-8")
    print("Generated verified patch:", destination)
    print("Changes:", ", ".join(notes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
