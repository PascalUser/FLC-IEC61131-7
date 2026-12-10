# Harness Review Manager

The local browser interface lets the author run the source-first Harness, inspect
and edit its proposals, record a decision, and explicitly publish the selected
version. It does not make commits, push, or automatically apply agent patches.

## Start

Run from the repository root **on the host**, not inside Docker. The existing
`docs` service must be running for Harness runs and Mermaid previews. Python
3.10+ and Git are sufficient for the local server; no web framework, npm package
or additional Compose port is needed.

```sh
docker compose up -d docs
python3 -m scripts.review_ui
```

Open `http://127.0.0.1:8765/`. The optional `--port` changes the loopback port.
Use `--model provider/model` only with an available model; otherwise the configured default is used. The interface is intended
for one local author, not remote or multi-user deployment. The Harness CLI and
review mutations share a nonblocking POSIX file lock at `output/.harness.lock`.
The host and the Linux docs container must see the same output filesystem.
A competing CLI run exits with code 75; competing review operations return
HTTP 409. Read-only views remain available but may show transitional data.
The child orchestrator acquires its own lock on launch; a competing run can
win between the UI preflight and child startup, in which case the child exits
without executing steps. Do not remove or replace the lock file or output
folder while any operation is active. A stale empty lock file is harmless:
the kernel releases the lock when its owner closes or exits. Manual scripts,
source edits and direct calls to review backend functions are not covered.
Ctrl+C stops the interface; check any running Harness log before restarting.
UI launches use the existing Docker service and independent manifest/log paths
under `output/harness_launches/review_ui/`, outside review reset targets so a
reset racing with child startup cannot move the launcher's log. Old run logs
remain available on disk; reset does not archive these new launch artifacts.

## Registered document view

Open `http://127.0.0.1:8765/documents` or follow the document-review link from the
legacy view. The category and target selectors are populated from the registry.
Run offline first, then inspect evidence and the current document. Run with AI
only when useful; each selected agent writes a single-target proposal, not the
tracked document. Targets without an agent are read-only but can collect evidence.
The legacy view still handles deterministic module rebuilds and diagram reviews.

Open a current document to edit it manually, or open an eligible agent proposal.
Save the editor content, inspect its diff and run the independent audit. Fix
blocking findings, provide a reason and explicitly attest before approving.
Publication is a separate confirmed action; it checks the approved bytes, current
sources and revision, applies only the selected Markdown change and records the
result. It never commits. Edits invalidate approval; a stale browser revision or
superseded proposal cannot publish. Historical reviews are available in the
selected document's history; obsolete records are read-only. The review does not
establish semantic correctness or guarantee the accuracy of citations.

During execution inspect the current stage, elapsed time, last recorded activity
and log. Cancel run requests cooperative cancellation of the locally owned run
only. A quiet log is not proof of a stalled provider. After restarting the server,
the latest manifest can be recovered for diagnostics, not as proof that a process
is alive or as authority to cancel an orphan. To resume an eligible conversation,
start another live run; the session checkpoint checks still apply. Review mutations
are blocked while the shared workspace is busy.

Document records live under `output/review_manager/document_records/`. The reset
archives those records, `output/document_evidence/`, `output/document_proposals/`
and the targeted audit/patch mirrors along with the legacy generated review state.
It does not undo Git changes, clear every run manifest/log, or delete the provider
session database. An interruption after publication but before recording its final
status requires inspection of Git before retrying.

## Review a proposal

1. Select `parser` (or another supported source-first module). The inbox reads
   the existing proposed patches and catalog; a new run is not required to
   inspect them.
2. Select **Run offline** to refresh evidence without a provider call, or
   **Run with AI** to run the documentation agent. Live runs require
   confirmation and may consume provider quota.
3. Select a proposal. The left editor shows the original file and the right
   editor shows the result of applying the proposal in an isolated temporary
   repository. A diff of the saved version is available below the editors.
4. Edit the result and save. The edited content lives under
   `output/review_manager/records/`; the original Harness patch is preserved.
5. Audit. A document with structural blockers cannot be approved; fix the
   content first. Review remaining claims and sections yourself. For Mermaid,
   render the exact saved bytes using the installed CLI in the docs container.
