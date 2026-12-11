# Resuming OpenCode Agent Sessions

Session resumption is **opt-in**. It is not the same as
`--resume`: that flag skips `SUCCEEDED` stages from the manifest; `--resume-agent-sessions` resumes an incomplete OpenCode conversation.

## Execution

Set `MODEL` and, for a continuation, `NEXT_MODEL` to available provider/model
identifiers from your OpenCode configuration. These are shell variables, not
credentials. A model change does not guarantee a provider session can continue.

```bash
docker compose exec -u devuser docs python3 run_all_agents.py \
  --source-first-docs --modules parser \
  --only module_evidence_parser,docs_source_first_parser,docs_update_parser,docs_audit_parser \
  --resume-agent-sessions \
  --skip-thesis --opencode-model "$MODEL"
```

If the agent returns a quota error, the HARNESS preserves the session ID
**if OpenCode emitted one** via `--format json`. Once you have another model
available, you can continue the same task within its history:

```bash
docker compose exec -u devuser docs python3 run_all_agents.py \
  --source-first-docs --modules parser \
  --only module_evidence_parser,docs_source_first_parser,docs_update_parser,docs_audit_parser \
  --resume-agent-sessions \
  --skip-thesis --opencode-model "$NEXT_MODEL"
```

The `--opencode-model` flag selects the model for that invocation only; it does
not require modifying `opencode.json`. It does not change the agent's name or
instructions, though the model can be switched within the same session.

## Checkpoints

- `output/agent_sessions/docs_update_parser.json` stores the `PAUSED` or
  `COMPLETED` state, session ID, model used, and SHA256 identifiers.
- The actual history of tools and messages lives in OpenCode's local database,
  not in this JSON. Docker Compose includes a named volume `flc-opencode-data`
  that preserves history across **future** recreations. Sessions that previously
  existed exclusively in the old container do not automatically migrate to the
  new volume.
- Resumption is aborted if the command/task, commit, or diff of tracked files
  changes. Untracked files are not included in this fingerprint: the agent must
  always re-verify the evidence.
- If the OpenCode session is lost, stop the active run, then remove only its
  stage checkpoint (for example, `rm output/agent_sessions/docs_update_parser.json`)
  and run again. Do not use `--continue`, as it could select a different task.
- If OpenCode fails before emitting a session ID, the HARNESS does not fabricate one.
  With session recovery enabled, a complete JSONL start event can persist a
  provisional checkpoint before exit. Ambiguous or conflicting session IDs are
  rejected; a malformed or incomplete stream may prevent recovery. A hard kill
  can prevent reconciliation of later events.
- A `PAUSED` state or provisional checkpoint **does not certify progress**.
  The current turn must finish and pass the result contract, Git applicability
  check and the applicable independent audit before review. Partial output on
  timeout or cancellation is diagnostic only. JSONL provider errors can fail an
  otherwise zero-exit turn. Provider classification is heuristic; retry or model
  changes are explicit choices, not automatic quota recovery. Patches are not
  applied automatically.

For registered targets, use `--documents readme --resume-agent-sessions` with a
separate state file if desired. The checkpoint step token is
`document_update_readme`; it is distinct from `readme_update` in the legacy
pipeline. Reusing a session is not reusing a proposal: a selected live attempt
invalidates the prior target proposal record and must recheck evidence.

## Gemini Intervals per Model

You can configure them in `.env`:

```dotenv
FLC_LLM_INTERVAL_MS=16000
FLC_LLM_MODEL_INTERVALS_JSON={"gemini-3.6-flash":16000,"gemini-3.5-flash":25000}
```

These intervals are **examples**, not actual quotas. Check
[Google AI Studio](https://aistudio.google.com/rate-limit) for your account and
project. If a model is not listed in the map, the default interval is used. The
plugin only acts for `providerID: google`; each model's state is stored
separately in `output/`. Call frequency is respected, but daily quota or TPM
availability is **not guaranteed**. Requests made from other applications still
consume the provider's quota.

To verify the result, run the Python suite and check
`output/harness_state.json`, the checkpoints, and `output/harness_logs/`.
