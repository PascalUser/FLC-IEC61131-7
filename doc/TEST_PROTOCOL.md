# Harness Test Protocol

This protocol applies to Python and shell tests for the documentation harness.
The compiler's existing Java/Maven test conventions are outside this scope.
Classify tests by their actual dependencies and behavior, not by how many
functions they call or by the name of an existing test.

## 1. Test categories and naming

| Category | Directory | Python filename | Scope |
| --- | --- | --- | --- |
| Unit | `scripts/tests/unit/` | `test_<subject>_unit.py` | One isolated unit or contract; external boundaries mocked |
| Integration | `scripts/tests/integration/` | `test_<subject>_integration.py` | Real cooperation between components or local processes/tools |
| System | `scripts/tests/system/` | `test_<subject>_system.py` | Installed environment and complete operational workflows |

Use `snake_case` for file names and `test_<expected_behavior>` for unittest
methods. New test classes should use the suffix `UnitTests`, `IntegrationTests`
or `SystemTests`. New standalone system entry points (Python or shell) use
`<subject>_system.py` or `<subject>_system.sh`; existing entry points remain
compatible until explicitly migrated. Do not prefix standalone acceptance
scripts with `test_` unless they implement unittest discovery.

A temporary file fixture by itself does not make a test an integration test.
Real Git operations, an actual subprocess, Node.js, an HTTP server or real
collaboration between separately tested components belong in integration.
An end-to-end orchestration fixture with simulated OpenCode and synthetic heavy
stages is integration, not proof of full system or live provider behavior.

## 2. Isolation and reproducibility

Unit tests must run without Docker, network access, external programs or
provider credentials. Mock the dependency where it is looked up, using its
actual call and return contract. Keep assertions on return types, failure
semantics and side effects; do not change production code to accommodate an
incorrect mock.

Integration tests may use local Git, Python subprocesses, Node.js and loopback
HTTP as needed. Use disposable directories and bounded waits. Kill/reap owned
processes in cleanup and never access production credentials, call a paid
provider or change published files. External model calls must be simulated.
Keep unrelated heavy stages mocked when testing a specific interaction.

System tests exercise the installed Docker environment, offline pipeline,
rendering, build and review workflow using isolated outputs or snapshots.
Keep real provider or manual browser checks explicit and opt-in; a skipped or
simulated provider is not evidence of live provider success. Do not delete the
persistent OpenCode volume. Never publish an agent proposal during acceptance.

Tests must fail on unexpected exceptions; do not weaken assertions, silently
skip required dependencies, or accept a partial agent answer to make CI pass.
Optional prerequisites must be documented and skips must remain visible.

## 3. Execution and patch validation

Run from the repository root, after the docs service is available:

```sh
docker compose exec -T -u devuser docs python3 -m unittest discover -s scripts/tests/unit -v
docker compose exec -T -u devuser docs python3 -m unittest discover -s scripts/tests/integration -v
```

Run both for every harness patch; run relevant focused tests during development.
For system changes, use the existing explicit system entry points from the host:

```sh
docker compose exec -T -u devuser docs bash scripts/tests/system/smoke_docs_container.sh
python3 scripts/tests/system/accept_harness.py
```

Run offline acceptance using its documented options in [HARNESS.md](HARNESS.md).
Any future discoverable system tests run separately with `-s scripts/tests/system`
and `-p 'test_*_system.py'`; do not confuse this discovery with standalone
acceptance scripts. The acceptance runner must execute unit and integration
suites as separate stages and report their actual outcomes.

## 4. Migration policy

The historical suite placed mixed tests in `unit/`. This migration starts with
the suites affected by bounded execution: process runner, agent result and
session contracts, provider quota, orchestrator, pipeline and repair tests.
The CLI argument check is separated from cross-component timeout checks.
Existing mixed tests outside this scope remain discoverable in their original
location until individually classified. This is a transitional exception, not
permission to add new legacy names or to claim that the entire suite is isolated.

During migration keep unittest's broad default `test*.py` discovery for both
unit and integration directories. Do not switch to suffix-only discovery until
all legacy files are migrated. When moving tests, update references, direct
invocations and acceptance coverage in the same patch; compare test counts and
investigate unexpected differences. Split mixed suites when necessary rather
than copying tests into two categories. Rename-only moves preserve assertions.

Once the migration is complete, enforce matching directory/file suffixes in CI
and switch discovery patterns to `test_*_unit.py`, `test_*_integration.py` and
`test_*_system.py` respectively. Until then, a full regression run requires both
unit and integration suites. Every patch report records the tests actually run,
pass/fail/skip counts and unverified environment-dependent checks.
