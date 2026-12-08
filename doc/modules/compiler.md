# Compiler Entry Points

## Scope

Source inventory of production Java declarations in `default package`, `api`, `compiler`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

FlcCompiler.compile invokes parsing, controller lowering and code generation, returning generated files. Source: [FlcCompiler.java](../../src/main/java/compiler/FlcCompiler.java).

## Source Packages

| Declared package  | Java source files |
|-------------------|------------------:|
| `default package` |                 1 |
| `api`             |                 1 |
| `compiler`        |                 2 |

Total: 4 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [Main.java](../../src/main/java/Main.java) — `src/main/java/Main.java`
- [Application.java](../../src/main/java/api/Application.java) — `src/main/java/api/Application.java`
- [FlcCompiler.java](../../src/main/java/compiler/FlcCompiler.java) — `src/main/java/compiler/FlcCompiler.java`
- [GeneratedFile.java](../../src/main/java/compiler/GeneratedFile.java) — `src/main/java/compiler/GeneratedFile.java`

## Declaration Inventory

| Source file                                                                    | Declared top-level types |
|--------------------------------------------------------------------------------|--------------------------|
| [Main.java](../../src/main/java/Main.java)                                     | `Main` (class)           |
| [api/Application.java](../../src/main/java/api/Application.java)               | `Application` (class)    |
| [compiler/FlcCompiler.java](../../src/main/java/compiler/FlcCompiler.java)     | `FlcCompiler` (class)    |
| [compiler/GeneratedFile.java](../../src/main/java/compiler/GeneratedFile.java) | `GeneratedFile` (class)  |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [system/api/ApplicationIT.java](../../src/test/java/system/api/ApplicationIT.java)
- [system/api/CompilerGoldenMasterIT.java](../../src/test/java/system/api/CompilerGoldenMasterIT.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [compiler_class_diagram.mmd](../diagrams/compiler_class_diagram.mmd)
- [compiler_package_flowchart.mmd](../diagrams/compiler_package_flowchart.mmd)
- [compiler_pipeline_sequence.mmd](../diagrams/compiler_pipeline_sequence.mmd)

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [general_statistics.png](../assets/general_statistics.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [package_coupling.png](../assets/package_coupling.png)
- [test_coverage.png](../assets/test_coverage.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
