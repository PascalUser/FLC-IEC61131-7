# Parser

## Scope

Source inventory of production Java declarations in `compiler.parser`, `compiler.parser.facades`, `compiler.parser.initializations`, `compiler.parser.initializations.leafs`, `compiler.parser.initializations.nodes`, `compiler.parser.metadata`, `compiler.parser.publishers`, `compiler.parser.publishers.leafs`, `compiler.parser.publishers.leafs.multiple`, `compiler.parser.publishers.leafs.single`, `compiler.parser.publishers.nodes`, `compiler.parser.semantics`, `compiler.parser.tree`, `compiler.parser.utils`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

The Bison grammar declares the Java Parser in compiler.parser and imports the shared symbol table. Source: [Parser.y](../../src/main/java/compiler/parser/Parser.y).

## Source Packages

| Declared package                            | Java source files |
|---------------------------------------------|------------------:|
| `compiler.parser`                           |                 1 |
| `compiler.parser.facades`                   |                 8 |
| `compiler.parser.initializations`           |                 2 |
| `compiler.parser.initializations.leafs`     |                 6 |
| `compiler.parser.initializations.nodes`     |                 3 |
| `compiler.parser.metadata`                  |                14 |
| `compiler.parser.publishers`                |                 1 |
| `compiler.parser.publishers.leafs`          |                 1 |
| `compiler.parser.publishers.leafs.multiple` |                 2 |
| `compiler.parser.publishers.leafs.single`   |                 6 |
| `compiler.parser.publishers.nodes`          |                 4 |
| `compiler.parser.semantics`                 |                12 |
| `compiler.parser.tree`                      |                 2 |
| `compiler.parser.utils`                     |                 6 |

Total: 68 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [Parser.y](../../src/main/java/compiler/parser/Parser.y) — `src/main/java/compiler/parser/Parser.y`
- [Parser.java](../../src/main/java/compiler/parser/Parser.java) — `src/main/java/compiler/parser/Parser.java`
- [Initialization.java](../../src/main/java/compiler/parser/initializations/Initialization.java) — `src/main/java/compiler/parser/initializations/Initialization.java`
- [StructInitialization.java](../../src/main/java/compiler/parser/initializations/nodes/StructInitialization.java) — `src/main/java/compiler/parser/initializations/nodes/StructInitialization.java`
- [RepeatedInitialization.java](../../src/main/java/compiler/parser/initializations/nodes/RepeatedInitialization.java) — `src/main/java/compiler/parser/initializations/nodes/RepeatedInitialization.java`
- [Publisher.java](../../src/main/java/compiler/parser/publishers/Publisher.java) — `src/main/java/compiler/parser/publishers/Publisher.java`

## Declaration Inventory

