# FLC IEC 61131-7 Compiler

A Java-based compiler for Fuzzy Control Language (FCL), targeting the generation of C++ fuzzy controllers for Vivado HLS.

The project implements lexical analysis, syntactic and semantic analysis, abstract syntax tree construction, lowering, and code generation. It is based on IEC 61131-7 without claiming full standard conformance.

## Requirements

| Component | Version / Configuration                                |
|-----------|--------------------------------------------------------|
| Java      | 8 — source and target compatibility `1.8`              |
| Maven     | Build and dependency management                        |
| JFlex     | Maven plugin `1.9.1`                                   |
| GNU Bison | Parser generation; version not configured in `pom.xml` |

See [pom.xml](pom.xml) for the project dependencies and build configuration.

## Build and Test

```bash
mvn clean verify
```

Additional Maven commands:

| Command            | Purpose                                                      |
|--------------------|--------------------------------------------------------------|
| `mvn test`         | Execute unit tests                                           |
| `mvn package`      | Build the compiler artifact                                  |
| `mvn clean verify` | Execute the complete configured Maven verification lifecycle |

The lexer and parser specifications are maintained in:

- [Lexer.flex](src/main/java/compiler/lexer/Lexer.flex)
- [Parser.y](src/main/java/compiler/parser/Parser.y)

## Usage

```bash
java -jar target/flc-iec61131-7-compiler-1.0.0.jar <program.fcl> [output-directory]
```

### Entry Points

| Class                                                  | Responsibility                     |
|--------------------------------------------------------|------------------------------------|
| [Main](src/main/java/Main.java)                        | Executable application entry point |
| [Application](src/main/java/api/Application.java)      | Command-line argument handling     |
| [FlcCompiler](src/main/java/compiler/FlcCompiler.java) | Compiler pipeline orchestration    |

## Architecture

The compiler is organized as a sequence of transformation stages, coordinated by `FlcCompiler`.

| Stage                           | Responsibility                                                                                          |
|---------------------------------|---------------------------------------------------------------------------------------------------------|
| Lexical analysis                | Transform FCL source text into tokens through the JFlex-generated lexer and lexical semantic analyzers. |
| Syntactic and semantic analysis | Process tokens, populate the symbol table, construct the rule block AST, and report diagnostics.        |
| Lowering                        | Transform parser output into a controller model and identify constructs unsupported by the generator.   |
| Code generation                 | Produce C++ fuzzy controller files using a port of Luca Sarramone's generator.                          |

The semantic repository provides shared symbol information and diagnostic services throughout the compilation process.

### Architectural Diagrams

| Diagram                                                                                           | Review status   |
|---------------------------------------------------------------------------------------------------|-----------------|
| [Compiler package overview](doc/diagrams/compiler_package_flowchart.mmd)                          | Reference       |
| [Compiler pipeline sequence](doc/diagrams/compiler_pipeline_sequence.mmd)                         | Reference       |
| [Package dependencies](doc/diagrams/package_dependencies.mmd)                                     | Reference       |
| [Parser package overview](doc/diagrams/parser_package_flowchart.mmd)                              | Author-reviewed |
| [Parser initialization composite](doc/diagrams/parser_class_diagram_initialization_composite.mmd) | Author-reviewed |

Parser diagram approval records are maintained under [doc/diagram_reviews/parser/](doc/diagram_reviews/parser/).

Architectural diagrams describe structural relationships and implementation organization. They do not constitute runtime verification.

## Source Structure

Production compiler sources are organized under [src/main/java/compiler/](src/main/java/compiler/).

| Package                                                                 | Responsibility                    | Main components                                             |
|-------------------------------------------------------------------------|-----------------------------------|-------------------------------------------------------------|
| [`compiler`](src/main/java/compiler/)                                   | Compiler orchestration            | `FlcCompiler`, pipeline coordination                        |
| [`compiler.ast`](src/main/java/compiler/ast/)                           | Abstract syntax tree              | Rule blocks, operator nodes                                 |
| [`compiler.lexer`](src/main/java/compiler/lexer/)                       | Lexical analysis                  | Internal coordination, semantic analyzers, transformers     |
| [`compiler.parser`](src/main/java/compiler/parser/)                     | Syntactic and semantic analysis   | Facades, initializations, publishers, metadata, syntax tree |
| [`compiler.repository`](src/main/java/compiler/repository/)             | Shared semantic state             | Symbol table, lexeme information, diagnostics               |
| [`compiler.generator.lowers`](src/main/java/compiler/generator/lowers/) | Intermediate model transformation | Controller model builders, contexts, facades, sub-lowering  |
| [`compiler.generator`](src/main/java/compiler/generator/)               | Target code generation            | Fuzzy sets, rule evaluation, defuzzification                |

### Design Organization

The implementation separates language processing, semantic state management, intermediate model construction, and target code generation.

Several packages organize their responsibilities through dedicated builders, factories, facades, transformers, and publishers. Detailed class relationships and implementation decisions are described in the corresponding technical documentation.

## Technical Documentation

| Area                        | Documentation                                                                                 |
|-----------------------------|-----------------------------------------------------------------------------------------------|
| Compiler                    | [Compiler Entry Points](doc/modules/compiler.md)                                              |
| Lexical analysis            | [Lexical Analyzer](doc/modules/lexer.md)                                                      |
| Syntactic analysis          | [Parser](doc/modules/parser.md)                                                               |
| Intermediate representation | [Abstract Syntax Tree](doc/modules/ast.md)                                                    |
| Semantic repository         | [Repository](doc/modules/repository.md)                                                       |
| Model transformation        | [Lowering](doc/modules/lowering.md)                                                           |
| Code generation             | [Code Generation Module](doc/modules/generator.md) · [Code Generator](doc/modules/codegen.md) |
| Simulation                  | [Simulation Test Support](doc/modules/simulation.md)                                          |
| Compatibility               | [Repository Compatibility Reference](doc/modules/utils.md)                                    |

The academic documentation is maintained separately in the [thesis chapters](doc/thesis/).

## Documentation Harness

The project includes a documentation Harness designed to support source-backed documentation, automated structural validation, and supervised review.

Its workflow separates evidence collection, proposal generation, independent auditing, and author-controlled publication.

Agent-generated proposals are not automatically applied or committed to the repository.

| Resource                                                  | Description                              |
|-----------------------------------------------------------|------------------------------------------|
| [Harness](doc/HARNESS.md)                                 | Architecture and operational workflow    |
| [Environment](doc/HARNESS_ENVIRONMENT.md)                 | Dependencies and runtime configuration   |
| [Review Manager](doc/HARNESS_REVIEW.md)                   | Supervised review and publication        |
| [Patch Protocol](doc/PATCH_PROTOCOL.md)                   | Patch-first development workflow         |
| [Session Continuation](doc/agent-session-continuation.md) | Agent execution recovery                 |
| [Mermaid Sources](doc/diagrams/)                          | Persistent architectural diagram sources |

Generated evidence, charts, synthesis artifacts, and the compiled thesis are maintained under `output/`, outside version control.

Published Mermaid sources and author approval records remain versioned.

## Authors

- Matias Ortiz
- Victoriano Etcheverría
