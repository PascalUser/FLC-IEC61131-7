# Code Generator

## Scope

Source inventory of production Java declarations in `compiler.generator`, `compiler.generator.defuzzification`, `compiler.generator.evaluation`, `compiler.generator.fuzzysets`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

CodeGenerator accepts a ControllerModel and exposes C++ implementation, header and test-bench generation methods. Source: [CodeGenerator.java](../../src/main/java/compiler/generator/CodeGenerator.java).

This is a focused view of the [generator module](generator.md).

## Source Packages

| Declared package                     | Java source files |
|--------------------------------------|------------------:|
| `compiler.generator`                 |                 5 |
| `compiler.generator.defuzzification` |                 2 |
| `compiler.generator.evaluation`      |                 2 |
| `compiler.generator.fuzzysets`       |                 6 |

Total: 15 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [ControllerModel.java](../../src/main/java/compiler/generator/ControllerModel.java) — `src/main/java/compiler/generator/ControllerModel.java`
- [CodeGenerator.java](../../src/main/java/compiler/generator/CodeGenerator.java) — `src/main/java/compiler/generator/CodeGenerator.java`

## Declaration Inventory

| Source file                                                                                                                                    | Declared top-level types      |
|------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------|
| [compiler/generator/CodeGenerator.java](../../src/main/java/compiler/generator/CodeGenerator.java)                                             | `CodeGenerator` (class)       |
| [compiler/generator/ControllerModel.java](../../src/main/java/compiler/generator/ControllerModel.java)                                         | `ControllerModel` (class)     |
| [compiler/generator/CppWriter.java](../../src/main/java/compiler/generator/CppWriter.java)                                                     | `CppWriter` (class)           |
| [compiler/generator/Fuzzifier.java](../../src/main/java/compiler/generator/Fuzzifier.java)                                                     | `Fuzzifier` (class)           |
| [compiler/generator/Variable.java](../../src/main/java/compiler/generator/Variable.java)                                                       | `Variable` (class)            |
| [compiler/generator/defuzzification/CentroidDefuzzifier.java](../../src/main/java/compiler/generator/defuzzification/CentroidDefuzzifier.java) | `CentroidDefuzzifier` (class) |
| [compiler/generator/defuzzification/Defuzzifier.java](../../src/main/java/compiler/generator/defuzzification/Defuzzifier.java)                 | `Defuzzifier` (class)         |
| [compiler/generator/evaluation/EvaluationMethod.java](../../src/main/java/compiler/generator/evaluation/EvaluationMethod.java)                 | `EvaluationMethod` (class)    |
| [compiler/generator/evaluation/MinMaxMethod.java](../../src/main/java/compiler/generator/evaluation/MinMaxMethod.java)                         | `MinMaxMethod` (class)        |
| [compiler/generator/fuzzysets/FuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/FuzzySet.java)                                   | `FuzzySet` (class)            |
| [compiler/generator/fuzzysets/SShapeFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/SShapeFuzzySet.java)                       | `SShapeFuzzySet` (class)      |
| [compiler/generator/fuzzysets/SingletonFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/SingletonFuzzySet.java)                 | `SingletonFuzzySet` (class)   |
| [compiler/generator/fuzzysets/TrapezoidFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/TrapezoidFuzzySet.java)                 | `TrapezoidFuzzySet` (class)   |
| [compiler/generator/fuzzysets/TriangularFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/TriangularFuzzySet.java)               | `TriangularFuzzySet` (class)  |
| [compiler/generator/fuzzysets/ZShapeFuzzySet.java](../../src/main/java/compiler/generator/fuzzysets/ZShapeFuzzySet.java)                       | `ZShapeFuzzySet` (class)      |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [doubles/ControllerLowerStub.java](../../src/test/java/doubles/ControllerLowerStub.java)
- [integration/lexer/parser/lowers/ControllerLowerIT.java](../../src/test/java/integration/lexer/parser/lowers/ControllerLowerIT.java)
- [system/simulation/ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java)
- [unit/generator/CodeGeneratorTest.java](../../src/test/java/unit/generator/CodeGeneratorTest.java)
- [unit/generator/evaluation/MinMaxMethodTest.java](../../src/test/java/unit/generator/evaluation/MinMaxMethodTest.java)
- [unit/generator/fuzzysets/FuzzySetTest.java](../../src/test/java/unit/generator/fuzzysets/FuzzySetTest.java)
- [unit/generator/fuzzysets/TrapezoidFuzzySetTest.java](../../src/test/java/unit/generator/fuzzysets/TrapezoidFuzzySetTest.java)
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

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [package_coupling.png](../assets/package_coupling.png)
- [test_coverage.png](../assets/test_coverage.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
