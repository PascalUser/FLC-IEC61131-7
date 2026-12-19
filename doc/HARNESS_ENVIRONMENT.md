# HARNESS environment and dependency configuration

## Configuration matrix

Copy `.env.example` to `.env` locally if it does not already exist. Do not
commit `.env`, print its values, or paste the resolved `docker compose config`
output into logs. Use `docker compose config --quiet` for validation.

| Variable                       | Consumer                     | Meaning                                                                          |
|--------------------------------|------------------------------|----------------------------------------------------------------------------------|
| `UID`, `GID`                   | Compose build arguments      | Host identity, defaults 1000/1000; set to `id -u` / `id -g` values               |
| `GOOGLE_GENERATIVE_AI_API_KEY` | OpenCode Google provider     | Optional Google credential                                                       |
| `OPENROUTER_API_KEY`           | OpenCode OpenRouter provider | Optional OpenRouter credential                                                   |
| `FLC_LLM_INTERVAL_MS`          | Google quota guard           | Fallback interval, 16000 ms by default; 1000–300000                              |
| `FLC_LLM_MODEL_INTERVALS_JSON` | Google quota guard           | Exact model ID without provider prefix to interval mapping; empty means fallback |
| `FLC_LLM_MAX_OUTPUT_TOKENS`    | Google quota guard           | Optional cap 1024–65536; blank means no forced cap                               |
| `PUPPETEER_CACHE_DIR`          | Dockerfile, Mermaid renderer | Container-managed browser cache                                                  |
| `PUPPETEER_EXECUTABLE_PATH`    | Dockerfile, Mermaid renderer | Container-managed executable path                                                |

The quota guard is scoped to Google; it does not set limits on OpenRouter or
OpenCode-hosted models. Model availability and provider quotas are external.
Compose still injects the local env file into the service environment for
provider authentication. It no longer mounts the file
itself. Credentials remain accessible to processes inside the service: this
is not a sandbox or a secret manager. The OpenCode named volume and read-only
Git metadata mount remain unchanged.

## Dependency policy

`requirements.txt` declares the direct Python dependencies used by the image.
The Dockerfile pins direct Python and global npm dependencies, and selects
an explicit OpenCode CLI release (2.5.0 by default). The build checks the
installed CLI version. Update the pins
with validation rather than installing arbitrary latest versions. The Mermaid browser installer uses the Puppeteer CLI
resolved from the installed Mermaid CLI, not an independently fetched latest
Puppeteer. Keep the stable browser executable path.

Direct pins are not a complete dependency lock: transitive packages, the
Maven base image, apt packages, NodeSource and the OpenCode v2 installer remain
external build inputs. Their versions and compatibility still need to be
verified at build time. Do not claim byte-for-byte image reproducibility.
The image retains `yauzl`, `remark-cli`, `remark-gfm`, `bun` and `python-docx`.
Direct pins alone do not establish that every dependency is necessary. The host Review Manager uses the standard library.

## Validation

From the host, use `docker compose config --quiet`, then
`docker compose build docs` and `docker compose up -d --force-recreate docs`.
Run `docker compose exec -T --interactive=false -u devuser docs bash scripts/test/system/smoke_docs_container.sh`
and both regression suites:

```sh
docker compose exec -T --interactive=false -u devuser docs python3 -m unittest discover -s scripts/test/unit -p 'test_*_unit.py' -q
docker compose exec -T --interactive=false -u devuser docs python3 -m unittest discover -s scripts/test/integration -p 'test_*_integration.py' -q
```

The smoke script is located in `scripts/test/system/`. Do not remove the
named OpenCode volume.

The environment configuration integration tests inspect the current build inputs
through read-only file mounts in `/workspace`: `Dockerfile`,
`docker-compose.yml`, `.dockerignore`, `.gitignore`, `.env.example` and
`requirements.txt`. The actual `.env` file is not mounted. Recreate the
service after changing its volume configuration; an image rebuild is not
required for mount-only changes.

### Atomic saves and workspace launch preflight

