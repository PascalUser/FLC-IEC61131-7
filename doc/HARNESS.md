# Documentation Harness

The Harness supports source-backed documentation for the FLC compiler. It separates deterministic extraction, agent proposals, independent checks and author decisions. Neither an agent result nor a successful patch application proves semantic correctness.

## Environment

Use the repository's existing Compose service. See [environment configuration](HARNESS_ENVIRONMENT.md) for credentials, dependencies, UID/GID and browser setup. From the repository root on the host:

```sh
# Create the local configuration only if it does not exist.
test -f .env || cp .env.example .env
docker compose config --quiet
docker compose build docs
docker compose up -d docs
```

Run commands inside the container as `devuser`. Recreate the service after changing individually bind-mounted files; rebuild when image inputs change. Preserve the OpenCode named volume. Do not print credentials or resolved Compose configuration.

## Sources and generated outputs

The compiler sources, grammar, lexer specification, tests and build configuration establish implementation facts. Existing Markdown and diagrams are reference material, not evidence by themselves. Author approvals record decisions about exact content and source snapshots; they do not establish runtime or performance properties.

| Versioned source                | Role                                                                |
|---------------------------------|---------------------------------------------------------------------|
| `src/main/java/compiler/`       | Production implementation                                           |
| `src/test/java/`                | Tests and simulation support                                        |
| `doc/modules/`                  | Technical documentation under author review                         |
| `doc/diagram/`                  | Persistent Mermaid sources, including reviewed and unreviewed files |
| `doc/reviews/`                  | Versioned author attestations                                       |
| `doc/thesis/`                   | Thesis source chapters                                              |
| `scripts/src/`, `scripts/test/` | Harness implementation and regression tests                         |
| `.opencode/`, `opencode.json`   | Agent policy and commands                                           |

| Generated path                                                 | Role                                            |
|----------------------------------------------------------------|-------------------------------------------------|
| `output/evidence/jacoco.xml`                                   | Verified XML copy when coverage is available    |
| `output/evidence/stats_general.json`                           | Canonical statistics with provenance            |
| `output/charts/general_statistics.png`                         | Reproducible statistical figure                 |
| `output/charts/module_inventory.png` and `module_coverage.png` | Separate thesis figures from current statistics |
| `output/charts/pendulum_error.png`                             | Historical slice from the versioned CSV         |
| `output/evidence/modules/<module>.json`                        | Module source inventory                         |
| `output/requests/registry/` and `output/requests/artifacts/`   | Source-bound requests and candidate artifacts   |
| `output/diagram_catalogs/<module>.json`                        | Diagram status and publication evidence         |
| `output/document_drafts/`                                      | Rebuilt Markdown and comparison reports         |
| `output/document_audits/`                                      | Deterministic and agent-proposal audits         |
| `output/source_first_harness/`                                 | Source-first workflow reports                   |
| `output/proposed_patches/`                                     | Pending patch proposals                         |
| `output/synthesis/context.json`                                | Extracted thesis and README context             |
| `output/harness_state.json`, `output/harness_logs/`            | Default run manifest and logs                   |
| `output/agent_sessions/`, `output/review_manager/`             | Local session checkpoints and review state      |
| `output/Tesis.docx`                                            | Compiled thesis                                 |

Generated output is not versioned. Do not recover old inline diagrams or PNGs as evidence, or keep applied patch files in Git. Commit approved sources and attestations, not renderings. Local review state can be retained while an experiment is active; Git records the published changes.

## Recommended first run

Start with Parser. The source-first CLI and review interface support `lexer`, `parser`, `ast`, `generator` and `repository`. Simulation is test support, not a production module. The compiler facade and lowering documentation are not separate supported source-first CLI modules.

```sh
docker compose exec -u devuser docs python3 run_all_agents.py \
  --source-first-docs --modules parser --list-steps
```

