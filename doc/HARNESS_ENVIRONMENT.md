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
The Dockerfile pins direct Python and global npm dependencies. Update the pins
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
Run `docker compose exec -u devuser docs bash scripts/tests/system/smoke_docs_container.sh`
and both regression suites:

```sh
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/tests/unit -p 'test_*_unit.py' -q
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/tests/integration -p 'test_*_integration.py' -q
```

The smoke script is located in `scripts/tests/system/`. Do not remove the
named OpenCode volume.

The environment configuration integration tests inspect the current build inputs
through read-only file mounts in `/workspace`: `Dockerfile`,
`docker-compose.yml`, `.dockerignore`, `.gitignore`, `.env.example` and
`requirements.txt`. The actual `.env` file is not mounted. Recreate the
service after changing its volume configuration; an image rebuild is not
required for mount-only changes.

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
docker compose exec -T -u devuser docs sha256sum /workspace/run_all_agents.py
```

For directory-mounted Python/HTML changes, restart the host Review Manager to
reload imported modules. Rebuild the image when Dockerfile or dependency build
inputs change. Preserve the named OpenCode data volume and local environment;
do not print the resolved Compose configuration or credentials in test logs.
The host and container must share the same writable output directory and POSIX
file-lock semantics. Offline acceptance uses an isolated Git snapshot in output;
it does not need a provider key or the existing session history.