An editor or host publication can replace a root file atomically. An existing
single-file bind mount may then retain its previous inode even though directory
mounts see the replacement. The selective mount layout remains deliberate: do
not bind the repository root or the actual `.env` into the service.

Before starting a Review Manager run (offline or live), the host now compares
all registered document inventories and all eleven individual root mounts.
Differences stop the launch before any agent call. From the host, diagnose with:

```sh
python3 -m scripts.test.system.verify_workspace_evidence
```

### Statistics and JaCoCo across workspaces

The host and the docs service share `output/` but keep separate Maven build
directories. The generator reads the producer's `target/site/jacoco/jacoco.xml`
and publishes the XML as `output/evidence/jacoco.xml` alongside
`output/evidence/stats_general.json`. Schema 4 binds the XML digest and the
source fingerprint. Both workspaces recompute the counters from the shared
bytes. An offline generation without XML records unavailable coverage.
A changed shared XML invalidates the evidence. A separate host build does
not change the published measurements. Regenerate after a new Maven run.

After upgrading, restart the host Review Manager to load the updated Python
modules. With the docs service running, refresh the statistics once and
check parity from the repository root.

```sh
docker compose exec -T -u devuser docs python3 scripts/src/generate_general_statistics.py --json-only
python3 -m scripts.test.system.verify_workspace_evidence
```

A metrics-bearing document run also refreshes older statistics automatically.
Regenerate affected document reports before reviewing new proposals. Neither
the parity check nor the migration grants approval to previous proposals.

### Refresh individual file mounts

If the diagnostic lists different individual mounts and no other container tasks are active, opt in to one guarded service refresh:

```sh
python3 -m scripts.test.system.verify_workspace_evidence --refresh-stale-workspace
```

Or start the Review Manager with the same explicit opt-in:

```sh
python3 -m scripts.src.review_ui --refresh-stale-workspace
```

The refresh uses `docker compose up -d --no-deps --no-build --force-recreate docs`
only for a detected individual-mount mismatch, under the cooperative workspace
lock. It verifies parity again and refuses to launch on any remaining difference.
It preserves the named session volume, and does not rebuild or reset the
workspace. Without opt-in, no automatic restart is performed. Noncooperating
container tasks are not protected by the Harness lock: stop them before enabling
refresh. Direct `docker compose exec` invocations bypass the host launch gate;
run the parity check explicitly before them. Concurrent manual edits after the
preflight are not excluded by the lock; normal freshness checks still apply.
Old proposals remain subject to their original source snapshot.

`.dockerignore` intentionally allows only the current Dockerfile COPY inputs;
update it together with any new COPY input. It is independent of the runtime
bind mounts. Git ignores local environment variants and Python caches. Existing
tracked files are not untracked by ignore rules; check the inventory separately.

Recreate the service after applying patches to individually bind-mounted files
(such as `run_all_agents.py` and `opencode.json`), even if the mount paths have
not changed. Compare host and container hashes if the CLI appears stale.

```sh
docker compose up -d --force-recreate docs
sha256sum run_all_agents.py
docker compose exec -T --interactive=false -u devuser docs sha256sum /workspace/run_all_agents.py
```

For directory-mounted Python/HTML changes, restart the host Review Manager to
reload imported modules. Rebuild the image when Dockerfile or dependency build
inputs change. Preserve the named OpenCode data volume and local environment;
do not print the resolved Compose configuration or credentials in test logs.
The host and container must share the same writable output directory and POSIX
file-lock semantics. Offline acceptance uses an isolated Git snapshot in output;
it does not need a provider key or the existing session history.

## Headless runtime acceptance

All bounded Harness subprocesses receive EOF on stdin. Review Manager launches
also disable Docker stdin forwarding; Mermaid previews intentionally keep
stdin because they receive diagram source through that channel. The docs
service uses container init to reap orphaned descendants. This is not a
guarantee that every provider process terminates or that a request progresses.