The following run selects only deterministic evidence, reconstruction and audit steps. It does not call a model or publish documents or Mermaid.

```sh
docker compose exec -u devuser docs python3 run_all_agents.py \
  --source-first-docs --modules parser \
  --only module_evidence_parser,docs_source_first_parser,docs_audit_parser \
  --skip-opencode --skip-thesis \
  --state-file output/parser_offline.json
```

A result of `REVIEW_REQUIRED` is expected when evidence, publication or author decisions are pending. Inspect the reports rather than treating the process exit code as a content-quality certificate.

To include the documentation agent, remove `--skip-opencode`, add `docs_update_parser` to `--only`, and use a separate manifest. An explicit model override is optional; otherwise the configured OpenCode model is used. Model availability and quota are external. Run live only after inspecting the offline output. See [session continuation](agent-session-continuation.md) for resume and repair controls.

## Source-first stages

| Step                       | Responsibility                                                                                  |
|----------------------------|-------------------------------------------------------------------------------------------------|
| `module_evidence_parser`   | Inventory current Java, Bison/JFlex files, packages, imports and associated tests               |
| `docs_source_first_parser` | Resolve registered requests, build the diagram catalog, reconstruct the document and audit it   |
| `docs_update_parser`       | Optional agent proposal and additional evidence requests                                        |
| `docs_audit_parser`        | Re-resolve requests, audit the deterministic result and the current agent proposal when present |

The old document is read after deterministic draft construction to report possible losses; its claims are not inputs to the reconstruction. Request types are `METRIC_REQUEST`, `DIAGRAM_REQUEST` and `GENERATOR_CORRECTION_REQUEST`. Requests are tied to actual source hashes; unsupported subjects remain deferred or blocked. Fulfilled requests do not imply that a candidate is published. See [evidence request policy](../.opencode/agents/EVIDENCE_REQUEST_POLICY.md).

## Review and publication

Start the local Review Manager on the host with the docs service running:

```sh
python3 -m scripts.src.review_ui
```

Open `http://127.0.0.1:8765/`. Select Parser, run offline, inspect the evidence and proposals, and run with AI only when useful. Review the architectural purpose, relationships and source evidence. Render saved Mermaid bytes before approving. Approval and publication are separate actions; publish explicitly and inspect Git changes before committing. For unchanged existing Mermaid, register approval without modifying the source bytes. See [Review Manager](HARNESS_REVIEW.md) and [patch protocol](PATCH_PROTOCOL.md).

`PUBLISHED_MATCH` means exact generator equivalence; `PUBLISHED_REVIEWED` means a current author attestation. Neither is proof of runtime behavior. A missing or stale diagram must be reviewed or requested from source evidence, not reconstructed from historical images. The diagram generator writes only candidates and independent patches under `output/diagram_candidates/`. It never writes published Mermaid and preserves files with attestations even when stale. Run `python3 scripts/src/generate_diagrams.py parser` for an explicit candidate batch; inspect its report and review patches manually with Git. The Review Manager continues to handle source-first request proposals. A candidate batch is not an author approval or an automatically imported review item.

Diagram attestations retain the exact original source snapshot. For the two explicitly profiled Parser diagrams, schema 2 additionally binds approval to a versioned evidence scope and the exact Mermaid bytes. Java lexical tokens exclude whitespace and comments; literals and token boundaries are retained. Unsupported lexical inputs and grammar/lexer specifications use raw hashes. The Composite profile covers Parser initializations; the overview covers Parser, Lexer, AST and Repository. Unknown or edited diagrams retain strict global-snapshot approval. Execution snapshots, requests and pending review freshness are unchanged. This is conservative evidence equivalence, not automatic semantic approval.

## Registered document pipelines

The explicit registry in `scripts/src/document_targets.py` defines 35 Markdown targets,
including README, Harness guides, module documents and thesis chapters. The
`--documents` selector is independent of `--modules` and cannot be combined with
`--source-first-docs`. It does not run the legacy module reconstruction or thesis build.

