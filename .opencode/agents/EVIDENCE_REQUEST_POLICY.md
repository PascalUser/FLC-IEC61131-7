# Source-Backed Evidence Requests (0043)

An agent must **request** missing measurements and diagrams, never reuse a number,
caption or diagram from an existing Markdown document as proof. All requests
are proposals and are not considered fulfilled merely because the agent says so.

## Registered documents

Check each evidence-gap finding. Reuse a relevant verified figure or metric.
If the chapter still lacks evidence, include an `evidence_requests` array
on the single result line. Use the invoked agent as `requested_by`, the
underlying module (for example `parser`) and inspected, listed sources only.
Use `NO_CHANGES` for requests alone, `PATCH_PROPOSED` for independent edits,
or `BLOCKED` with sources, evidence and requests for an essential gap.
Never claim a requested result or insert a placeholder. If no eligible source
exists, explain why in the reason. The Harness resolves only the returned IDs.
Supported measurements are `java_file_inventory` and `java_file_count_by_package`
(the latter includes a PNG). Diagram subjects include `package_imports` and
`initialization_composite`. Ask for a specific new subject when these do not
answer the question. Unsupported subjects are deferred for human review.

## Request object

A proposal has exactly the following fields:

```json
{
  "type": "METRIC_REQUEST",
  "module": "parser",
  "subject": "grammar_production_count",
  "requested_by": "doc-writer",
  "purpose": "Document the count of grammar productions with a reproducible extractor",
  "source_files": ["src/main/java/compiler/parser/Parser.y"],
  "priority": "NORMAL"
}
```

Types: `METRIC_REQUEST`, `DIAGRAM_REQUEST`, `GENERATOR_CORRECTION_REQUEST`.
Priorities: `LOW`, `NORMAL`, `HIGH`. `subject` is an identifier for a proposed
measurement or diagram, **not a claimed number**. The sources must exist and
be Java, Bison or JFlex files in `src/`. Diagram and generator-correction requests may also
cite a `scripts/src/*.py` implementation. No old documentation is valid source
support. The registry binds sources to content hashes at registration.

For DIAGRAM_REQUEST, state the architectural question in `purpose` and cite
actual implementation files. A pattern diagram is structural evidence, not a
benchmark. Use supported subjects listed in `scripts/src/diagram_evidence.py`;
other subjects remain DEFERRED until a reviewed generator exists.

A proposed request can be included in an agent's `HARNESS_RESULT_JSON` as the
extra field `evidence_requests: [ ... ]`. In source-first mode the orchestrator
registers valid requests and resolves them after the agent. Reviewers may also
save a JSON array to an untracked inbox in `output/` and run:

```sh
python3 scripts/src/evidence_requests.py register --input output/request-inbox.json
python3 scripts/src/evidence_requests.py list
```

The script creates one stable request per unique proposal under
`output/requests/registry/`. Repeat requests do not erase decisions. Agents
must not assign their own `id`, `status`, `resolution` or `artifact`.

States: `PROPOSED`, `SUPPORTED`, `FULFILLED`, `BLOCKED`, `DEFERRED`.
Only deterministic resolvers may transition them. Missing extractors or
ambiguous semantics remain deferred; a generator correction requires a
separate reviewed code patch. No request directly edits tracked files.
