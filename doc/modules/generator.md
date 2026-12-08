# Code Generation Module

## Scope

Source inventory of production Java declarations in `compiler.generator`, `compiler.generator.defuzzification`, `compiler.generator.evaluation`, `compiler.generator.fuzzysets`, `compiler.generator.lowers`, `compiler.generator.lowers.builders`, `compiler.generator.lowers.contexts`, `compiler.generator.lowers.facades`, `compiler.generator.lowers.sublowers`, `compiler.generator.lowers.utils`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

CodeGenerator accepts a ControllerModel and exposes C++ implementation, header and test-bench generation methods. Source: [CodeGenerator.java](../../src/main/java/compiler/generator/CodeGenerator.java).
ControllerLower implements the lowering contract for ControllerModel and exposes adapt(). Source: [ControllerLower.java](../../src/main/java/compiler/generator/lowers/ControllerLower.java).

Focused views: [Code generation](codegen.md) and [Lowering](lowering.md).

## Source Packages

| Declared package                      | Java source files |
|---------------------------------------|------------------:|
| `compiler.generator`                  |                 5 |
| `compiler.generator.defuzzification`  |                 2 |
| `compiler.generator.evaluation`       |                 2 |
| `compiler.generator.fuzzysets`        |                 6 |
| `compiler.generator.lowers`           |                 2 |
| `compiler.generator.lowers.builders`  |                 2 |
| `compiler.generator.lowers.contexts`  |                 4 |
| `compiler.generator.lowers.facades`   |                 2 |
| `compiler.generator.lowers.sublowers` |                 8 |
| `compiler.generator.lowers.utils`     |                 3 |

Total: 36 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [ControllerModel.java](../../src/main/java/compiler/generator/ControllerModel.java) — `src/main/java/compiler/generator/ControllerModel.java`
- [CodeGenerator.java](../../src/main/java/compiler/generator/CodeGenerator.java) — `src/main/java/compiler/generator/CodeGenerator.java`
- [ControllerLower.java](../../src/main/java/compiler/generator/lowers/ControllerLower.java) — `src/main/java/compiler/generator/lowers/ControllerLower.java`

## Declaration Inventory