```sh
docker compose exec -T -u devuser docs python3 run_all_agents.py \
  --documents readme,harness,thesis-09-harness,patch-protocol --list-steps
docker compose exec -T -u devuser docs python3 run_all_agents.py \
  --documents readme,harness,thesis-09-harness,patch-protocol --skip-opencode \
  --state-file output/documents_offline.json
```

Each target receives an evidence stage. Targets with a configured agent also
have an update stage, skipped offline. Protocols, thesis cover and bibliography
are evidence-only; the document review UI treats them as read-only. The evidence
profile selects tracked text inputs and hashes their current working-tree bytes;
it is not semantic dependency analysis. A live run proposes a patch for exactly
one registered Markdown file per agent turn. It must cite the target and sources
within its evidence scope. Registered document agents can submit source-bound `evidence_requests` with
all three outcomes, including a blocked turn with inspected sources. The
orchestrator verifies the actor and scope, registers the requests, refreshes
the relevant module inventories and resolves only those IDs. A blocked turn
stays blocked. In a thesis chapter, explicit missing-figure and missing-metric
markers require corresponding requests on `NO_CHANGES`. A patch introducing
a new marker is blocked by the target audit. The run manifest records `evidence_request_ids` and the agent
feedback includes their status. Check `python3 scripts/src/evidence_requests.py list`
for details. Generated assets in `output/requests/artifacts/` require review
before use. A separate proposed edit never publishes a requested asset.

| Generated path                                    | Meaning                                           |
|---------------------------------------------------|---------------------------------------------------|
| `output/document_evidence/`                       | Target/base/source hashes and structural findings |
| `output/document_audits/targets/`                 | Independent audit of isolated candidate bytes     |
| `output/proposed_patches/document_update_*.patch` | Compatibility copy of a proposed diff             |
| `output/document_proposals/`                      | Authoritative current proposal record per target  |

A new selected live attempt invalidates the previous proposal before running the
agent; offline and dry-run do not. Failed, blocked, canceled-before-activation
and `NO_CHANGES` attempts do not activate a proposal. A flat patch alone is not
proof of eligibility. Review validates the record, mirrors, current evidence and
candidate; source changes invalidate earlier approvals. Atomic writes are per
file, not a multi-file transaction. The author must still review factual claims.

Open `http://127.0.0.1:8765/documents` for the document-oriented Review Manager;
the original module/diagram view remains at `/`. See [Review Manager](HARNESS_REVIEW.md).

## Execution lifecycle

Each run has a unique ID, an atomic selected manifest and a per-run archive
under `harness_runs/<run-id>/manifest.json` next to the selected state file.
Logs under `output/harness_logs/<run-id>/` include incremental activity summaries
and final captured diagnostics. The workspace lock excludes competing Harness
runs and review mutations, not manual source edits or arbitrary scripts.

The default timeout is 1800 seconds per agent turn and 600 seconds per external
non-agent step, with 10 seconds of termination grace. Override these using
`--agent-timeout`, `--step-timeout` and `--terminate-grace` (positive seconds).
The POSIX runner terminates the process group on timeout or cancellation and
retains partial diagnostics; an incomplete agent response is never accepted as
its result. These limits do not bound an entire run or all in-process operations.
Silence in a live log does not establish that the provider is hung.

To request cancellation from the CLI, use the exact RUNNING manifest and run ID
(the example shell variables must refer to the current run):

```sh
docker compose exec -T -u devuser docs python3 -m scripts.src.run_cancellation \
  --state-file "$STATE_FILE" --run-id "$RUN_ID"
```

Cancellation is cooperative and does not roll back published or already stored
artifacts. `TIMED_OUT`, `CANCELLED` and `INTERRUPTED` are distinct failure states.
A hard kill can leave a RUNNING manifest; a persisted manifest is not proof of
liveness. Inspect the lock, run logs and terminal state before starting another
run. Do not remove the lock file. The session continuation guide describes the
separate recovery mechanism for OpenCode conversations.

