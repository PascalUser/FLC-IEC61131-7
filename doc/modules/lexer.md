# Lexical Analyzer

## Scope

Source inventory of production Java declarations in `compiler.lexer`, `compiler.lexer.internals`, `compiler.lexer.semantics`, `compiler.lexer.semantics.numbers`, `compiler.lexer.semantics.numbers.bases`, `compiler.lexer.semantics.strings`, `compiler.lexer.semantics.utils`, `compiler.lexer.transformers`, `compiler.lexer.transformers.hex_resolvers`, `compiler.lexer.transformers.utils`.
This is a minimal source-first baseline, not a complete semantic or architectural review.

## Purpose

The JFlex specification declares Lexer and imports the Parser class. Source: [Lexer.flex](../../src/main/java/compiler/lexer/Lexer.flex).

## Source Packages

| Declared package                            | Java source files |
|---------------------------------------------|------------------:|
| `compiler.lexer`                            |                 1 |
| `compiler.lexer.internals`                  |                 2 |
| `compiler.lexer.semantics`                  |                 6 |
| `compiler.lexer.semantics.numbers`          |                 4 |
| `compiler.lexer.semantics.numbers.bases`    |                 4 |
| `compiler.lexer.semantics.strings`          |                 3 |
| `compiler.lexer.semantics.utils`            |                 1 |
| `compiler.lexer.transformers`               |                12 |
| `compiler.lexer.transformers.hex_resolvers` |                 3 |
| `compiler.lexer.transformers.utils`         |                 1 |

Total: 37 Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.

## Key Sources

- [Lexer.flex](../../src/main/java/compiler/lexer/Lexer.flex) — `src/main/java/compiler/lexer/Lexer.flex`
- [Lexer.java](../../src/main/java/compiler/lexer/Lexer.java) — `src/main/java/compiler/lexer/Lexer.java`

## Declaration Inventory