| Source file                                                                                                                                                                    | Declared top-level types               |
|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------|
| [compiler/parser/Parser.java](../../src/main/java/compiler/parser/Parser.java)                                                                                                 | `Parser` (class)                       |
| [compiler/parser/facades/ComponentResolver.java](../../src/main/java/compiler/parser/facades/ComponentResolver.java)                                                           | `ComponentResolver` (class)            |
| [compiler/parser/facades/DimensionCalculator.java](../../src/main/java/compiler/parser/facades/DimensionCalculator.java)                                                       | `DimensionCalculator` (class)          |
| [compiler/parser/facades/IdentifierInitializerParser.java](../../src/main/java/compiler/parser/facades/IdentifierInitializerParser.java)                                       | `IdentifierInitializerParser` (class)  |
| [compiler/parser/facades/MembershipFunctionClassifier.java](../../src/main/java/compiler/parser/facades/MembershipFunctionClassifier.java)                                     | `MembershipFunctionClassifier` (class) |
| [compiler/parser/facades/RangesParser.java](../../src/main/java/compiler/parser/facades/RangesParser.java)                                                                     | `RangesParser` (class)                 |
| [compiler/parser/facades/RightOperandResolver.java](../../src/main/java/compiler/parser/facades/RightOperandResolver.java)                                                     | `RightOperandResolver` (class)         |
| [compiler/parser/facades/RuleblockASTBuilder.java](../../src/main/java/compiler/parser/facades/RuleblockASTBuilder.java)                                                       | `RuleblockASTBuilder` (class)          |
| [compiler/parser/facades/SymbolTableCleaner.java](../../src/main/java/compiler/parser/facades/SymbolTableCleaner.java)                                                         | `SymbolTableCleaner` (class)           |
| [compiler/parser/initializations/Factory.java](../../src/main/java/compiler/parser/initializations/Factory.java)                                                               | `Factory` (class)                      |
| [compiler/parser/initializations/Initialization.java](../../src/main/java/compiler/parser/initializations/Initialization.java)                                                 | `Initialization` (interface)           |
| [compiler/parser/initializations/leafs/DefaultInitialization.java](../../src/main/java/compiler/parser/initializations/leafs/DefaultInitialization.java)                       | `DefaultInitialization` (class)        |
| [compiler/parser/initializations/leafs/EnumeratedInitialization.java](../../src/main/java/compiler/parser/initializations/leafs/EnumeratedInitialization.java)                 | `EnumeratedInitialization` (class)     |
| [compiler/parser/initializations/leafs/LeafInitialization.java](../../src/main/java/compiler/parser/initializations/leafs/LeafInitialization.java)                             | `LeafInitialization` (class)           |
| [compiler/parser/initializations/leafs/MacroInitialization.java](../../src/main/java/compiler/parser/initializations/leafs/MacroInitialization.java)                           | `MacroInitialization` (class)          |
| [compiler/parser/initializations/leafs/SubrangeInitialization.java](../../src/main/java/compiler/parser/initializations/leafs/SubrangeInitialization.java)                     | `SubrangeInitialization` (class)       |
| [compiler/parser/initializations/leafs/VariableInitialization.java](../../src/main/java/compiler/parser/initializations/leafs/VariableInitialization.java)                     | `VariableInitialization` (class)       |
| [compiler/parser/initializations/nodes/NodeInitialization.java](../../src/main/java/compiler/parser/initializations/nodes/NodeInitialization.java)                             | `NodeInitialization` (class)           |
| [compiler/parser/initializations/nodes/RepeatedInitialization.java](../../src/main/java/compiler/parser/initializations/nodes/RepeatedInitialization.java)                     | `RepeatedInitialization` (class)       |
| [compiler/parser/initializations/nodes/StructInitialization.java](../../src/main/java/compiler/parser/initializations/nodes/StructInitialization.java)                         | `StructInitialization` (class)         |
| [compiler/parser/metadata/ArrayMetadata.java](../../src/main/java/compiler/parser/metadata/ArrayMetadata.java)                                                                 | `ArrayMetadata` (class)                |
| [compiler/parser/metadata/CustomMetadata.java](../../src/main/java/compiler/parser/metadata/CustomMetadata.java)                                                               | `CustomMetadata` (class)               |
| [compiler/parser/metadata/DefuzzifierMetadata.java](../../src/main/java/compiler/parser/metadata/DefuzzifierMetadata.java)                                                     | `DefuzzifierMetadata` (class)          |
| [compiler/parser/metadata/EnumeratedMetadata.java](../../src/main/java/compiler/parser/metadata/EnumeratedMetadata.java)                                                       | `EnumeratedMetadata` (class)           |
| [compiler/parser/metadata/FunctionBlockMetadata.java](../../src/main/java/compiler/parser/metadata/FunctionBlockMetadata.java)                                                 | `FunctionBlockMetadata` (class)        |
| [compiler/parser/metadata/FuzzifierMetadata.java](../../src/main/java/compiler/parser/metadata/FuzzifierMetadata.java)                                                         | `FuzzifierMetadata` (class)            |
| [compiler/parser/metadata/MacroMetadata.java](../../src/main/java/compiler/parser/metadata/MacroMetadata.java)                                                                 | `MacroMetadata` (class)                |
| [compiler/parser/metadata/PragmaMetadata.java](../../src/main/java/compiler/parser/metadata/PragmaMetadata.java)                                                               | `PragmaMetadata` (class)               |
| [compiler/parser/metadata/PrimitiveMetadata.java](../../src/main/java/compiler/parser/metadata/PrimitiveMetadata.java)                                                         | `PrimitiveMetadata` (class)            |
| [compiler/parser/metadata/RuleBlockMetadata.java](../../src/main/java/compiler/parser/metadata/RuleBlockMetadata.java)                                                         | `RuleBlockMetadata` (class)            |
| [compiler/parser/metadata/StringMetadata.java](../../src/main/java/compiler/parser/metadata/StringMetadata.java)                                                               | `StringMetadata` (class)               |
| [compiler/parser/metadata/StructureMetadata.java](../../src/main/java/compiler/parser/metadata/StructureMetadata.java)                                                         | `StructureMetadata` (class)            |
| [compiler/parser/metadata/SubrangeMetadata.java](../../src/main/java/compiler/parser/metadata/SubrangeMetadata.java)                                                           | `SubrangeMetadata` (class)             |
| [compiler/parser/metadata/TermMetadata.java](../../src/main/java/compiler/parser/metadata/TermMetadata.java)                                                                   | `TermMetadata` (class)                 |
| [compiler/parser/publishers/Publisher.java](../../src/main/java/compiler/parser/publishers/Publisher.java)                                                                     | `Publisher` (interface)                |
| [compiler/parser/publishers/leafs/Declaration.java](../../src/main/java/compiler/parser/publishers/leafs/Declaration.java)                                                     | `Declaration` (class)                  |
| [compiler/parser/publishers/leafs/multiple/AnnonymousEnumeratedVariable.java](../../src/main/java/compiler/parser/publishers/leafs/multiple/AnnonymousEnumeratedVariable.java) | `AnnonymousEnumeratedVariable` (class) |
| [compiler/parser/publishers/leafs/multiple/MultipleDeclaration.java](../../src/main/java/compiler/parser/publishers/leafs/multiple/MultipleDeclaration.java)                   | `MultipleDeclaration` (class)          |
| [compiler/parser/publishers/leafs/single/AnnonymousEnumeratedField.java](../../src/main/java/compiler/parser/publishers/leafs/single/AnnonymousEnumeratedField.java)           | `AnnonymousEnumeratedField` (class)    |
| [compiler/parser/publishers/leafs/single/EnumeratedTypeDeclaration.java](../../src/main/java/compiler/parser/publishers/leafs/single/EnumeratedTypeDeclaration.java)           | `EnumeratedTypeDeclaration` (class)    |
| [compiler/parser/publishers/leafs/single/FuzzyDeclaration.java](../../src/main/java/compiler/parser/publishers/leafs/single/FuzzyDeclaration.java)                             | `FuzzyDeclaration` (class)             |
| [compiler/parser/publishers/leafs/single/MacrosPublisher.java](../../src/main/java/compiler/parser/publishers/leafs/single/MacrosPublisher.java)                               | `MacrosPublisher` (class)              |
| [compiler/parser/publishers/leafs/single/SingleDeclaration.java](../../src/main/java/compiler/parser/publishers/leafs/single/SingleDeclaration.java)                           | `SingleDeclaration` (class)            |
| [compiler/parser/publishers/leafs/single/StructureDeclaration.java](../../src/main/java/compiler/parser/publishers/leafs/single/StructureDeclaration.java)                     | `StructureDeclaration` (class)         |
| [compiler/parser/publishers/nodes/Block.java](../../src/main/java/compiler/parser/publishers/nodes/Block.java)                                                                 | `Block` (class)                        |
| [compiler/parser/publishers/nodes/DeclarationBlock.java](../../src/main/java/compiler/parser/publishers/nodes/DeclarationBlock.java)                                           | `DeclarationBlock` (class)             |
| [compiler/parser/publishers/nodes/FuzzyBlock.java](../../src/main/java/compiler/parser/publishers/nodes/FuzzyBlock.java)                                                       | `FuzzyBlock` (class)                   |
| [compiler/parser/publishers/nodes/StructureBlock.java](../../src/main/java/compiler/parser/publishers/nodes/StructureBlock.java)                                               | `StructureBlock` (class)               |
| [compiler/parser/semantics/ConstantAcceptingType.java](../../src/main/java/compiler/parser/semantics/ConstantAcceptingType.java)                                               | `ConstantAcceptingType` (class)        |
| [compiler/parser/semantics/DeclaredType.java](../../src/main/java/compiler/parser/semantics/DeclaredType.java)                                                                 | `DeclaredType` (class)                 |
| [compiler/parser/semantics/DistinctNames.java](../../src/main/java/compiler/parser/semantics/DistinctNames.java)                                                               | `DistinctNames` (class)                |
| [compiler/parser/semantics/EnumeratorOfType.java](../../src/main/java/compiler/parser/semantics/EnumeratorOfType.java)                                                         | `EnumeratorOfType` (class)             |
| [compiler/parser/semantics/ExistingField.java](../../src/main/java/compiler/parser/semantics/ExistingField.java)                                                               | `ExistingField` (class)                |
| [compiler/parser/semantics/FreshKeys.java](../../src/main/java/compiler/parser/semantics/FreshKeys.java)                                                                       | `FreshKeys` (class)                    |
| [compiler/parser/semantics/InitializerIsEnumeratedValue.java](../../src/main/java/compiler/parser/semantics/InitializerIsEnumeratedValue.java)                                 | `InitializerIsEnumeratedValue` (class) |
| [compiler/parser/semantics/OrderedBounds.java](../../src/main/java/compiler/parser/semantics/OrderedBounds.java)                                                               | `OrderedBounds` (class)                |
| [compiler/parser/semantics/RuleIs.java](../../src/main/java/compiler/parser/semantics/RuleIs.java)                                                                             | `RuleIs` (class)                       |
| [compiler/parser/semantics/RuleTermsBelongToVariables.java](../../src/main/java/compiler/parser/semantics/RuleTermsBelongToVariables.java)                                     | `RuleTermsBelongToVariables` (class)   |
| [compiler/parser/semantics/RuleVariableRoles.java](../../src/main/java/compiler/parser/semantics/RuleVariableRoles.java)                                                       | `RuleVariableRoles` (class)            |
| [compiler/parser/semantics/SemanticAnalyzer.java](../../src/main/java/compiler/parser/semantics/SemanticAnalyzer.java)                                                         | `SemanticAnalyzer` (interface)         |
| [compiler/parser/tree/ParserLabel.java](../../src/main/java/compiler/parser/tree/ParserLabel.java)                                                                             | `ParserLabel` (enum)                   |
| [compiler/parser/tree/ParserTreeNode.java](../../src/main/java/compiler/parser/tree/ParserTreeNode.java)                                                                       | `ParserTreeNode` (class)               |
| [compiler/parser/utils/ArrayParsingContext.java](../../src/main/java/compiler/parser/utils/ArrayParsingContext.java)                                                           | `ArrayParsingContext` (class)          |
| [compiler/parser/utils/ConditionParsingContext.java](../../src/main/java/compiler/parser/utils/ConditionParsingContext.java)                                                   | `ConditionParsingContext` (class)      |
| [compiler/parser/utils/IdentifierResolver.java](../../src/main/java/compiler/parser/utils/IdentifierResolver.java)                                                             | `IdentifierResolver` (class)           |
| [compiler/parser/utils/MembershipFunctionShape.java](../../src/main/java/compiler/parser/utils/MembershipFunctionShape.java)                                                   | `MembershipFunctionShape` (class)      |
| [compiler/parser/utils/ParsedInitializer.java](../../src/main/java/compiler/parser/utils/ParsedInitializer.java)                                                               | `ParsedInitializer` (class)            |
| [compiler/parser/utils/PathInitializationInfo.java](../../src/main/java/compiler/parser/utils/PathInitializationInfo.java)                                                     | `PathInitializationInfo` (class)       |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [integration/lexer/parser/symboltable/ArrayIT.java](../../src/test/java/integration/lexer/parser/symboltable/ArrayIT.java)
- [integration/lexer/parser/symboltable/DefuzzifierIT.java](../../src/test/java/integration/lexer/parser/symboltable/DefuzzifierIT.java)
- [integration/lexer/parser/symboltable/EnumerateIT.java](../../src/test/java/integration/lexer/parser/symboltable/EnumerateIT.java)
- [integration/lexer/parser/symboltable/OptionIT.java](../../src/test/java/integration/lexer/parser/symboltable/OptionIT.java)
- [integration/lexer/parser/symboltable/PrimitiveIT.java](../../src/test/java/integration/lexer/parser/symboltable/PrimitiveIT.java)
- [integration/lexer/parser/symboltable/StringIT.java](../../src/test/java/integration/lexer/parser/symboltable/StringIT.java)
- [integration/lexer/parser/symboltable/StructIT.java](../../src/test/java/integration/lexer/parser/symboltable/StructIT.java)
- [integration/lexer/parser/symboltable/SubrangeIT.java](../../src/test/java/integration/lexer/parser/symboltable/SubrangeIT.java)
- [unit/parser/ParserTest.java](../../src/test/java/unit/parser/ParserTest.java)
- [unit/parser/facades/MembershipFunctionClassifierTest.java](../../src/test/java/unit/parser/facades/MembershipFunctionClassifierTest.java)
- [unit/parser/facades/SymbolTableCleanerTest.java](../../src/test/java/unit/parser/facades/SymbolTableCleanerTest.java)
- [unit/parser/initializations/RepeatedInitializationTest.java](../../src/test/java/unit/parser/initializations/RepeatedInitializationTest.java)
- [unit/parser/initializations/StructInitializationTest.java](../../src/test/java/unit/parser/initializations/StructInitializationTest.java)
- [unit/parser/semantics/SemanticAnalyzerTest.java](../../src/test/java/unit/parser/semantics/SemanticAnalyzerTest.java)
- [utils/supports/ParserTestSupport.java](../../src/test/java/utils/supports/ParserTestSupport.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [parser_class_diagram_facades.mmd](../diagrams/parser_class_diagram_facades.mmd)
- [parser_class_diagram_initialization_composite.mmd](../diagrams/parser_class_diagram_initialization_composite.mmd)
- [parser_class_diagram_initializations.mmd](../diagrams/parser_class_diagram_initializations.mmd)
- [parser_class_diagram_initializations_hierarchy.mmd](../diagrams/parser_class_diagram_initializations_hierarchy.mmd)
- [parser_class_diagram_metadata.mmd](../diagrams/parser_class_diagram_metadata.mmd)
- [parser_class_diagram_publishers.mmd](../diagrams/parser_class_diagram_publishers.mmd)
- [parser_class_diagram_semantics.mmd](../diagrams/parser_class_diagram_semantics.mmd)
- [parser_class_diagram_utils.mmd](../diagrams/parser_class_diagram_utils.mmd)
- [parser_package_flowchart.mmd](../diagrams/parser_package_flowchart.mmd)
- [parser_sequence_diagram_lexer.mmd](../diagrams/parser_sequence_diagram_lexer.mmd)
- [publisher_sequence.mmd](../diagrams/publisher_sequence.mmd)
- [symboltable_storage.mmd](../diagrams/symboltable_storage.mmd)

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [package_coupling.png](../assets/package_coupling.png)
- [parser_grammar_stats.png](../assets/parser_grammar_stats.png)
- [test_coverage.png](../assets/test_coverage.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