## Other pipeline controls

`run_all_agents.py --list-steps` lists the actual selected pipeline. The full pipeline includes statistics, diagram generation, documentation inventory, module proposals, synthesis, Harness/README/thesis proposals, Javadoc inventory and proposals, validation and thesis build. Source-first mode is opt-in; the full default pipeline is not the same as the scoped review workflow and includes a candidate-generation step, never automatic diagram publication.

| Option                          | Meaning                                                                |
|---------------------------------|------------------------------------------------------------------------|
| `--modules`                     | Comma-separated module selection                                       |
| `--only`                        | Select explicit step IDs                                               |
| `--from-step`                   | Skip earlier steps                                                     |
| `--dry-run`                     | Plan transitions without running external steps; writes a manifest     |
| `--skip-opencode`               | Skip agent steps                                                       |
| `--skip-thesis`                 | Skip thesis proposal and build                                         |
| `--state-file`                  | Select the manifest path                                               |
| `--resume`                      | Reuse successful stages from the selected manifest                     |
| `--resume-agent-sessions`       | Opt in to source-bound OpenCode session checkpoints                    |
| `--agent-session-dir`           | Select the checkpoint directory                                        |
| `--opencode-model`              | Override the configured model for this invocation                      |
| `--repair-invalid-agent-result` | Permit at most one additional repair turn; requires session resumption |
| `--continue-on-error`           | Continue despite blocking failures; inspect all results                |
| `--no-capture-logs`             | Stream subprocess output instead of capturing step logs                |

Use `--help` for the actual CLI contract. `--resume` is not a freshness guarantee. Do not reuse a manifest after unrelated source changes without checking evidence. `SUCCEEDED`, `FAILED`, `SKIPPED` and `REVIEW_REQUIRED` describe execution or review gates. Functional coverage in the manifest measures execution, not test coverage or documentation quality. The orchestrator skips thesis compilation if proposals still require human approval in that run. A direct thesis build compiles the current working tree, not pending proposals.

## Agents and commands

The configured agents and interactive commands are defined in `opencode.json`; the orchestrator uses direct `opencode run --agent` prompts. Agent commands are not shell commands. Agent tools deny direct writes and edits; Bash is still available, so the patch policy is essential and is not a security sandbox.

| Agent                | Configured commands                                            |
|----------------------|----------------------------------------------------------------|
| `readme-writer`      | `/readme-update`                                               |
| `doc-writer`         | `/docs-update`                                                 |
| `chart-artist`       | `/chart-refresh`                                               |
| `diagram-architect`  | `/diagram-refresh`                                             |
| `thesis-writer`      | `/thesis-build`                                                |
| `harness-documenter` | `/harness-update`                                              |
| `doc-validator`      | `/doc-validate`                                                |
| `javadoc-updater`    | `/javadoc-audit`, `/javadoc-fix`, `/javadoc-verify`            |
| `javadoc-writer`     | `/parser-actions-audit`, `/javadoc-write`, `/javadoc-validate` |

All agents must follow [agent patch policy](../.opencode/agents/PATCH_POLICY.md) and produce exactly one `HARNESS_RESULT_JSON` result when invoked by the Harness. A validated result or applicable patch still requires author review.

## Statistics and thesis

```sh
docker compose exec -u devuser docs python3 scripts/src/generate_general_statistics.py
docker compose exec -u devuser docs python3 scripts/src/synthesize_thesis_context.py
docker compose exec -u devuser docs bash scripts/src/build_thesis.sh
```

