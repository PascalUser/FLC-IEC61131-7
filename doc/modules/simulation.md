# Simulation Test Support

## Scope

Source inventory of test Java declarations in `system.simulation`, `utils.simulation`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

ReferenceSimulator accepts a ControllerModel and exposes evaluation of double inputs. Source: [ReferenceSimulator.java](../../src/test/java/utils/simulation/ReferenceSimulator.java).
QuantizedSimulator accepts a ControllerModel and exposes evaluation of integer inputs. Source: [QuantizedSimulator.java](../../src/test/java/utils/simulation/QuantizedSimulator.java).

Simulation sources listed here belong to `src/test/java/`, not a production compiler package.

## Source Packages

| Declared package    | Java source files |
|---------------------|------------------:|
| `system.simulation` |                 1 |
| `utils.simulation`  |                 6 |

Total: 7 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [ReferenceSimulator.java](../../src/test/java/utils/simulation/ReferenceSimulator.java) — `src/test/java/utils/simulation/ReferenceSimulator.java`
- [QuantizedSimulator.java](../../src/test/java/utils/simulation/QuantizedSimulator.java) — `src/test/java/utils/simulation/QuantizedSimulator.java`
- [ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java) — `src/test/java/system/simulation/ControllerSimulationIT.java`

## Declaration Inventory

| Source file                                                                                                        | Declared top-level types         |
|--------------------------------------------------------------------------------------------------------------------|----------------------------------|
| [system/simulation/ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java) | `ControllerSimulationIT` (class) |
| [utils/simulation/MinMaxEvaluation.java](../../src/test/java/utils/simulation/MinMaxEvaluation.java)               | `MinMaxEvaluation` (class)       |
| [utils/simulation/MinMaxEvaluationTest.java](../../src/test/java/utils/simulation/MinMaxEvaluationTest.java)       | `MinMaxEvaluationTest` (class)   |
| [utils/simulation/OutputComparison.java](../../src/test/java/utils/simulation/OutputComparison.java)               | `OutputComparison` (class)       |
| [utils/simulation/QuantizedSimulator.java](../../src/test/java/utils/simulation/QuantizedSimulator.java)           | `QuantizedSimulator` (class)     |
| [utils/simulation/ReferenceSimulator.java](../../src/test/java/utils/simulation/ReferenceSimulator.java)           | `ReferenceSimulator` (class)     |
| [utils/simulation/SimulationComparison.java](../../src/test/java/utils/simulation/SimulationComparison.java)       | `SimulationComparison` (class)   |

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [simulation_class_diagram.mmd](../diagrams/simulation_class_diagram.mmd)
- [simulation_comparison_sequence.mmd](../diagrams/simulation_comparison_sequence.mmd)
- [simulation_package_flowchart.mmd](../diagrams/simulation_package_flowchart.mmd)

## Charts

[Generated compiler-wide inventory and line coverage when available](../../output/charts/general_statistics.png)

No module-specific chart is asserted here; additional measurements require source-backed evidence.

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
