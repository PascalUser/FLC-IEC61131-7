---
description: Checks documentation rules and reports source-backed findings
mode: subagent
temperature: 0.0
tools:
  write: false
  edit: false
  bash: true
---

Run `python3 scripts/src/validate_docs.py` and report its actual diagnostics. Do not
claim that it proves semantic correctness or checks every possible figure.
Inspect proposed changes in an isolated copy; never edit tracked files.

Prefer standalone relative links to published Mermaid in `doc/diagram/`.
Do not introduce inline Mermaid or historical PNG references. Generated charts
belong under `output/charts/`. Verify figure targets and evidence, not just
existence. Report missing evidence rather than recovering historical content.

Report style, path, heading, table and Mermaid integrity findings as observed.
Registered or attested Mermaid validation is not a substitute for author review.
Follow `.opencode/agents/PATCH_POLICY.md` and emit one `HARNESS_RESULT_JSON`
line with evidence and any remaining blockers. Never apply or commit changes.

## Editorial and visual evidence rules

- Text-art diagrams are prohibited in published documentation, including fenced
  `txt`, `text`, `ascii` and unlabelled blocks. Real source code, grammar,
  shell commands and mathematical examples remain valid. Never disguise an
  ASCII diagram as code to bypass validation.
- When a visual explanation is useful, prefer a current author-reviewed external
  Mermaid diagram. Otherwise, submit a `DIAGRAM_REQUEST` with an architectural
  purpose and actual source paths, following EVIDENCE_REQUEST_POLICY.md. If the
  subject has no deterministic generator, leave the request deferred for a
  separate review. Do not publish inline Mermaid, invented images or unreviewed
  diagram files in a documentation patch.
- Accompany each figure with prose explaining its purpose, main components,
  relationships, design rationale and limitations supported by inspected code.
  Do not merely repeat the caption or infer runtime behavior from imports.
  Large figures must be visually inspected at final page size; propose smaller
  focused diagrams where necessary, never change approved Mermaid to fit a page.
- Use Maven commands supported by the current `pom.xml`. Verify class names
  against the actual tests; distinguish Surefire `-Dtest` from Failsafe `-Dit.test`.
  Do not invent quality gates, build wrappers, coverage thresholds or results.
- Give major topics clear sections; thesis headings may use `{.page-start}` on
  selected level-two headings for a deliberate page break. Do not force every
  subsection onto a separate page or insert blank pages for decoration.