The statistics generator counts Java files, non-comment source lines and test classes. If `target/site/jacoco/jacoco.xml` is missing, it runs `mvn test` from the repository root before collecting or fingerprinting source metrics. Maven failures or a missing report after Maven completes fail the statistics step. An existing report is reused and does not prove a fresh test run. Set `FLC_HARNESS_SKIP_MAVEN=1` in the execution environment to disable automatic Maven execution; missing coverage then remains unavailable. This also applies to thesis builds and pipeline runs. Maven may regenerate the lexer in the source tree as configured in the POM. Run `mvn verify` in the same environment when current coverage is required. The report is bound to the `test` phase and is not combined integration/system coverage. Counts are descriptive, not quality scores. Unsupported measurements must be requested or omitted. `--json-only` skips rendering the chart.

The synthesis extracts existing module text and Mermaid content plus validated statistics into `output/synthesis/context.json`. It is an inventory for agents, not an independent factual audit. The existing chapter mapping and architecture summary require verification against sources.

Thesis compilation regenerates statistics and charts, stages chapter copies in alphabetical filename order, renders referenced Mermaid into a temporary workspace and invokes Pandoc with the repository configuration. It does not edit the chapter or Mermaid sources. Reference published `.mmd` files with standalone relative Markdown links, and the generated chart with a standalone relative link to `output/charts/`. For a stable figure anchor and explicit sizing, put the caption link on its own line between blank lines and append an attribute list such as `{#fig-parser-overview width=100%}`. The target is relative to the chapter. For a working example, see [the parser chapter](thesis/06-analisis-sintactico.md).

Existing standalone image syntax also works. Pandoc numbers actual figures, builds a linked figure list, and verifies that every rendered Mermaid PNG is embedded before publishing the DOCX. Inline prose links are not figure declarations. Unreviewed diagrams are not automatically added to chapters. Missing figures block preparation. Do not insert new inline Mermaid or version rendered PNGs. A successful build proves compilation, not factual accuracy or author approval.

The DOCX build uses explicit front matter in `doc/thesis/00-portada.md` and regenerates the style reference from `config/pandoc/build_reference.py` in the temporary build directory. The tracked reference document is retained as the standalone Pandoc fallback; the scripted build uses the generated reference. For a dense reviewed drawing, wrap its explanatory text and standalone figure in a `.figure-sheet` Div. The build uses an A3 landscape plate with a numbered caption and returns to A4 after the Div. Inspect the PDF at the indicated paper size, including labels, line crossings and the text following the figure. The DOCX check reports drawing dimensions and effective raster DPI for each embedded Mermaid occurrence. The Spanish contents field may require an editor update (Word F9 or LibreOffice Update Index). Cover identity and institutional requirements remain subject to author verification.

### Reproduce controller measurements

The measurement driver calls the Java compiler and both simulators directly. Python reads the recorded CSV to draw the figure. To reproduce the measurements with the documentation container's JDK 8, run these commands from the repository root inside the container.

```bash
mvn test-compile
mkdir -p output/measurements
javac -cp target/classes:target/test-classes -d output/measurements scripts/src/MeasureControllers.java
CP=output/measurements:target/classes:target/test-classes
java -Xmx512m -cp "$CP" MeasureControllers > output/measurements/controllers.csv
java -Xmx512m -cp "$CP" MeasureControllers --slice > output/measurements/pendulum.csv
diff -u doc/thesis/evidence/controllers-e032fad.csv output/measurements/controllers.csv
diff -u doc/thesis/evidence/pendulum-e032fad.csv output/measurements/pendulum.csv
```

The recorded CSV files describe revision `e032fad`. Inspect any differences before updating a figure or its interpretation.

## Validation

The validator marks Mermaid sources with no local links in the README or published Markdown under `doc/` as `[UNREFERENCED]`. Links in module lists count. Fenced examples and approval records do not. Check these findings before removing a source, as diagrams may be published before the corresponding chapter.

Follow the [test protocol](TEST_PROTOCOL.md) for suite boundaries and naming.