| Source file                                                                                                                                                | Declared top-level types                |
|------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------|
| [compiler/lexer/Lexer.java](../../src/main/java/compiler/lexer/Lexer.java)                                                                                 | `Lexer` (class)                         |
| [compiler/lexer/internals/LexicalAnalyzers.java](../../src/main/java/compiler/lexer/internals/LexicalAnalyzers.java)                                       | `LexicalAnalyzers` (class)              |
| [compiler/lexer/internals/LexicalPreprocessors.java](../../src/main/java/compiler/lexer/internals/LexicalPreprocessors.java)                               | `LexicalPreprocessors` (class)          |
| [compiler/lexer/semantics/DateAndDayTimes.java](../../src/main/java/compiler/lexer/semantics/DateAndDayTimes.java)                                         | `DateAndDayTimes` (class)               |
| [compiler/lexer/semantics/Dates.java](../../src/main/java/compiler/lexer/semantics/Dates.java)                                                             | `Dates` (class)                         |
| [compiler/lexer/semantics/DayTimes.java](../../src/main/java/compiler/lexer/semantics/DayTimes.java)                                                       | `DayTimes` (class)                      |
| [compiler/lexer/semantics/Identifiers.java](../../src/main/java/compiler/lexer/semantics/Identifiers.java)                                                 | `Identifiers` (class)                   |
| [compiler/lexer/semantics/Intervals.java](../../src/main/java/compiler/lexer/semantics/Intervals.java)                                                     | `Intervals` (class)                     |
| [compiler/lexer/semantics/SemanticAnalyzer.java](../../src/main/java/compiler/lexer/semantics/SemanticAnalyzer.java)                                       | `SemanticAnalyzer` (interface)          |
| [compiler/lexer/semantics/numbers/Integers.java](../../src/main/java/compiler/lexer/semantics/numbers/Integers.java)                                       | `Integers` (class)                      |
| [compiler/lexer/semantics/numbers/Naturals.java](../../src/main/java/compiler/lexer/semantics/numbers/Naturals.java)                                       | `Naturals` (class)                      |
| [compiler/lexer/semantics/numbers/NumbersAnalyzer.java](../../src/main/java/compiler/lexer/semantics/numbers/NumbersAnalyzer.java)                         | `NumbersAnalyzer` (class)               |
| [compiler/lexer/semantics/numbers/Reals.java](../../src/main/java/compiler/lexer/semantics/numbers/Reals.java)                                             | `Reals` (class)                         |
| [compiler/lexer/semantics/numbers/bases/BaseNumbersAnalyzer.java](../../src/main/java/compiler/lexer/semantics/numbers/bases/BaseNumbersAnalyzer.java)     | `BaseNumbersAnalyzer` (class)           |
| [compiler/lexer/semantics/numbers/bases/Binary.java](../../src/main/java/compiler/lexer/semantics/numbers/bases/Binary.java)                               | `Binary` (class)                        |
| [compiler/lexer/semantics/numbers/bases/Hexadecimal.java](../../src/main/java/compiler/lexer/semantics/numbers/bases/Hexadecimal.java)                     | `Hexadecimal` (class)                   |
| [compiler/lexer/semantics/numbers/bases/Octal.java](../../src/main/java/compiler/lexer/semantics/numbers/bases/Octal.java)                                 | `Octal` (class)                         |
| [compiler/lexer/semantics/strings/Strings.java](../../src/main/java/compiler/lexer/semantics/strings/Strings.java)                                         | `Strings` (class)                       |
| [compiler/lexer/semantics/strings/StringsAnalyzer.java](../../src/main/java/compiler/lexer/semantics/strings/StringsAnalyzer.java)                         | `StringsAnalyzer` (class)               |
| [compiler/lexer/semantics/strings/WStrings.java](../../src/main/java/compiler/lexer/semantics/strings/WStrings.java)                                       | `WStrings` (class)                      |
| [compiler/lexer/semantics/utils/ReservedWords.java](../../src/main/java/compiler/lexer/semantics/utils/ReservedWords.java)                                 | `ReservedWords` (class)                 |
| [compiler/lexer/transformers/Nothing.java](../../src/main/java/compiler/lexer/transformers/Nothing.java)                                                   | `Nothing` (class)                       |
| [compiler/lexer/transformers/OmitLeadingZeroMagnitudes.java](../../src/main/java/compiler/lexer/transformers/OmitLeadingZeroMagnitudes.java)               | `OmitLeadingZeroMagnitudes` (class)     |
| [compiler/lexer/transformers/OmitLeadingZerosInMagnitudes.java](../../src/main/java/compiler/lexer/transformers/OmitLeadingZerosInMagnitudes.java)         | `OmitLeadingZerosInMagnitudes` (class)  |
| [compiler/lexer/transformers/OmitTrailingZeroMagnitudes.java](../../src/main/java/compiler/lexer/transformers/OmitTrailingZeroMagnitudes.java)             | `OmitTrailingZeroMagnitudes` (class)    |
| [compiler/lexer/transformers/OmitTrailingZerosInMagnitudes.java](../../src/main/java/compiler/lexer/transformers/OmitTrailingZerosInMagnitudes.java)       | `OmitTrailingZerosInMagnitudes` (class) |
| [compiler/lexer/transformers/StringEscapeResolver.java](../../src/main/java/compiler/lexer/transformers/StringEscapeResolver.java)                         | `StringEscapeResolver` (class)          |
| [compiler/lexer/transformers/StripBaseNumberLeadingZeros.java](../../src/main/java/compiler/lexer/transformers/StripBaseNumberLeadingZeros.java)           | `StripBaseNumberLeadingZeros` (class)   |
| [compiler/lexer/transformers/StripLeadingZeros.java](../../src/main/java/compiler/lexer/transformers/StripLeadingZeros.java)                               | `StripLeadingZeros` (class)             |
| [compiler/lexer/transformers/StripTrailingZeros.java](../../src/main/java/compiler/lexer/transformers/StripTrailingZeros.java)                             | `StripTrailingZeros` (class)            |
| [compiler/lexer/transformers/Transformer.java](../../src/main/java/compiler/lexer/transformers/Transformer.java)                                           | `Transformer` (class)                   |
| [compiler/lexer/transformers/UnderscoreRemover.java](../../src/main/java/compiler/lexer/transformers/UnderscoreRemover.java)                               | `UnderscoreRemover` (class)             |
| [compiler/lexer/transformers/UpperCaseConverter.java](../../src/main/java/compiler/lexer/transformers/UpperCaseConverter.java)                             | `UpperCaseConverter` (class)            |
| [compiler/lexer/transformers/hex_resolvers/HexResolver.java](../../src/main/java/compiler/lexer/transformers/hex_resolvers/HexResolver.java)               | `HexResolver` (class)                   |
| [compiler/lexer/transformers/hex_resolvers/StringHexResolver.java](../../src/main/java/compiler/lexer/transformers/hex_resolvers/StringHexResolver.java)   | `StringHexResolver` (class)             |
| [compiler/lexer/transformers/hex_resolvers/WStringHexResolver.java](../../src/main/java/compiler/lexer/transformers/hex_resolvers/WStringHexResolver.java) | `WStringHexResolver` (class)            |
| [compiler/lexer/transformers/utils/ExponentFinder.java](../../src/main/java/compiler/lexer/transformers/utils/ExponentFinder.java)                         | `ExponentFinder` (class)                |

