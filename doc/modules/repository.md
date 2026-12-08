# Repository

## Scope

Source inventory of production Java declarations in `compiler.repository`, `compiler.repository.builders`, `compiler.repository.diagnostics`, `compiler.repository.diagnostics.general`, `compiler.repository.diagnostics.pinpointed`, `compiler.repository.diagnostics.pinpointed.outofrange`, `compiler.repository.diagnostics.pinpointed.outofrange.base`, `compiler.repository.enums`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

SymbolTable exposes lookup and insertion of LexemeInfo by lexeme. Source: [SymbolTable.java](../../src/main/java/compiler/repository/SymbolTable.java).

## Source Packages

| Declared package                                             | Java source files |
|--------------------------------------------------------------|------------------:|
| `compiler.repository`                                        |                 3 |
| `compiler.repository.builders`                               |                 4 |
| `compiler.repository.diagnostics`                            |                 1 |
| `compiler.repository.diagnostics.general`                    |                 7 |
| `compiler.repository.diagnostics.pinpointed`                 |                 8 |
| `compiler.repository.diagnostics.pinpointed.outofrange`      |                 7 |
| `compiler.repository.diagnostics.pinpointed.outofrange.base` |                 3 |
| `compiler.repository.enums`                                  |                 4 |

Total: 37 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [SymbolTable.java](../../src/main/java/compiler/repository/SymbolTable.java) — `src/main/java/compiler/repository/SymbolTable.java`
- [LexemeInfo.java](../../src/main/java/compiler/repository/LexemeInfo.java) — `src/main/java/compiler/repository/LexemeInfo.java`
- [DiagnosticsHandler.java](../../src/main/java/compiler/repository/DiagnosticsHandler.java) — `src/main/java/compiler/repository/DiagnosticsHandler.java`

## Declaration Inventory