```sh
docker compose exec -u devuser docs bash scripts/test/system/smoke_docs_container.sh
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/test/unit -p 'test_*_unit.py' -q
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/test/integration -p 'test_*_integration.py' -q
docker compose exec -u devuser docs python3 scripts/src/generate_general_statistics.py
docker compose exec -u devuser docs python3 scripts/src/validate_docs.py
python3 scripts/src/audit_repository_baseline.py
```

The environment smoke, unit tests and integration tests do not need provider calls. The documentation validator checks supported Markdown rules and all existing Mermaid, local Mermaid links and author attestations. Missing optional generator targets are not violations. Unreviewed or divergent but renderable diagrams are reported separately as `REVIEW_REQUIRED`; orphaned or stale attestations, broken links and render failures block validation. Generator matches are not author approvals. The optional `audit_diagrams.py --check-generated` comparison is diagnostic, not the publication gate. The repository inventory reports candidates, not proof of safe deletion. Review findings independently. Real provider runs and browser review are separate acceptance checks.

## Offline acceptance

After applying the infrastructure changes, run the complete offline acceptance
from the host with the existing docs service running:

```sh
python3 scripts/test/system/accept_harness.py
```

The runner copies current tracked and non-ignored source files into a disposable
workspace under `output/final_acceptance/run-*/workspace/`. It initializes a
private Git baseline there, not in the original repository. Local credentials,
existing output, handoff files, Git history and the original review/session state
are not copied. Stop concurrent editing and Harness runs before acceptance.

The runner checks Compose, the real container smoke, unit and integration tests, statistics,
synthesis, diagram candidates, source-first Parser requests and audit, registered
document offline pipelines, document validation, repository inventory, thesis
compilation and the local review backend. Supported requests must be fulfilled
and unsupported ones must remain deferred. The document stage checks README,
thesis chapter 09 and the read-only patch protocol; a separate verification
checks current evidence, terminal and archived manifests, explicit agent skips
and the absence of proposals for those targets. Lifecycle integration tests use
real local subprocesses with a substituted agent executable, not a provider.
It verifies the current Parser Composite and package flowchart approvals,
artifact hashes, embedded thesis figures and unchanged original and copied sources.
Each stage has its own log; `report.json` records the result. A successful offline
run is not author approval of documentation or proof of a live provider workflow.
Use `--maven` to also run Maven verify in the isolated copy, which may download
build dependencies. Acceptance disables automatic Maven execution in all nested
statistics and thesis stages using `FLC_HARNESS_SKIP_MAVEN=1`. Without `--maven`,
no existing coverage report is copied and JaCoCo coverage must remain unavailable.
Delete the isolated run directory after
review if its logs and generated files are no longer needed. Never delete the
active review workspace or OpenCode named volume as part of acceptance.

## Thesis visual identity

The scripted DOCX build generates monochrome styles from `config/pandoc/build_reference.py`. The original university logo supplied by the author is a persistent branding asset, not a generated diagram. The thesis renderer uses `config/pandoc/mermaid-thesis.json` for print-oriented figures; it does not rewrite approved Mermaid sources or attestations. Other render paths retain their existing appearance. The reference DOCX fallback is not regenerated in the working tree. Confirm cover metadata and review figure readability in the compiled document.

## Editorial quality

Published documentation must use reviewed external Mermaid diagrams, not text-art diagrams in plain-text fences. The documentation validator and agent proposal audit block recognized text-art diagrams; real code and grammar examples remain valid. Check README, module guides and thesis build instructions against the Maven lifecycle and plugins in `pom.xml`. The style check flags commands and project build-file claims; external comparisons and references need editorial review. Informational directory trees, code, logs and grammars are permitted. For an unreadable figure, cite the canonical source and describe the page-size defect in the existing evidence request workflow. Use a generator correction when the generator needs to change. Explain its purpose and source-backed relationships in adjacent prose. Thesis authors may use `{.page-start}` on selected second-level headings. Maven commands and test selectors must match the current POM and source tree.
