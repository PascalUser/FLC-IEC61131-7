# FLC IEC 61131-7 Compiler

Compiler for Fuzzy Control Language (FCL). The source inventory below is the starting point for technical documentation; it does not claim full standard conformance.

## Build and Test

See [pom.xml](pom.xml) for Maven build configuration and dependencies.

- Java source level: `1.8`.
- Java target level: `1.8`.
- JFlex plugin version: `1.9.1`.

```bash
mvn clean verify
mvn test
mvn package
```

Parser specification: [Parser.y](src/main/java/compiler/parser/Parser.y).

Lexer specification: [Lexer.flex](src/main/java/compiler/lexer/Lexer.flex).

## Usage

```bash
java -jar target/flc-iec61131-7-compiler-1.0-SNAPSHOT.jar <program.fcl> [output-directory]
```

Entry points: [Main.java](src/main/java/Main.java), [Application.java](src/main/java/api/Application.java), [FlcCompiler.java](src/main/java/compiler/FlcCompiler.java).

## Architecture

- [compiler_package_flowchart.mmd](doc/diagrams/compiler_package_flowchart.mmd)
- [compiler_pipeline_sequence.mmd](doc/diagrams/compiler_pipeline_sequence.mmd)
- [package_dependencies.mmd](doc/diagrams/package_dependencies.mmd)

Diagram references require architectural review; they are not runtime proof.

## Technical Documentation

- [Compiler Entry Points](doc/modules/compiler.md)
- [Lexical Analyzer](doc/modules/lexer.md)
- [Parser](doc/modules/parser.md)
- [Abstract Syntax Tree](doc/modules/ast.md)
- [Code Generation Module](doc/modules/generator.md)
- [Repository](doc/modules/repository.md)
- [Code Generator](doc/modules/codegen.md)
- [Lowering](doc/modules/lowering.md)
- [Simulation Test Support](doc/modules/simulation.md)
- [Repository Compatibility Reference](doc/modules/utils.md)

## Documentation Workflow

The [Harness](doc/HARNESS.md) generates source-backed evidence and reviewable proposals. It does not automatically publish or commit agent changes. Start with the offline Parser workflow; use the [Review Manager](doc/HARNESS_REVIEW.md) for author decisions.

- [Environment and dependencies](doc/HARNESS_ENVIRONMENT.md)
- [Patch protocol](doc/PATCH_PROTOCOL.md)
- [Session continuation](doc/agent-session-continuation.md)
- [Thesis chapters](doc/thesis/)
- [Persistent Mermaid sources](doc/diagrams/)

Generated evidence, charts, synthesis and the compiled thesis belong under `output/`, not Git. Approved Mermaid sources and their attestations remain versioned.

## Authors

* Matías Ortiz
* Victoriano Etcheverría
