# Shared Agent Patch-First Policy

All subagents in `.opencode/agents/` operate under a strict read-and-propose contract:

## Registered document mode

When the invocation identifies `REGISTERED DOCUMENT MODE`, the provided target
and its document evidence report are the complete evidence contract. This mode
applies to any agent invoked for a registered target, and takes precedence over
legacy evidence workflows (not the safety or editorial rules below).

* Read the provided report first; only the target, that report, and exact paths
  in `sources` with a non-null `sha256` may be consulted or declared as evidence.
* Include the target in `inspected_sources` and list only files actually
  inspected. Every evidence claim must cite one of those paths. A diagram
  approval record is a recorded decision, not proof of current semantics.
* No other `output/` files, previous session artifacts, global inventory
  regeneration, repository-wide validation or formatting
  commands in this mode. Omit unsupported optional claims; return `BLOCKED`
  if essential evidence is unavailable. Do not invent or conceal sources.
* For missing visual or statistical evidence, include `evidence_requests` in
  the result per EVIDENCE_REQUEST_POLICY.md. Include inspected sources and
  evidence even on BLOCKED with requests. Never run the resolver yourself.
* Propose only the selected document. The Harness reconstructs and independently
  audits the candidate; human review remains mandatory.

For other invocations, the existing agent-specific source-first, statistics,
diagram, Javadoc and validation workflows retain their own contracts.

1. **No direct repository mutations**: Never modify, create, or delete tracked files directly (`write` and `edit` are disabled in `opencode.json`). Do not use shell commands (`sed -i`, redirection `>`, `tee`, `python` file writes, `git apply`, `git commit`, `git push`) to alter the working tree or Git history.
2. **Patch-only change proposals**: Whenever your task requires adding, updating, or deleting repository files, output a self-contained unified diff patch (`diff --git a/... b/...`) that passes `git apply --check --whitespace=error`.
3. **Mandatory patch metadata**: Precede every proposed patch with:
   - **ID**: `NNNN-short-description.patch`
   - **Objective**: What problem the patch solves
   - **Motivation**: Why the change is needed
   - **Scope**: Exact files affected
   - **Changes**: Concise technical summary
   - **Risks**: Potential side effects or ordering constraints
   - **Validation**: Commands to verify the patch
   - **Dependencies**: Prior patch IDs required, or `None`
4. **Source-of-truth grounding**: Inspect the actual `compiler.*` source tree under `src/main/java/compiler/` and tests under `src/test/java/` before making claims. Never invent metrics, classes, packages, or behavior.
5. **Handoff & logging**: Do NOT write to `/.opencode/log.txt` (deprecated). Include any necessary update to `handoff/HANDOFF.txt` inside the proposed patch or report the status summary for the user to record upon approval.

## Published documentation

Architecture, sequence, dependency, state and flow diagrams belong in external Mermaid sources. Do not draw them with text characters, indented code, fenced blocks or TXT files. Code, grammar, formal notation, console output, logs and informational directory trees are valid. Ground project commands in the POM and actual scripts.

Writers introduce each chapter's question and explain significant figures and tables in context. Identify the question a figure answers, check the catalog and reuse reviewed sources. For a missing or unreadable view, cite its purpose, source files and required detail through EVIDENCE_REQUEST_POLICY.md. Use the diagram architect or existing generator correction workflow, preserve relationships and record the reason for any split. Human review covers meaning, explanatory depth and legibility at publication size.

## Machine-readable result contract (required for every OpenCode invocation)

Print exactly one single-line `HARNESS_RESULT_JSON: {...}` marker on stdout.
The JSON MUST include:

- `outcome`: `NO_CHANGES`, `PATCH_PROPOSED`, or `BLOCKED`.
- `reason`: a nonempty explanation of the decision.
- For `NO_CHANGES` or `PATCH_PROPOSED`, `inspected_sources`: nonempty list of
  **existing repository-relative file paths** that were actually inspected.
- `evidence`: nonempty list of objects `{"path": "one/inspected/file", "detail": "what was checked"}`.
  Each path must occur in `inspected_sources`.
- For `PATCH_PROPOSED`, `metadata`: a JSON object with nonempty string fields
  `id`, `objective`, `motivation`, `scope`, `changes`, `risks`, `validation`,
  and `dependencies` (use `"None"` where applicable).

A `NO_CHANGES` result must not include a diff. A `BLOCKED` result must have a
reason and must not include a diff. A `PATCH_PROPOSED` result must be followed
by the **raw** unified diff (`diff --git a/... b/...`) as the final content of
stdout, without Markdown fences or trailing prose. Keep the JSON marker and
metadata before the diff, never inside it. The orchestrator checks patch
applicability read-only with `git apply --check --whitespace=error` and rejects
missing, empty or malformed results. Agent success does not authorize applying
or committing any patch.

Example of a no-change result (replace the source/evidence with actual checks):

```text
HARNESS_RESULT_JSON: {"outcome":"NO_CHANGES","reason":"Verified current output","inspected_sources":["pom.xml"],"evidence":[{"path":"pom.xml","detail":"Checked compiler configuration"}]}
```

## Deterministic edits (preferred for PATCH_PROPOSED)

Instead of hand-writing `@@` hunk offsets and context, put an `edits` array in
**the same single-line** `HARNESS_RESULT_JSON` report. Each element must have
exactly `{"path": "existing/repository/file", "old": "exact current text",
"new": "replacement text"}`. Escape newlines as `\n` in the JSON string.
Use sufficient literal surrounding text so each `old` occurs exactly once in
its original file. Prefer short edits focused on one verified finding.

When `edits` is provided, output **no** `diff --git` block. The HARNESS checks
paths and unique non-overlapping anchors, constructs the unified diff using
Python, and runs `git apply --check --whitespace=error`. It never modifies
tracked files. Keep the same `metadata`, `inspected_sources` and `evidence`
requirements. Existing raw diffs remain accepted for compatibility, but **do
not combine** a raw diff and structured edits. The structured route currently
replaces text in existing UTF-8 files that end with a newline; use a raw diff
for new files or binary changes.

If an output is rejected, recheck the current file; do **not** repeat an
invalid old diff, and do not emit multiple `HARNESS_RESULT_JSON` markers.