| Source file                                                                                                                                            | Declared top-level types            |
|--------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------|
| [compiler/generator/CodeGenerator.java](../../src/main/java/compiler/generator/CodeGenerator.java)                                                     | `CodeGenerator` (class)             |
| [compiler/generator/ControllerModel.java](../../src/main/java/compiler/generator/ControllerModel.java)                                                 | `ControllerModel` (class)           |
| [compiler/generator/CppWriter.java](../../src/main/java/compiler/generator/CppWriter.java)                                                             | `CppWriter` (class)                 |
| [compiler/generator/Fuzzifier.java](../../src/main/java/compiler/generator/Fuzzifier.java)                                                             | `Fuzzifier` (class)                 |
| [compiler/generator/Variable.java](../../src/main/java/compiler/generator/Variable.java)                                                               | `Variable` (class)                  |
| [compiler/generator/defuzzification/CentroidDefuzzifier.java](../../src/main/java/compiler/generator/defuzzification/CentroidDefuzzifier.java)         | `CentroidDefuzzifier` (class)       |
| [compiler/generator/defuzzification/Defuzzifier.java](../../src/main/java/compiler/generator/defuzzification/Defuzzifier.java)                         | `Defuzzifier` (class)               |
| [compiler/generator/evaluation/EvaluationMethod.java](../../src/main/java/compiler/generator/evaluation/EvaluationMethod.java)                         | `EvaluationMethod` (class)          |
| [compiler/generator/evaluation/MinMaxMethod.java](../../src/main/java/compiler/generator/evaluation/MinMaxMethod.java)                                 | `MinMaxMethod` (class)              |
| [compiler/generator/fuzzysets/FuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/FuzzySet.java)                                           | `FuzzySet` (class)                  |
| [compiler/generator/fuzzysets/SShapeFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/SShapeFuzzySet.java)                               | `SShapeFuzzySet` (class)            |
| [compiler/generator/fuzzysets/SingletonFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/SingletonFuzzySet.java)                         | `SingletonFuzzySet` (class)         |
| [compiler/generator/fuzzysets/TrapezoidFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/TrapezoidFuzzySet.java)                         | `TrapezoidFuzzySet` (class)         |
| [compiler/generator/fuzzysets/TriangularFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/TriangularFuzzySet.java)                       | `TriangularFuzzySet` (class)        |
| [compiler/generator/fuzzysets/ZShapeFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/ZShapeFuzzySet.java)                               | `ZShapeFuzzySet` (class)            |
| [compiler/generator/lowers/ControllerLower.java](../../src/main/java/compiler/generator/lowers/ControllerLower.java)                                   | `ControllerLower` (class)           |
| [compiler/generator/lowers/Lower.java](../../src/main/java/compiler/generator/lowers/Lower.java)                                                       | `Lower` (interface)                 |
| [compiler/generator/lowers/builders/ControllerModelBuilder.java](../../src/main/java/compiler/generator/lowers/builders/ControllerModelBuilder.java)   | `ControllerModelBuilder` (class)    |
| [compiler/generator/lowers/builders/ControllerModelSchema.java](../../src/main/java/compiler/generator/lowers/builders/ControllerModelSchema.java)     | `ControllerModelSchema` (interface) |
| [compiler/generator/lowers/contexts/LoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/LoweringContext.java)                 | `LoweringContext` (class)           |
| [compiler/generator/lowers/contexts/RuleLoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/RuleLoweringContext.java)         | `RuleLoweringContext` (class)       |
| [compiler/generator/lowers/contexts/TermLoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/TermLoweringContext.java)         | `TermLoweringContext` (class)       |
| [compiler/generator/lowers/contexts/VarLoweringContext.java](../../src/main/java/compiler/generator/lowers/contexts/VarLoweringContext.java)           | `VarLoweringContext` (class)        |
| [compiler/generator/lowers/facades/IntegerDomainResolver.java](../../src/main/java/compiler/generator/lowers/facades/IntegerDomainResolver.java)       | `IntegerDomainResolver` (class)     |
| [compiler/generator/lowers/facades/TermSetFactory.java](../../src/main/java/compiler/generator/lowers/facades/TermSetFactory.java)                     | `TermSetFactory` (class)            |
| [compiler/generator/lowers/sublowers/BitWidthLower.java](../../src/main/java/compiler/generator/lowers/sublowers/BitWidthLower.java)                   | `BitWidthLower` (class)             |
| [compiler/generator/lowers/sublowers/FuzzyVariablesLower.java](../../src/main/java/compiler/generator/lowers/sublowers/FuzzyVariablesLower.java)       | `FuzzyVariablesLower` (class)       |
| [compiler/generator/lowers/sublowers/InputsLower.java](../../src/main/java/compiler/generator/lowers/sublowers/InputsLower.java)                       | `InputsLower` (class)               |
| [compiler/generator/lowers/sublowers/InternalVariablesLower.java](../../src/main/java/compiler/generator/lowers/sublowers/InternalVariablesLower.java) | `InternalVariablesLower` (class)    |
| [compiler/generator/lowers/sublowers/OutputsLower.java](../../src/main/java/compiler/generator/lowers/sublowers/OutputsLower.java)                     | `OutputsLower` (class)              |
| [compiler/generator/lowers/sublowers/RuleBlockLower.java](../../src/main/java/compiler/generator/lowers/sublowers/RuleBlockLower.java)                 | `RuleBlockLower` (class)            |
| [compiler/generator/lowers/sublowers/RuleLower.java](../../src/main/java/compiler/generator/lowers/sublowers/RuleLower.java)                           | `RuleLower` (class)                 |
| [compiler/generator/lowers/sublowers/TermLower.java](../../src/main/java/compiler/generator/lowers/sublowers/TermLower.java)                           | `TermLower` (class)                 |
| [compiler/generator/lowers/utils/ControllerModelState.java](../../src/main/java/compiler/generator/lowers/utils/ControllerModelState.java)             | `ControllerModelState` (class)      |
| [compiler/generator/lowers/utils/IntegerDomain.java](../../src/main/java/compiler/generator/lowers/utils/IntegerDomain.java)                           | `IntegerDomain` (class)             |
| [compiler/generator/lowers/utils/SymbolKeys.java](../../src/main/java/compiler/generator/lowers/utils/SymbolKeys.java)                                 | `SymbolKeys` (class)                |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [doubles/ControllerLowerStub.java](../../src/test/java/doubles/ControllerLowerStub.java)
- [integration/lexer/parser/lowers/ControllerLowerIT.java](../../src/test/java/integration/lexer/parser/lowers/ControllerLowerIT.java)
- [system/simulation/ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java)
- [unit/generator/CodeGeneratorTest.java](../../src/test/java/unit/generator/CodeGeneratorTest.java)
- [unit/generator/evaluation/MinMaxMethodTest.java](../../src/test/java/unit/generator/evaluation/MinMaxMethodTest.java)
- [unit/generator/fuzzysets/FuzzySetTest.java](../../src/test/java/unit/generator/fuzzysets/FuzzySetTest.java)
- [unit/generator/fuzzysets/TrapezoidFuzzySetTest.java](../../src/test/java/unit/generator/fuzzysets/TrapezoidFuzzySetTest.java)
- [unit/generator/lowers/facades/IntegerDomainResolverTest.java](../../src/test/java/unit/generator/lowers/facades/IntegerDomainResolverTest.java)
- [utils/simulation/MinMaxEvaluation.java](../../src/test/java/utils/simulation/MinMaxEvaluation.java)
- [utils/simulation/MinMaxEvaluationTest.java](../../src/test/java/utils/simulation/MinMaxEvaluationTest.java)
- [utils/simulation/QuantizedSimulator.java](../../src/test/java/utils/simulation/QuantizedSimulator.java)
- [utils/simulation/ReferenceSimulator.java](../../src/test/java/utils/simulation/ReferenceSimulator.java)
- [utils/simulation/SimulationComparison.java](../../src/test/java/utils/simulation/SimulationComparison.java)
- [utils/supports/ControllerLowerSupport.java](../../src/test/java/utils/supports/ControllerLowerSupport.java)
- [utils/supports/EvaluationTestSupport.java](../../src/test/java/utils/supports/EvaluationTestSupport.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [codegen_class_diagram.mmd](../diagrams/codegen_class_diagram.mmd)
- [codegen_controller_sequence.mmd](../diagrams/codegen_controller_sequence.mmd)
- [codegen_package_flowchart.mmd](../diagrams/codegen_package_flowchart.mmd)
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
