# Lowering

## Scope

Source inventory of production Java declarations in `compiler.generator.lowers`, `compiler.generator.lowers.builders`, `compiler.generator.lowers.contexts`, `compiler.generator.lowers.facades`, `compiler.generator.lowers.sublowers`, `compiler.generator.lowers.utils`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

ControllerLower implements the lowering contract for ControllerModel and exposes adapt(). Source: [ControllerLower.java](../../src/main/java/compiler/generator/lowers/ControllerLower.java).

This is a focused view of the [generator module](generator.md).

## Source Packages

| Declared package | Java source files |
|---|---:|
| `compiler.generator.lowers` | 2 |
| `compiler.generator.lowers.builders` | 2 |
| `compiler.generator.lowers.contexts` | 4 |
| `compiler.generator.lowers.facades` | 2 |
| `compiler.generator.lowers.sublowers` | 8 |
| `compiler.generator.lowers.utils` | 3 |

Total: 21 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [ControllerLower.java](../../src/main/java/compiler/generator/lowers/ControllerLower.java) — `src/main/java/compiler/generator/lowers/ControllerLower.java`
- [Lower.java](../../src/main/java/compiler/generator/lowers/Lower.java) — `src/main/java/compiler/generator/lowers/Lower.java`

## Declaration Inventory

| Source file | Declared top-level types |
|---|---|
| [compiler/generator/lowers/ControllerLower.java](../../src/main/java/compiler/generator/lowers/ControllerLower.java) | `ControllerLower` (class) |
| [compiler/generator/lowers/Lower.java](../../src/main/java/compiler/generator/lowers/Lower.java) | `Lower` (interface) |
| [compiler/generator/lowers/builders/ControllerModelBuilder.java](../../src/main/java/compiler/generator/lowers/builders/ControllerModelBuilder.java) | `ControllerModelBuilder` (class) |
| [compiler/generator/lowers/builders/ControllerModelSchema.java](../../src/main/java/compiler/generator/lowers/builders/ControllerModelSchema.java) | `ControllerModelSchema` (interface) |
| [compiler/generator/lowers/contexts/LoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/LoweringContext.java) | `LoweringContext` (class) |
| [compiler/generator/lowers/contexts/RuleLoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/RuleLoweringContext.java) | `RuleLoweringContext` (class) |
| [compiler/generator/lowers/contexts/TermLoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/TermLoweringContext.java) | `TermLoweringContext` (class) |
| [compiler/generator/lowers/contexts/VarLoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/VarLoweringContext.java) | `VarLoweringContext` (class) |
| [compiler/generator/lowers/facades/IntegerDomainResolver.java](../../src/main/java/compiler/generator/lowers/facades/IntegerDomainResolver.java) | `IntegerDomainResolver` (class) |
| [compiler/generator/lowers/facades/TermSetFactory.java](../../src/main/java/compiler/generator/lowers/facades/TermSetFactory.java) | `TermSetFactory` (class) |
| [compiler/generator/lowers/sublowers/BitWidthLower.java](../../src/main/java/compiler/generator/lowers/sublowers/BitWidthLower.java) | `BitWidthLower` (class) |
| [compiler/generator/lowers/sublowers/FuzzyVariablesLower.java](../../src/main/java/compiler/generator/lowers/sublowers/FuzzyVariablesLower.java) | `FuzzyVariablesLower` (class) |
| [compiler/generator/lowers/sublowers/InputsLower.java](../../src/main/java/compiler/generator/lowers/sublowers/InputsLower.java) | `InputsLower` (class) |
| [compiler/generator/lowers/sublowers/InternalVariablesLower.java](../../src/main/java/compiler/generator/lowers/sublowers/InternalVariablesLower.java) | `InternalVariablesLower` (class) |
| [compiler/generator/lowers/sublowers/OutputsLower.java](../../src/main/java/compiler/generator/lowers/sublowers/OutputsLower.java) | `OutputsLower` (class) |
| [compiler/generator/lowers/sublowers/RuleBlockLower.java](../../src/main/java/compiler/generator/lowers/sublowers/RuleBlockLower.java) | `RuleBlockLower` (class) |
| [compiler/generator/lowers/sublowers/RuleLower.java](../../src/main/java/compiler/generator/lowers/sublowers/RuleLower.java) | `RuleLower` (class) |
| [compiler/generator/lowers/sublowers/TermLower.java](../../src/main/java/compiler/generator/lowers/sublowers/TermLower.java) | `TermLower` (class) |
| [compiler/generator/lowers/utils/ControllerModelState.java](../../src/main/java/compiler/generator/lowers/utils/ControllerModelState.java) | `ControllerModelState` (class) |
| [compiler/generator/lowers/utils/IntegerDomain.java](../../src/main/java/compiler/generator/lowers/utils/IntegerDomain.java) | `IntegerDomain` (class) |
| [compiler/generator/lowers/utils/SymbolKeys.java](../../src/main/java/compiler/generator/lowers/utils/SymbolKeys.java) | `SymbolKeys` (class) |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [doubles/ControllerLowerStub.java](../../src/test/java/doubles/ControllerLowerStub.java)
- [system/simulation/ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java)
- [unit/generator/lowers/facades/IntegerDomainResolverTest.java](../../src/test/java/unit/generator/lowers/facades/IntegerDomainResolverTest.java)
- [utils/supports/ControllerLowerSupport.java](../../src/test/java/utils/supports/ControllerLowerSupport.java)
- [utils/supports/EvaluationTestSupport.java](../../src/test/java/utils/supports/EvaluationTestSupport.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [lowering_class_diagram.mmd](../diagrams/lowering_class_diagram.mmd)
- [lowering_controller_sequence.mmd](../diagrams/lowering_controller_sequence.mmd)
- [lowering_package_flowchart.mmd](../diagrams/lowering_package_flowchart.mmd)

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [lowering_overview.png](../assets/lowering_overview.png)
- [package_coupling.png](../assets/package_coupling.png)
- [test_coverage.png](../assets/test_coverage.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