The offline acceptance runner includes `runtime_lifecycle_verification`, a
local synthetic JSONL subprocess test. It verifies a periodic heartbeat while
there is no subprocess output, the separation of observed output from
supervision, and preservation of the captured result. The integration suite
additionally checks EOF with an open parent stdin pipe, timeout, cancellation,
manifest persistence, and the Review Manager launch contract. None of these
checks invokes OpenCode inference.

For manual live acceptance, stop concurrent runs and verify the rebuilt image:

```sh
docker compose exec -T --interactive=false -u devuser docs opencode --version
docker compose exec -T --interactive=false -u devuser docs ps -p 1 -o pid,comm,args
docker compose exec -T --interactive=false -u devuser -w /tmp docs \
  timeout -k 5s 30s opencode models
```

Select a currently available model explicitly. The default configured model
is `opencode/flint-v1.1-free` as of the observed provider replacement; the
catalog is not proof of available quota or successful inference. Execute a
minimal request outside and inside the project (these are live provider calls):

```sh
MODEL=opencode/flint-v1.1-free
docker compose exec -T --interactive=false -u devuser -w /tmp docs \
  timeout -k 5s 60s opencode run --model "$MODEL" --format json \
  "Respond only with OK. Do not use tools."
docker compose exec -T --interactive=false -u devuser -w /workspace docs \
  timeout -k 5s 60s opencode run --model "$MODEL" --format json \
  "Respond only with OK. Do not use tools."
```

Require a successful exit, an assistant text event with the expected response,
and a normal `step_finish` event. A timeout is a failure, not a successful
empty response. Use the project-local test to detect configuration or plugin
issues; it is not a guarantee that every plugin hook works. Standalone mode
is not required by the Harness; do not switch execution mode or model silently.

From the host, start `python3 -m scripts.src.review_ui --model "$MODEL"`, open
`http://127.0.0.1:8765/documents`, select README and choose **Run with AI**.
Verify these separate acceptance conditions:

- The selected document evidence completes and the intended agent launches.
- While a captured invocation is supervised, its heartbeat reports elapsed,
  remaining timeout, idle duration, byte counts and event categories. A
  heartbeat is not output activity; `last_activity_at` changes only on bytes.
  The step heartbeat is stored separately in the manifest. A fast invocation
  may finish before a second five-second pulse.
- The execution reaches a terminal state and retains its diagnostic log.
  A successful process exit alone does not satisfy the agent result contract.
  A valid `NO_CHANGES` result needs no proposal; a valid patch remains subject
  to independent audit and explicit review. Never publish just to pass a test.
- In a separate run, request cancellation from the UI while it is running.
  Verify a terminal `CANCELLED` manifest and released workspace lock; an
  already completed run is not a cancellation test. Confirm a subsequent run
  can start. Recovered manifests are diagnostics, not liveness guarantees.
- Record the run ID, model, CLI version, result/manifest status and the outcome
  of each check in local acceptance notes. Do not copy raw provider payloads,
  credentials or session databases into the PR.

Run `python3 scripts/test/system/accept_harness.py` from the host for the
full isolated offline gate. Its `PASSED_OFFLINE` result does not certify
live inference or browser interaction. Keep live acceptance manual and
separate from the provider-independent CI checks.

## Host and container evidence parity

The host Review Manager independently checks source evidence created in the docs
service. Both must see the same tracked input bytes and paths. The Compose mount
`./entrypoint.sh:/workspace/entrypoint.sh:ro` exposes the source script for
inventory; the image still executes its separate `/entrypoint.sh` copy.
Recreate the service after changing mounts and restart the host Review Manager.

With no active run or concurrent edits, check parity from the host:

```sh
python3 -m scripts.test.system.verify_workspace_evidence
```

Offline acceptance runs this check against the real shared workspace, not just
the disposable snapshot. It compares fresh read-only evidence for representative
repository, harness, module, thesis and policy targets; it does not replace the
per-target validation at proposal creation and review. No existing evidence or
proposal is regenerated by this check. An older stored proposal may remain
stale after fixing a mount or editing sources. The UI must not enable publication
of stale proposals. Retain the logs and records for diagnosis, then start a fresh
live attempt when the workspace is consistent. Do not edit stored hashes to
reactivate a proposal.
