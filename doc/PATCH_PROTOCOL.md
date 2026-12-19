# Patch Protocol

All documentation, harness, script, and Javadoc changes in `FLC-IEC61131-7` follow a strict patch-review workflow so the repository owner retains full control over every modification and commit.

Harness regression tests must follow the [test protocol](TEST_PROTOCOL.md).
A corrective patch to an applied but uncommitted patch may use an alphabetic
suffix (for example `0001a-...patch`) and must declare the original dependency.

## 1. Mandatory Patch Contract

Every proposed patch MUST be accompanied by the following metadata block:

| Field                        | Requirement                                                                |
|:-----------------------------|:---------------------------------------------------------------------------|
| **ID**                       | Sequential filename (`NNNN-short-kebab-description.patch`)                 |
| **Objective**                | Concrete problem solved by the patch                                       |
| **Motivation**               | Why the change is necessary now                                            |
| **Scope**                    | Exact list of added, modified, or deleted paths                            |
| **Changes**                  | Technical summary of modifications per file                                |
| **Risks**                    | Potential regressions, ordering constraints, or side effects               |
| **Validation**               | Exact commands used to verify patch application and behavior               |
| **Dependencies**             | Prior patch IDs required before applying, or `None`                        |
| **Suggested Commit Message** | Descriptive Conventional Commits title in English (`type(scope): summary`) |
| **Commit Body**              | Technical rationale and change summary when useful; otherwise `None`       |

## 2. Granularity and Independence Rules

1. **Single responsibility**: Each patch addresses one coherent concern (for example, harness policy, orchestrator flow, module docs, or package Javadocs).
2. **Independence**: Documentation and Javadoc patches must not depend on compiler behavior changes unless explicitly justified.
3. **Clean formatting**: Patches must pass `git apply --check --whitespace=error` with zero trailing whitespace and standard `a/` and `b/` path prefixes.
4. **Evidence-backed content**: No invented metrics, package names, or behavioral claims. Every architectural statement must map to existing files under `src/`.

## 3. Review and Application Lifecycle

1. Inspect the baseline, design the change and prepare a patch for the author.
2. If the author rejects the proposal, revise or discard it.
3. After approval, the author checks the patch with `git apply --check --whitespace=error <patch>`, applies it and runs the validation commands.
4. The author decides whether to commit and when to remove the applied patch from the temporary workspace.

## 4. Patch Status Taxonomy

- `proposed`: Generated and awaiting user review.
- `applied`: Applied cleanly to the working tree and validated.
- `committed`: Recorded in Git history by the user.
- `discarded`: Rejected during review.

## 5. Agent Execution Constraints

1. OpenCode agents run with `write: false` and `edit: false` in `opencode.json`.
2. Agents must never mutate tracked files via shell redirection, `sed -i`, `python`, or `git apply`.
3. Agents must never execute `git commit`, `git push`, `git checkout`, or `git reset`.
4. When asked to modify files, an agent outputs a valid unified diff patch conforming to this protocol.