6. Provide a reason. **Reject** records the decision without applying changes.
   **Approve** requires author confirmation and records the exact approved
   content. Neither button edits `doc/`. An unchanged existing diagram instead
   offers **Register approval** (see below).
7. **Publish to doc/** explicitly applies a newly computed Git-compatible diff
   to the target file only, after verifying the original target, proposal and
   source snapshot are still unchanged. For diagrams, it additionally records
   the author attestation. Review `git status` and commit manually if desired.

The inbox separates artifacts by role:

- **Proposals**: undecided or edited OpenCode and generated diagram patches.
- **Diagrams**: existing Mermaid files and approved diagram proposals awaiting
  publication. An approved proposal replaces the older entry for its target
  until publication; the published file then appears exactly once.
- **Assets**: read-only previews from `output/charts/` and any existing
  source illustrations in `doc/assets/` (not historical generated images), shared by all modules. Generated images
  are not independent review targets. No approval or publication entry is created.
- **Approved**: approved document proposals awaiting explicit publication.
- **Evidence**: source inventory, deterministic rebuild, comparison, audits
  and diagram catalog. These are read-only reference artifacts, not decisions.
- **History**: explicit author approvals and rejections only. Merely opening,
  editing or auditing an item never creates a history entry. Published approvals
  are labeled as published. Each entry opens the exact decided version, read-only,
  and indicates whether the decision is still current or historical. A current
  rejection can be resumed explicitly; the previous decision remains recorded.

The current document is shown as the base of the OpenCode proposal, not as a
separate inbox item. A deterministic rebuild remains available in Evidence;
its generated patch is not deleted. Previous legacy document/rebuild review records remain on disk, but are not
shown in the inbox.
Approving changed content does not publish; an approved diagram can still be
opened from Diagrams and published separately. Registering approval of unchanged
Mermaid is an explicit metadata-only operation. Rejected proposals remain in History.
Consumed proposals no longer reappear as new active proposals against the
same source snapshot. Local review history supports the active experiment;
Git records published changes.

## Approve a manually edited Mermaid diagram

Use the **Diagrams** view, which includes existing `doc/diagrams/*.mmd` even
without a generated proposal. Select the module that consumes it and the file,
edit it in the UI (or edit it externally first and then refresh/open), provide
a concise architectural purpose, and optionally associate it with an existing
supported request. Render the saved diagram, then:

- For an unchanged existing Mermaid, select **Register approval** and confirm.
  Only the approval record is created/updated in `doc/`; Mermaid bytes remain
  untouched. Existing unreviewed files are displayed as **Existing · not reviewed**.
- For modified existing Mermaid, use **Approve changes**, then **Publish changes**.
- For a new diagram, use **Approve**, then **Publish to doc/**.

The approval record is versionable:

```text
doc/diagram_reviews/<module>/<diagram>.mmd.json
```

It binds the exact diagram hash, source snapshot, purpose, optional subject,
review reason, timestamp and review identifier. Commit the Mermaid and approval
record together. The next source-first run exposes it as `PUBLISHED_REVIEWED`
in the diagram catalog. That differs from `PUBLISHED_MATCH`, which only proves
byte equality to deterministic output. If associated with a supported fulfilled
request, a current author-approved diagram takes precedence over the generated
presentation, and the deterministic draft links it without asking to overwrite
it. Other approved diagrams are available for the documenter's reference via
the catalog. The old generator and validator also respect current reviews;
previously reviewed files are protected from overwrites even when stale.

The snapshot covers all inventoried production/test Java and grammar sources,
so even an unrelated source change may invalidate an approval. Changing diagram
bytes also invalidates it. Re-review the current file. To deliberately withdraw a
versioned attestation, remove its specific JSON file manually after reviewing the
change; the original diagram is not removed. The Reset workspace dialog can optionally archive all such records.

## Persistent decisions and limitations

- `output/review_manager/records/<id>.json`: original, proposed and edited text,
  source/target/proposal fingerprints, findings and decision history.
- `output/review_manager/versions/<id>/*.json`: immutable-by-convention copies of
  approved or rejected versions and reasons. `feedback/<module>.json` supplies
  current-source author decision feedback to the next doc-writer call.
- Identical proposals against the same base and source retain their decisions.
  Different bytes or sources create a distinct review. Rejection does not erase
  the evidence registry or globally disable a deterministic request; the generator
  may produce the same candidate again. Rejected existing unapproved diagrams
  remain unapproved candidates in the catalog. The Diagrams view shows their
  rejection. If a proposed replacement of an existing file is rejected, the
  existing file remains visible with a note that the replacement was rejected;
  this does not invalidate an independently approved published base.
- Only single-file module Markdown proposals and Mermaid diagrams are supported.
  Other Harness patches remain reviewable with Git. The UI does not automatically
  regenerate arbitrary diagram types or resolve unsupported evidence requests.
- Approved Mermaid is an author attestation, not a proof of all architectural
  claims. Rendering tests syntax; human review must check semantics. The auditor
  still has the existing strict package-label convention.
- Diagram approval requires a successful render of the current saved text.
  The preview uses the installed Mermaid CLI and Chromium; front matter and
  inline config directives are not supported by this first UI. The browser
  receives PNG, not active SVG. No external frontend services are needed.
- Publication writes the file and then its diagram approval JSON. If writing
  the JSON fails, the file can already be in the working tree; no commit is
  performed, and the file should be opened/reviewed again. The two writes are
  not a multi-file transaction. Git and an exclusive local workflow remain
  the authority. The server does not lock out external editors or processes.
- `output/` is local history, not a substitute for version control; back it up if
  it matters for the experiment. `doc/diagram_reviews/` is the portable record
  of author-approved diagrams. No credentials are needed by the review server.

## Start over — Reset workspace

Use **Reset workspace** in the header when no Harness run is active. Type
`RESET` to confirm. The reset applies to all modules and registered documents. It
archives the generated state under `output/review_archives/<timestamp>-<id>/`,
with a `reset.json` listing the moved paths. The review records, versions, feedback,
module inventories, requests/artifacts, diagram catalogs, document drafts/audits,
source-first reports, documentation/architecture inventories, targeted document
evidence and proposal records, proposed patches (including other Harness patches
in that folder), and local agent checkpoints are moved out of their active locations.
Run manifests, launcher logs and per-run Harness logs are not reset targets.
Run offline or with AI to generate fresh evidence and proposals.

By default, source files, Markdown, Mermaid and published author approval JSON
records remain unchanged. History is empty because local decisions were archived;
previously published diagrams can still appear as author-reviewed. For a complete
review reset, explicitly select **Also archive published diagram approval records**.
This moves `doc/diagram_reviews/` into the same archive and changes the Git working
tree, but never removes `.mmd` files or Markdown documents. Previously reviewed
diagrams then need fresh approval; their generator overwrite protection is also
removed until they are reviewed again. The reset does not undo publications, alter
Git history, delete the OpenCode provider session database, or clear unrelated
root-level output manifests. The UI starts a new run without the archived local
session checkpoints. The archive is not a Git rollback; restore only after
inspecting its contents and stopping all runs. No other Harness or editor may
modify these directories concurrently. The reset preflights the paths and attempts
to roll back moved directories if a filesystem operation fails.

## Acceptance checks

```sh
python3 -m unittest discover -s scripts/tests/integration -p test_review_manager_integration.py -v
# Both regression suites in the established container:
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/tests/unit -p 'test_*_unit.py' -q
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/tests/integration -p 'test_*_integration.py' -q
```

Open the existing blocked OpenCode proposal and reject it. Open the Composite
proposal, render it, edit if desired, approve, and confirm that it is not yet
in `doc/`. Publish, refresh offline, and check that the catalog reports
`PUBLISHED_REVIEWED`. Edit the Mermaid directly, refresh, and verify that the
old approval is no longer current. Review and approve the edited file again.

Integration tests cover backend decisions, scoped real Git application,
source/target invalidation, and integration of author-approved diagrams with the
catalog and draft. They mock source extraction and Mermaid success where noted.
The full Docker/provider/render/browser workflow must be tested locally.
