# Abstract Syntax Tree

## Scope

Source inventory of production Java declarations in `compiler.ast`, `compiler.ast.ruleblock`, `compiler.ast.ruleblock.operators`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

AbstractSyntaxTree extends AbstractAstNode and accepts a list of rule-block nodes. Source: [AbstractSyntaxTree.java](../../src/main/java/compiler/ast/AbstractSyntaxTree.java).

## Source Packages

| Declared package                   | Java source files |
|------------------------------------|------------------:|
| `compiler.ast`                     |                 2 |
| `compiler.ast.ruleblock`           |                 8 |
| `compiler.ast.ruleblock.operators` |                10 |

Total: 20 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [AbstractSyntaxTree.java](../../src/main/java/compiler/ast/AbstractSyntaxTree.java) — `src/main/java/compiler/ast/AbstractSyntaxTree.java`

## Declaration Inventory

| Source file                                                                                                                        | Declared top-level types     |
|------------------------------------------------------------------------------------------------------------------------------------|------------------------------|
| [compiler/ast/AbstractAstNode.java](../../src/main/java/compiler/ast/AbstractAstNode.java)                                         | `AbstractAstNode` (class)    |
| [compiler/ast/AbstractSyntaxTree.java](../../src/main/java/compiler/ast/AbstractSyntaxTree.java)                                   | `AbstractSyntaxTree` (class) |
| [compiler/ast/ruleblock/BodyNode.java](../../src/main/java/compiler/ast/ruleblock/BodyNode.java)                                   | `BodyNode` (class)           |
| [compiler/ast/ruleblock/CondNode.java](../../src/main/java/compiler/ast/ruleblock/CondNode.java)                                   | `CondNode` (class)           |
| [compiler/ast/ruleblock/IdentifierNode.java](../../src/main/java/compiler/ast/ruleblock/IdentifierNode.java)                       | `IdentifierNode` (class)     |
| [compiler/ast/ruleblock/IfNode.java](../../src/main/java/compiler/ast/ruleblock/IfNode.java)                                       | `IfNode` (class)             |
| [compiler/ast/ruleblock/IsNode.java](../../src/main/java/compiler/ast/ruleblock/IsNode.java)                                       | `IsNode` (class)             |
| [compiler/ast/ruleblock/NotNode.java](../../src/main/java/compiler/ast/ruleblock/NotNode.java)                                     | `NotNode` (class)            |
| [compiler/ast/ruleblock/RuleBlockNode.java](../../src/main/java/compiler/ast/ruleblock/RuleBlockNode.java)                         | `RuleBlockNode` (class)      |
| [compiler/ast/ruleblock/WithNode.java](../../src/main/java/compiler/ast/ruleblock/WithNode.java)                                   | `WithNode` (class)           |
| [compiler/ast/ruleblock/operators/AsumNode.java](../../src/main/java/compiler/ast/ruleblock/operators/AsumNode.java)               | `AsumNode` (class)           |
| [compiler/ast/ruleblock/operators/BdifNode.java](../../src/main/java/compiler/ast/ruleblock/operators/BdifNode.java)               | `BdifNode` (class)           |
| [compiler/ast/ruleblock/operators/BsumNode.java](../../src/main/java/compiler/ast/ruleblock/operators/BsumNode.java)               | `BsumNode` (class)           |
| [compiler/ast/ruleblock/operators/MaxNode.java](../../src/main/java/compiler/ast/ruleblock/operators/MaxNode.java)                 | `MaxNode` (class)            |
| [compiler/ast/ruleblock/operators/MinNode.java](../../src/main/java/compiler/ast/ruleblock/operators/MinNode.java)                 | `MinNode` (class)            |
| [compiler/ast/ruleblock/operators/NsumNode.java](../../src/main/java/compiler/ast/ruleblock/operators/NsumNode.java)               | `NsumNode` (class)           |
| [compiler/ast/ruleblock/operators/Operator.java](../../src/main/java/compiler/ast/ruleblock/operators/Operator.java)               | `Operator` (enum)            |
| [compiler/ast/ruleblock/operators/OperatorFactory.java](../../src/main/java/compiler/ast/ruleblock/operators/OperatorFactory.java) | `OperatorFactory` (class)    |
| [compiler/ast/ruleblock/operators/OperatorNode.java](../../src/main/java/compiler/ast/ruleblock/operators/OperatorNode.java)       | `OperatorNode` (class)       |
| [compiler/ast/ruleblock/operators/ProdNode.java](../../src/main/java/compiler/ast/ruleblock/operators/ProdNode.java)               | `ProdNode` (class)           |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [integration/lexer/parser/ast/RuleBlockIT.java](../../src/test/java/integration/lexer/parser/ast/RuleBlockIT.java)
- [system/simulation/ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java)
- [unit/ast/AbstractAstNodeTest.java](../../src/test/java/unit/ast/AbstractAstNodeTest.java)
- [unit/ast/ruleblock/BodyNodeTest.java](../../src/test/java/unit/ast/ruleblock/BodyNodeTest.java)
- [unit/ast/ruleblock/CondNodeTest.java](../../src/test/java/unit/ast/ruleblock/CondNodeTest.java)
- [unit/ast/ruleblock/IdentifierNodeTest.java](../../src/test/java/unit/ast/ruleblock/IdentifierNodeTest.java)
- [unit/ast/ruleblock/IfNodeTest.java](../../src/test/java/unit/ast/ruleblock/IfNodeTest.java)
- [unit/ast/ruleblock/IsNodeTest.java](../../src/test/java/unit/ast/ruleblock/IsNodeTest.java)
- [unit/ast/ruleblock/NotNodeTest.java](../../src/test/java/unit/ast/ruleblock/NotNodeTest.java)
- [unit/ast/ruleblock/OperatorFactoryTest.java](../../src/test/java/unit/ast/ruleblock/OperatorFactoryTest.java)
- [unit/ast/ruleblock/OperatorNodeTest.java](../../src/test/java/unit/ast/ruleblock/OperatorNodeTest.java)
- [unit/ast/ruleblock/RuleBlockNodeTest.java](../../src/test/java/unit/ast/ruleblock/RuleBlockNodeTest.java)
- [unit/ast/ruleblock/RuleBlockTreeTest.java](../../src/test/java/unit/ast/ruleblock/RuleBlockTreeTest.java)
- [unit/ast/ruleblock/WithNodeTest.java](../../src/test/java/unit/ast/ruleblock/WithNodeTest.java)
- [unit/parser/semantics/SemanticAnalyzerTest.java](../../src/test/java/unit/parser/semantics/SemanticAnalyzerTest.java)
- [utils/supports/AstTestSupport.java](../../src/test/java/utils/supports/AstTestSupport.java)
- [utils/supports/ParserTestSupport.java](../../src/test/java/utils/supports/ParserTestSupport.java)
- [utils/supports/ParsingResults.java](../../src/test/java/utils/supports/ParsingResults.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [ast_class_diagram.mmd](../diagrams/ast_class_diagram.mmd)
- [ast_construction_sequence.mmd](../diagrams/ast_construction_sequence.mmd)
- [ast_package_flowchart.mmd](../diagrams/ast_package_flowchart.mmd)

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [ast_node_distribution.png](../assets/ast_node_distribution.png)
- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [package_coupling.png](../assets/package_coupling.png)
- [test_coverage.png](../assets/test_coverage.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