| Source file                                                                                                                                                                                        | Declared top-level types            |
|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------|
| [compiler/repository/DiagnosticsHandler.java](../../src/main/java/compiler/repository/DiagnosticsHandler.java)                                                                                     | `DiagnosticsHandler` (class)        |
| [compiler/repository/LexemeInfo.java](../../src/main/java/compiler/repository/LexemeInfo.java)                                                                                                     | `LexemeInfo` (class)                |
| [compiler/repository/SymbolTable.java](../../src/main/java/compiler/repository/SymbolTable.java)                                                                                                   | `SymbolTable` (class)               |
| [compiler/repository/builders/Director.java](../../src/main/java/compiler/repository/builders/Director.java)                                                                                       | `Director` (class)                  |
| [compiler/repository/builders/LexemeInfoBuilder.java](../../src/main/java/compiler/repository/builders/LexemeInfoBuilder.java)                                                                     | `LexemeInfoBuilder` (class)         |
| [compiler/repository/builders/LexemeInfoMutator.java](../../src/main/java/compiler/repository/builders/LexemeInfoMutator.java)                                                                     | `LexemeInfoMutator` (interface)     |
| [compiler/repository/builders/LexemeInfoView.java](../../src/main/java/compiler/repository/builders/LexemeInfoView.java)                                                                           | `LexemeInfoView` (interface)        |
| [compiler/repository/diagnostics/Diagnostic.java](../../src/main/java/compiler/repository/diagnostics/Diagnostic.java)                                                                             | `Diagnostic` (interface)            |
| [compiler/repository/diagnostics/general/GeneralError.java](../../src/main/java/compiler/repository/diagnostics/general/GeneralError.java)                                                         | `GeneralError` (class)              |
| [compiler/repository/diagnostics/general/GeneralWarning.java](../../src/main/java/compiler/repository/diagnostics/general/GeneralWarning.java)                                                     | `GeneralWarning` (class)            |
| [compiler/repository/diagnostics/general/GeneratorWarning.java](../../src/main/java/compiler/repository/diagnostics/general/GeneratorWarning.java)                                                 | `GeneratorWarning` (class)          |
| [compiler/repository/diagnostics/general/InvalidUse.java](../../src/main/java/compiler/repository/diagnostics/general/InvalidUse.java)                                                             | `InvalidUse` (class)                |
| [compiler/repository/diagnostics/general/SemanticError.java](../../src/main/java/compiler/repository/diagnostics/general/SemanticError.java)                                                       | `SemanticError` (class)             |
| [compiler/repository/diagnostics/general/UndeclaredReference.java](../../src/main/java/compiler/repository/diagnostics/general/UndeclaredReference.java)                                           | `UndeclaredReference` (class)       |
| [compiler/repository/diagnostics/general/UnsupportedFeature.java](../../src/main/java/compiler/repository/diagnostics/general/UnsupportedFeature.java)                                             | `UnsupportedFeature` (class)        |
| [compiler/repository/diagnostics/pinpointed/IntervalConstructionError.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/IntervalConstructionError.java)                         | `IntervalConstructionError` (class) |
| [compiler/repository/diagnostics/pinpointed/OutOfRangeError.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/OutOfRangeError.java)                                             | `OutOfRangeError` (class)           |
| [compiler/repository/diagnostics/pinpointed/OutOfRangeWarning.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/OutOfRangeWarning.java)                                         | `OutOfRangeWarning` (class)         |
| [compiler/repository/diagnostics/pinpointed/PinpointedDiagnostic.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/PinpointedDiagnostic.java)                                   | `PinpointedDiagnostic` (class)      |
| [compiler/repository/diagnostics/pinpointed/PinpointedError.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/PinpointedError.java)                                             | `PinpointedError` (class)           |
| [compiler/repository/diagnostics/pinpointed/PinpointedWarning.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/PinpointedWarning.java)                                         | `PinpointedWarning` (class)         |
| [compiler/repository/diagnostics/pinpointed/StringLengthWarning.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/StringLengthWarning.java)                                     | `StringLengthWarning` (class)       |
| [compiler/repository/diagnostics/pinpointed/SyntaxError.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/SyntaxError.java)                                                     | `SyntaxError` (class)               |
| [compiler/repository/diagnostics/pinpointed/outofrange/DateAndTimeOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/DateAndTimeOutOfRange.java)           | `DateAndTimeOutOfRange` (class)     |
| [compiler/repository/diagnostics/pinpointed/outofrange/DateOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/DateOutOfRange.java)                         | `DateOutOfRange` (class)            |
| [compiler/repository/diagnostics/pinpointed/outofrange/IntegerOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/IntegerOutOfRange.java)                   | `IntegerOutOfRange` (class)         |
| [compiler/repository/diagnostics/pinpointed/outofrange/IntervalOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/IntervalOutOfRange.java)                 | `IntervalOutOfRange` (class)        |
| [compiler/repository/diagnostics/pinpointed/outofrange/NaturalOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/NaturalOutOfRange.java)                   | `NaturalOutOfRange` (class)         |
| [compiler/repository/diagnostics/pinpointed/outofrange/RealOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/RealOutOfRange.java)                         | `RealOutOfRange` (class)            |
| [compiler/repository/diagnostics/pinpointed/outofrange/TimeOfDayOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/TimeOfDayOutOfRange.java)               | `TimeOfDayOutOfRange` (class)       |
| [compiler/repository/diagnostics/pinpointed/outofrange/base/BinaryOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/base/BinaryOutOfRange.java)           | `BinaryOutOfRange` (class)          |
| [compiler/repository/diagnostics/pinpointed/outofrange/base/HexadecimalOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/base/HexadecimalOutOfRange.java) | `HexadecimalOutOfRange` (class)     |
| [compiler/repository/diagnostics/pinpointed/outofrange/base/OctalOutOfRange.java](../../src/main/java/compiler/repository/diagnostics/pinpointed/outofrange/base/OctalOutOfRange.java)             | `OctalOutOfRange` (class)           |
| [compiler/repository/enums/Source.java](../../src/main/java/compiler/repository/enums/Source.java)                                                                                                 | `Source` (enum)                     |
| [compiler/repository/enums/Subtype.java](../../src/main/java/compiler/repository/enums/Subtype.java)                                                                                               | `Subtype` (enum)                    |
| [compiler/repository/enums/Type.java](../../src/main/java/compiler/repository/enums/Type.java)                                                                                                     | `Type` (enum)                       |
| [compiler/repository/enums/Use.java](../../src/main/java/compiler/repository/enums/Use.java)                                                                                                       | `Use` (enum)                        |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [integration/lexer/parser/lowers/ControllerLowerIT.java](../../src/test/java/integration/lexer/parser/lowers/ControllerLowerIT.java)
- [integration/lexer/parser/semantics/RuleSemanticsIT.java](../../src/test/java/integration/lexer/parser/semantics/RuleSemanticsIT.java)
- [integration/lexer/parser/symboltable/ArrayIT.java](../../src/test/java/integration/lexer/parser/symboltable/ArrayIT.java)
- [integration/lexer/parser/symboltable/DeclarationErrorsIT.java](../../src/test/java/integration/lexer/parser/symboltable/DeclarationErrorsIT.java)
- [integration/lexer/parser/symboltable/DefuzzifierIT.java](../../src/test/java/integration/lexer/parser/symboltable/DefuzzifierIT.java)
- [integration/lexer/parser/symboltable/EnumerateIT.java](../../src/test/java/integration/lexer/parser/symboltable/EnumerateIT.java)
- [integration/lexer/parser/symboltable/FunctionBlockInterfaceIT.java](../../src/test/java/integration/lexer/parser/symboltable/FunctionBlockInterfaceIT.java)
- [integration/lexer/parser/symboltable/FuzzifierIT.java](../../src/test/java/integration/lexer/parser/symboltable/FuzzifierIT.java)
- [integration/lexer/parser/symboltable/OptionIT.java](../../src/test/java/integration/lexer/parser/symboltable/OptionIT.java)
- [integration/lexer/parser/symboltable/PrimitiveIT.java](../../src/test/java/integration/lexer/parser/symboltable/PrimitiveIT.java)
- [integration/lexer/parser/symboltable/StringIT.java](../../src/test/java/integration/lexer/parser/symboltable/StringIT.java)
- [integration/lexer/parser/symboltable/StructIT.java](../../src/test/java/integration/lexer/parser/symboltable/StructIT.java)
- [integration/lexer/parser/symboltable/SubrangeIT.java](../../src/test/java/integration/lexer/parser/symboltable/SubrangeIT.java)
- [integration/lexer/parser/symboltable/SymbolTableCleanupIT.java](../../src/test/java/integration/lexer/parser/symboltable/SymbolTableCleanupIT.java)
- [system/api/CompilerGoldenMasterIT.java](../../src/test/java/system/api/CompilerGoldenMasterIT.java)
- [system/simulation/ControllerSimulationIT.java](../../src/test/java/system/simulation/ControllerSimulationIT.java)
- [unit/generator/lowers/facades/IntegerDomainResolverTest.java](../../src/test/java/unit/generator/lowers/facades/IntegerDomainResolverTest.java)
- [unit/lexer/LexerDiagnosticHandlerTest.java](../../src/test/java/unit/lexer/LexerDiagnosticHandlerTest.java)
- [unit/lexer/LexerSymbolTableTest.java](../../src/test/java/unit/lexer/LexerSymbolTableTest.java)
- [unit/lexer/LexerTokenizationTest.java](../../src/test/java/unit/lexer/LexerTokenizationTest.java)
- [unit/parser/facades/MembershipFunctionClassifierTest.java](../../src/test/java/unit/parser/facades/MembershipFunctionClassifierTest.java)
- [unit/parser/facades/SymbolTableCleanerTest.java](../../src/test/java/unit/parser/facades/SymbolTableCleanerTest.java)
- [unit/parser/semantics/SemanticAnalyzerTest.java](../../src/test/java/unit/parser/semantics/SemanticAnalyzerTest.java)
- [unit/repository/SymbolTableTest.java](../../src/test/java/unit/repository/SymbolTableTest.java)
- [utils/LexemeInfoComparator.java](../../src/test/java/utils/LexemeInfoComparator.java)
- [utils/builders/Block.java](../../src/test/java/utils/builders/Block.java)
- [utils/supports/ControllerLowerSupport.java](../../src/test/java/utils/supports/ControllerLowerSupport.java)
- [utils/supports/ParserTestSupport.java](../../src/test/java/utils/supports/ParserTestSupport.java)
- [utils/supports/ParsingResults.java](../../src/test/java/utils/supports/ParsingResults.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [diagnostics_hierarchy.mmd](../diagrams/diagnostics_hierarchy.mmd)
- [package_dependencies.mmd](../diagrams/package_dependencies.mmd)
- [symboltable_storage.mmd](../diagrams/symboltable_storage.mmd)
- [utils_class_diagram.mmd](../diagrams/utils_class_diagram.mmd)

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [diagnostics_error_vs_warning.png](../assets/diagnostics_error_vs_warning.png)
- [enum_sizes.png](../assets/enum_sizes.png)
- [lexemeinfo_field_population.png](../assets/lexemeinfo_field_population.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [package_coupling.png](../assets/package_coupling.png)
- [symboltable_type_distribution.png](../assets/symboltable_type_distribution.png)
- [test_coverage.png](../assets/test_coverage.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