## Test Sources

The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.

- [doubles/FakeReservedWords.java](../../src/test/java/doubles/FakeReservedWords.java)
- [unit/lexer/LexerDiagnosticHandlerTest.java](../../src/test/java/unit/lexer/LexerDiagnosticHandlerTest.java)
- [unit/lexer/LexerSymbolTableTest.java](../../src/test/java/unit/lexer/LexerSymbolTableTest.java)
- [unit/lexer/LexerTokenizationTest.java](../../src/test/java/unit/lexer/LexerTokenizationTest.java)
- [unit/lexer/transformers/OmitLeadingZeroMagnitudesTest.java](../../src/test/java/unit/lexer/transformers/OmitLeadingZeroMagnitudesTest.java)
- [unit/lexer/transformers/OmitLeadingZerosInMagnitudesTest.java](../../src/test/java/unit/lexer/transformers/OmitLeadingZerosInMagnitudesTest.java)
- [unit/lexer/transformers/OmitTrailingZeroMagnitudesTest.java](../../src/test/java/unit/lexer/transformers/OmitTrailingZeroMagnitudesTest.java)
- [unit/lexer/transformers/OmitTrailingZerosInMagnitudesTest.java](../../src/test/java/unit/lexer/transformers/OmitTrailingZerosInMagnitudesTest.java)
- [unit/lexer/transformers/StringEscapeResolverTest.java](../../src/test/java/unit/lexer/transformers/StringEscapeResolverTest.java)
- [unit/lexer/transformers/StringHexResolverTest.java](../../src/test/java/unit/lexer/transformers/StringHexResolverTest.java)
- [unit/lexer/transformers/WStringHexResolverTest.java](../../src/test/java/unit/lexer/transformers/WStringHexResolverTest.java)
- [utils/supports/ParserTestSupport.java](../../src/test/java/utils/supports/ParserTestSupport.java)

## Diagrams

Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.

- [lexer_class_diagram.mmd](../diagrams/lexer_class_diagram.mmd)
- [lexer_intervals_object.mmd](../diagrams/lexer_intervals_object.mmd)
- [lexer_package_flowchart.mmd](../diagrams/lexer_package_flowchart.mmd)
- [lexer_parser_sequence.mmd](../diagrams/lexer_parser_sequence.mmd)

## Charts

Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.

- [cyclomatic_complexity.png](../assets/cyclomatic_complexity.png)
- [diagnostics_error_vs_warning.png](../assets/diagnostics_error_vs_warning.png)
- [loc_per_module.png](../assets/loc_per_module.png)
- [package_coupling.png](../assets/package_coupling.png)
- [test_coverage.png](../assets/test_coverage.png)
- [transformer_chain_lengths.png](../assets/transformer_chain_lengths.png)

## Evidence Limits

- The inventory is based on declared packages and lexical top-level type detection.
- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.
- Existing diagram and chart references are candidates, not author approvals.
