# Parser Module Documentation

The IEC 61131-7 parser builds on the Bison-generated LALR(1) grammar to drive syntax analysis, publish symbol declarations to the symbol table with their initializations and rule-block ASTs.

## Purpose

The parser package consumes tokens from the lexer through the Bison-generated `Parser` class, executes semantic actions bound to grammar reductions, and populates the `SymbolTable` through `Publisher` implementations. It owns declaration publishing, type metadata, initializations (primitive, enumerated, subrange, array, struct, macro), fuzzify/defuzzify/rule-block linguistic terms, and facade utilities for array ranges, dimensions, macros, identifiers, and membership-function classification.

## Package Diagram

```mermaid
flowchart LR
    subgraph ParserModule["Parser"]
        direction TB
        Core["<b>Parser</b><br/><i>Core logic</i>"]
        Metadata["<b>Metadata</b><br/><i>Builds Symbol Table entry<br/>contents per data type</i>"]
        Publishers["<b>Publishers</b><br/><i>Publishes entries into<br/>the Symbol Table</i>"]
        Semantics["<b>Semantics</b><br/><i>Validates IEC-61131-7 code</i>"]

        subgraph Initializations["Initializations (Composite)<br/><i>Initializer representation in Symbol Table</i>"]
            direction LR
            Nodes["<b>Nodes</b><br/><i>Composite</i>"]
            Leafs["<b>Leafs</b><br/><i>Leaf</i>"]
            Nodes -->|contains| Leafs
            Nodes -->|contains| Nodes
        end

        subgraph CrossCutting["Shared / Passive Packages"]
            direction LR
            Facades["<b>Facades</b><br/><i>Abstracts logic behind a name</i>"]
            Utils["<b>Utils</b><br/><i>Shared structures (DTOs)</i>"]
        end

        Core -->|builds types with| Metadata
        Metadata -->|builds initializers with| Initializations
        Core -->|passes loaded builder to| Publishers
        Core -->|validates code with| Semantics
    end

    subgraph ASTModule["AST"]
        direction TB
        ASTCore["<b>Abstract Syntax Tree</b><br/><i>Program representation</i>"]
    end

    subgraph Repository["Repository"]
        direction TB
        Enums["<b>Enums</b><br/><i>Valid enum values</i>"]
        Builders["<b>Builders</b><br/><i>Symbol Table entry builders</i>"]
    end

    SymbolTable[("<b>Symbol Table</b>")]

%% Main outputs & dependencies
    Core -->|builds| ASTModule
    Publishers -->|populates| SymbolTable
    ParserModule -->|uses| Repository
```

The flow moves from the lexer into `Parser`, which coordinates `Director` and `LexemeInfoBuilder` recipes, delegates declaration publishing to `Publisher` implementations, and writes results into `SymbolTable`. Metadata objects implement `LexemeInfoView` to describe symbol attributes.

## Class Diagrams

### Facades

```mermaid
classDiagram
    namespace Facades {
        class ComponentResolver
        class DimensionCalculator
        class IdentifierInitializerParser
        class MembershipFunctionClassifier
        class RangesParser
        class RightOperandResolver
        class RuleblockASTBuilder
        class SymbolTableCleaner
    }
```
### Initializations

```mermaid
classDiagram
    namespace Initializations {
        class Factory
        class Initialization
    }
    namespace Leafs {
        class DefaultInitialization
        class EnumeratedInitialization
        class LeafInitialization
        class MacroInitialization
        class SubrangeInitialization
        class VariableInitialization
    }
    namespace Nodes {
        class NodeInitialization
        class RepeatedInitialization
        class StructInitialization
    }

    Initialization <|.. LeafInitialization
    Initialization <|.. NodeInitialization
    LeafInitialization <|-- DefaultInitialization
    LeafInitialization <|-- EnumeratedInitialization
    LeafInitialization <|-- MacroInitialization
    LeafInitialization <|-- SubrangeInitialization
    LeafInitialization <|-- VariableInitialization
    NodeInitialization <|-- RepeatedInitialization
    NodeInitialization <|-- StructInitialization
```

### Metadata

```mermaid
classDiagram
    namespace Metadata {
        class ArrayMetadata
        class CustomMetadata
        class DefuzzifierMetadata
        class EnumeratedMetadata
        class FunctionBlockMetadata
        class FuzzifierMetadata
        class MacroMetadata
        class PragmaMetadata
        class PrimitiveMetadata
        class RuleBlockMetadata
        class StringMetadata
        class StructureMetadata
        class SubrangeMetadata
        class TermMetadata
    }
```

### Publishers

```mermaid
classDiagram
    namespace Publishers {
        class Publisher
    }
    namespace Leafs {
        class Declaration
    }
    namespace Multiple {
        class AnnonymousEnumeratedVariable
        class MultipleDeclaration
    }
    namespace Single {
        class AnnonymousEnumeratedField
        class EnumeratedTypeDeclaration
        class FuzzyDeclaration
        class MacrosPublisher
        class SingleDeclaration
        class StructureDeclaration
    }
    namespace Nodes {
        class Block
        class DeclarationBlock
        class FuzzyBlock
        class StructureBlock
    }

    Publisher <|.. Block
    Publisher <|.. Declaration
    Block <|-- DeclarationBlock
    Block <|-- FuzzyBlock
    Block <|-- StructureBlock
    Declaration <|-- MultipleDeclaration
    Declaration <|-- SingleDeclaration
    MultipleDeclaration <|-- AnnonymousEnumeratedVariable
    SingleDeclaration <|-- AnnonymousEnumeratedField
    SingleDeclaration <|-- EnumeratedTypeDeclaration
    SingleDeclaration <|-- FuzzyDeclaration
    SingleDeclaration <|-- StructureDeclaration
```

### Semantics

```mermaid
classDiagram
    namespace Semantics {
        class ConstantAcceptingType
        class DeclaredType
        class DistinctNames
        class EnumeratorOfType
        class ExistingField
        class FreshKeys
        class InitializerIsEnumeratedValue
        class OrderedBounds
        class RuleIs
        class RuleTermsBelongToVariables
        class RuleVariableRoles
        class SemanticAnalyzer
    }

    SemanticAnalyzer <|.. ConstantAcceptingType
    SemanticAnalyzer <|.. DeclaredType
    SemanticAnalyzer <|.. EnumeratorOfType
    SemanticAnalyzer <|.. ExistingField
    SemanticAnalyzer <|.. InitializerIsEnumeratedValue
    SemanticAnalyzer <|.. RuleTermsBelongToVariables
    SemanticAnalyzer <|.. RuleVariableRoles
```

### Utils

```mermaid
classDiagram
    namespace Utils {
        class ArrayParsingContext
        class ConditionParsingContext
        class IdentifierResolver
        class MembershipFunctionShape
        class ParsedInitializer
        class PathInitializationInfo
    }
```

## Class Table

| Package                 | Class                          | Responsibility                                                                                                      | Pattern          |
|-------------------------|--------------------------------|---------------------------------------------------------------------------------------------------------------------|------------------|
| Parser                  | `Parser`                       | Bison-generated LALR(1) parser; drives syntax analysis and invokes semantic actions that publish symbols            | Generator        |
| Publishers              | `Publisher`                    | Interface declaring scope, publish, and keys; extends `LexemeInfoMutator`                                           | Interface        |
| Publishers              | `Declaration`                  | Abstract base holding a `LexemeInfoBuilder` and exposing fluent mutator setters                                     | Abstract base    |
| Publishers              | `Block`                        | Abstract composite grouping declarations and forwarding mutator and publish calls to each                           | Composite        |
| Publishers              | `DeclarationBlock`             | Groups IO and variable declarations such as `VAR_INPUT`, `VAR_OUTPUT`, and `VAR`                                    | Composite        |
| Publishers              | `StructureBlock`               | Groups structure field declarations and exposes initialization info per field                                       | Composite        |
| Publishers              | `FuzzyBlock`                   | Groups linguistic terms of a fuzzifier or defuzzifier                                                               | Composite        |
| Publishers              | `MultipleDeclaration`          | Publishes several identifiers sharing the same type and attributes                                                  | Composite        |
| Publishers              | `SingleDeclaration`            | Publishes a single identifier under the scope name key                                                              | Composite        |
| Publishers              | `FuzzyDeclaration`             | Publishes a fuzzifier or defuzzifier component with its term block and suffixed keys                                | Composite        |
| Publishers              | `StructureDeclaration`         | Publishes a structure declaration and delegates to its field block                                                  | Composite        |
| Publishers              | `EnumeratedTypeDeclaration`    | Publishes an enumerated type and registers its enum macros                                                          | Composite        |
| Publishers              | `AnnonymousEnumeratedVariable` | Publishes an anonymous enumerated variable and its enum literal macros                                              | Composite        |
| Publishers              | `AnnonymousEnumeratedField`    | Publishes an anonymous enumerated field and its enum literal macros                                                 | Composite        |
| Facades                 | `DimensionCalculator`          | Computes total array element count as product of dimension sizes                                                    | Utility Facade   |
| Facades                 | `RangesParser`                 | Splits alternating range tokens into inferior and superior limit lists                                              | Utility Facade   |
| Facades                 | `MacrosPublisher`              | Publishes enumerated macro literals under a scope prefix                                                            | Facade           |
| Facades                 | `IdentifierParser`             | Splits an identifier into scope and name using the hash separator                                                   | Utility Facade   |
| Facades                 | `MembershipFunctionClassifier` | Classifies membership function shape from point and degree lists                                                    | Utility Facade   |
| Facades                 | `RuleblockASTBuilder`          | Builds the rule block AST from a tree node using operator configuration                                             | Builder          |
| Facades                 | `SymbolTableCleaner`           | Removes symbol table entries whose use is unknown                                                                   | Utility Facade   |
| Initializations         | `Initialization`               | Interface for path-based lookup, value rendering, and copying                                                       | Composite        |
| Initializations         | `Factory`                      | Static utility creating default primitive initializations for `BOOL`, integer, `REAL`, `LREAL`, `STRING`, `WSTRING` | Factory          |
| Initializations (Leafs) | `LeafInitialization`           | Abstract base for atomic initializations; `find` resolves only the empty path                                       | Abstract base    |
| Initializations (Leafs) | `DefaultInitialization`        | Default literal initialization registered in the symbol table via `Director`                                        | Factory method   |
| Initializations (Leafs) | `VariableInitialization`       | Initialization referencing another variable by name                                                                 | Leaf             |
| Initializations (Leafs) | `EnumeratedInitialization`     | Initialization holding the selected enumerated literal                                                              | Leaf             |
| Initializations (Leafs) | `SubrangeInitialization`       | Lower bound initialization for a subrange type                                                                      | Leaf             |
| Initializations (Leafs) | `MacroInitialization`          | Enum literal macro; registers an `INT` literal in the symbol table                                                  | Leaf             |
| Initializations (Nodes) | `NodeInitialization`           | Abstract base for composite initializations supporting `put` and `find`                                             | Abstract base    |
| Initializations (Nodes) | `StructInitialization`         | Struct initialization with named fields and nested path access                                                      | Composite        |
| Initializations (Nodes) | `RepeatedInitialization`       | Array initialization over disjoint contiguous intervals                                                             | Composite        |
| Metadata                | `FunctionBlockMetadata`        | Symbol table entry of the function block; parameters are interface variable keys                                    | Metadata View    |
| Metadata                | `PrimitiveMetadata`            | Primitive type metadata with default initialization from `Factory`                                                  | Metadata View    |
| Metadata                | `ArrayMetadata`                | Array metadata with bounds and `RepeatedInitialization` default                                                     | Metadata View    |
| Metadata                | `StringMetadata`               | String metadata with length bounds and default initialization                                                       | Metadata View    |
| Metadata                | `EnumeratedMetadata`           | Enumerated type metadata with parameter values                                                                      | Metadata View    |
| Metadata                | `SubrangeMetadata`             | Subrange metadata with inferior and superior limits                                                                 | Metadata View    |
| Metadata                | `StructureMetadata`            | Structure metadata with field names and `StructInitialization`                                                      | Metadata View    |
| Metadata                | `MacroMetadata`                | Macro metadata registering an enum ordinal literal                                                                  | Metadata View    |
| Metadata                | `CustomMetadata`               | Custom type metadata copying the referenced type initial value                                                      | Metadata View    |
| Metadata                | `TermMetadata`                 | Linguistic term metadata with classified membership function shape                                                  | Metadata View    |
| Metadata                | `FuzzifierMetadata`            | Fuzzifier component metadata listing term names                                                                     | Metadata View    |
| Metadata                | `DefuzzifierMetadata`          | Defuzzifier component metadata with range, terms, and default value                                                 | Metadata View    |
| Metadata                | `PragmaMetadata`               | Pragma entry under function block scope and option name with value literal key                                      | Metadata View    |
| Tree                    | `ParserTreeNode`               | Tree node with label, symbol reference, and children for rule blocks                                                | Tree Composite   |
| Tree                    | `ParserLabel`                  | Enumeration of rule block tree labels                                                                               | Enum             |
| Utils                   | `ParsedIdentifier`             | Holds mangled complete name, scope, and base identifier                                                             | Value object     |
| Utils                   | `PathInitializationInfo`       | Pairs a field name with its initialization value                                                                    | Value object     |
| Utils                   | `ConditionParsingContext`      | Builds a condition tree from operands and operators during parsing                                                  | Context          |
| Utils                   | `ArrayParsingContext`          | Holds max array value and per-path initialization info                                                              | Context          |
| Utils                   | `MembershipFunctionShape`      | Recognized membership function subtype and defining x coordinates                                                   | Value object     |
| Repository              | `SymbolTable`                  | Map from symbol name to `LexemeInfo`; `put`, `putIfAbsent`, `get`, `size`                                           | Registry         |
| Repository              | `LexemeInfo`                   | Immutable DTO holding `type`, `subtype`, `customType`, `use`, `source`, `limits`, `parameters`, `initialValue`      | Value object     |
| Repository (Builders)   | `Director`                     | Predefined recipes for `LexemeInfo` literals, defaults, and metadata copies                                         | Director Builder |
| Repository (Builders)   | `LexemeInfoBuilder`            | Fluent builder implementing `LexemeInfoMutator` and `LexemeInfoView`                                                | Builder          |
| Repository (Builders)   | `LexemeInfoMutator`            | Fluent interface to set `LexemeInfo` semantic attributes                                                            | Fluent interface |
| Repository (Builders)   | `LexemeInfoView`               | Read-only view of `LexemeInfo` attributes                                                                           | View             |

## Sources by Subpackage

| Subpackage              | Directory                                                  |
|-------------------------|------------------------------------------------------------|
| Parser                  | `src/main/java/compiler/parser/`                           |
| Facades                 | `src/main/java/compiler/parser/facades/`                   |
| Initializations         | `src/main/java/compiler/parser/initializations/`           |
| Initializations (Leafs) | `src/main/java/compiler/parser/initializations/leafs/`     |
| Initializations (Nodes) | `src/main/java/compiler/parser/initializations/nodes/`     |
| Metadata                | `src/main/java/compiler/parser/metadata/`                  |
| Publishers              | `src/main/java/compiler/parser/publishers/`                |
| Publishers (Leafs)      | `src/main/java/compiler/parser/publishers/leafs/`          |
| Publishers (Multiple)   | `src/main/java/compiler/parser/publishers/leafs/multiple/` |
| Publishers (Single)     | `src/main/java/compiler/parser/publishers/leafs/single/`   |
| Publishers (Nodes)      | `src/main/java/compiler/parser/publishers/nodes/`          |
| Tree                    | `src/main/java/compiler/parser/tree/`                      |
| Utils                   | `src/main/java/compiler/parser/utils/`                     |
| Repository              | `src/main/java/compiler/repository/`                       |
| Repository (Builders)   | `src/main/java/compiler/repository/builders/`              |

## Architecture Overview

The parser follows a Publisher, Director, and Builder architecture. The Bison generated `Parser` reduces grammar rules and, in semantic actions, builds `Publisher` instances, configures them through `Director` recipes and `LexemeInfoBuilder`, then calls `publish` to write into `SymbolTable`. Mangling uses the hash separator inline in publisher implementations and `IdentifierParser`.

```
                 Parser.y semantic action
                        |
                        v
                 +-------------+
                 |   Director  |  makeWithMetadata / makeDefaultXxx recipes
                 +-------------+
                        |
                        v
                 +-------------+
                 | LexemeInfo  |  fluent build of semantic attributes
                 |   Builder   |
                 +-------------+
                        |
                        v (passed to)
                 +-------------+        publish()        +--------------+
                 |  Publisher  | ----------------------> | SymbolTable  |
                 | (Declaration|        keys()           | (LexemeInfo) |
                 |  / Block    )                          +--------------+
                 +-------------+
                        |
                        v (inline mangling scope#name)
                 SymbolTable keys e.g. MAIN#X, MAIN#Y
```

## Key Components

### LexemeInfoMutator

`LexemeInfoMutator` is the fluent interface for setting semantic attributes on a lexeme: `type`, `subtype`, `customType`, `source`, `use`, `inferiorLimits`, `superiorLimits`, `parameters`, `initialValue`. Every setter returns the mutator for chaining. `Publisher` extends this interface, so publishers can be configured with the same fluent API before publishing.

### LexemeInfoBuilder

`LexemeInfoBuilder` implements both `LexemeInfoMutator` and `LexemeInfoView`. It holds the mutable attributes and `build` produces an immutable `LexemeInfo`. Used by `Declaration` and directly in semantic actions for linguistic terms.

### Director

`Director` is a static utility providing predefined recipes:

| Recipe                  | Effect                                                                 |
|-------------------------|------------------------------------------------------------------------|
| makeWithMetadata        | Copies all attributes from a LexemeInfoView into a LexemeInfoMutator   |
| makeLiteral             | Sets type SIMPLE, use LITERAL, source NONE                             |
| makeIntegerZeroConstant | Returns 0; subtype INT, initialValue 0                                 |
| makeBooleanTrueConstant | Returns TRUE; subtype BOOL, initialValue true                          |
| makeDefaultInteger      | Delegates to makeIntegerZeroConstant; returns 0                        |
| makeDefaultReal         | Returns 0.0; subtype REAL, initialValue 0.0                            |
| makeDefaultBoolean      | Returns FALSE; subtype BOOL, initialValue false                        |
| makeDefaultString       | Returns the empty STRING literal; subtype STRING, initialValue empty   |
| makeDefaultWString      | Returns the empty WSTRING literal; subtype WSTRING, initialValue empty |

These recipes guarantee consistent literal and default registration across semantic actions.

### Publisher Hierarchy

`Publisher` is the interface that declares `scope`, `keys`, and `publish`. It extends `LexemeInfoMutator`. Implementations live under `leafs` for declarations and `nodes` for blocks.

```
Publisher (interface)
├── leafs.Declaration (abstract)  -- holds LexemeInfoBuilder and declarationScope
│   ├── multiple.MultipleDeclaration  -- many identifiers, same attributes
│   │   └── AnnonymousEnumeratedVariable -- anonymous enum variable + macros
│   └── single.SingleDeclaration    -- one identifier, key scope#name
│       ├── FuzzyDeclaration  -- fuzzifier/defuzzifier + terms (@fuzzifier/@defuzzifier suffix)
│       ├── StructureDeclaration  -- struct + field block
│       ├── EnumeratedTypeDeclaration -- enum + macro registration
│       └── AnnonymousEnumeratedField -- anonymous enum field + macros
└── nodes.Block (abstract, generic over declaration type)  -- groups declarations
    ├── DeclarationBlock  -- IO/variable declarations
    ├── StructureBlock    -- struct fields + init info
    └── FuzzyBlock        -- linguistic terms
```

`Block` forwards `scope`, `type`, `subtype`, `customType`, `source`, `use`, `inferiorLimits`, `superiorLimits`, `parameters`, and `initialValue` to every child declaration before publishing. Keys are mangled inline: scoped variables use `FB#varName`, types use type names. Example: `x, y : INT` in block `MAIN` publishes as `MAIN#X`, `MAIN#Y`.

### Factory and Initialization Hierarchy

`initializations.Factory.createPrimitiveInitialization(SymbolTable, Subtype)` returns a `DefaultInitialization` and supports BOOL, LREAL, REAL, STRING, WSTRING, and all integer subtypes SINT through ULINT; it throws `IllegalArgumentException` otherwise.

```
Initialization (interface: find, variableValue, copy)
├── leafs.LeafInitialization (abstract; find only empty path)
│   ├── DefaultInitialization   -- BOOL / INT / REAL / STRING / WSTRING default
│   ├── VariableInitialization  -- reference to another variable
│   ├── EnumeratedInitialization -- selected enum literal
│   ├── SubrangeInitialization  -- lower bound of subrange
│   └── MacroInitialization     -- enum ordinal, registered as INT literal
└── nodes.NodeInitialization (abstract; put / find over paths)
    ├── StructInitialization    -- named fields, nested # paths
    └── RepeatedInitialization  -- array over disjoint intervals
```

Path syntax uses `#` as separator, for example `RGB#R` or `2#X`.

## Initializations Hierarchy and Usage

```mermaid
classDiagram
    class Initialization {
        <<interface>>
        +find(String) Optional~Initialization~
        +variableValue() String
        +copy() Initialization
    }
    class LeafInitialization {
        <<abstract>>
        +find(String) Optional~Initialization~
        +copy() Initialization
    }
    class DefaultInitialization {
        +bool(SymbolTable) DefaultInitialization
        +real(SymbolTable) DefaultInitialization
        +integer(SymbolTable) DefaultInitialization
        +string(SymbolTable) DefaultInitialization
        +wstring(SymbolTable) DefaultInitialization
        +variableValue() String
    }
    class VariableInitialization {
        +VariableInitialization(String)
        +variableValue() String
    }
    class EnumeratedInitialization {
        +EnumeratedInitialization(List~String~)
        +variableValue() String
    }
    class SubrangeInitialization {
        +SubrangeInitialization(String, String)
        +variableValue() String
    }
    class MacroInitialization {
        +MacroInitialization(SymbolTable, Integer)
        +variableValue() String
    }
    class NodeInitialization {
        <<abstract>>
        +put(String, Initialization) Initialization
        +find(String) Optional~Initialization~
    }
    class StructInitialization {
        +put(String, Initialization) Initialization
        +find(String) Optional~Initialization~
        +variableValue() String
    }
    class RepeatedInitialization {
        +put(String, Initialization) Initialization
        +find(String) Optional~Initialization~
        +variableValue() String
    }
    Initialization <|-- LeafInitialization
    Initialization <|-- NodeInitialization
    LeafInitialization <|-- DefaultInitialization
    LeafInitialization <|-- VariableInitialization
    LeafInitialization <|-- EnumeratedInitialization
    LeafInitialization <|-- SubrangeInitialization
    LeafInitialization <|-- MacroInitialization
    NodeInitialization <|-- StructInitialization
    NodeInitialization <|-- RepeatedInitialization
```

### Default Value Table

| Initialization class            | Initial value                                     | Supported types/subtypes                                         | SymbolTable integration                                                                                    |
|---------------------------------|---------------------------------------------------|------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------|
| `DefaultInitialization.bool`    | `FALSE`                                           | `BOOL`                                                           | Registers the default literal via `putIfAbsent`, using `Director.makeDefaultBoolean`                       |
| `DefaultInitialization.integer` | `0`                                               | `SINT`, `INT`, `DINT`, `LINT`, `USINT`, `UINT`, `UDINT`, `ULINT` | Registers the default literal via `putIfAbsent`, using `Director.makeDefaultInteger`                       |
| `DefaultInitialization.real`    | `0.0`                                             | `REAL`, `LREAL`                                                  | Registers the default literal via `putIfAbsent`, using `Director.makeDefaultReal`                          |
| `DefaultInitialization.string`  | `''`                                              | `STRING`                                                         | Registers the default literal via `putIfAbsent`, using `Director.makeDefaultString`                        |
| `DefaultInitialization.wstring` | `""`                                              | `WSTRING`                                                        | Registers the default literal via `putIfAbsent`, using `Director.makeDefaultWString`                       |
| `VariableInitialization`        | Explicit literal or identifier                    | Depends on the declared type                                     | Stored in `LexemeInfo.initialValue`, referencing an explicit value                                         |
| `EnumeratedInitialization`      | First enumeration value                           | `ENUMERATE` (`INT` subtype)                                      | Stored in `LexemeInfo.initialValue`; enumeration values are published separately through `MacrosPublisher` |
| `SubrangeInitialization`        | Lower bound                                       | `SUBRANGE` (declared subtype)                                    | Stored in `LexemeInfo.initialValue`, referencing the lower bound                                           |
| `MacroInitialization`           | Enumeration ordinal                               | `MACRO` use (`NONE` subtype); ordinal literal uses `INT`         | Registers the ordinal literal via `putIfAbsent` and is stored in the macro's `LexemeInfo.initialValue`     |
| `StructInitialization`          | Field-to-initialization mapping                   | `STRUCT`                                                         | Stored in `LexemeInfo.initialValue` as a composite initialization containing field initializations         |
| `RepeatedInitialization`        | List of intervals with associated initializations | `ARRAY` (element subtype)                                        | Stored in `LexemeInfo.initialValue` as a composite initialization containing array element initializations |

All initialization objects associated with published declarations are
stored in the `SymbolTable` through `LexemeInfo.initialValue`, either
directly or as part of a composite initialization.

`DefaultInitialization` and `MacroInitialization` additionally register
literal entries through `SymbolTable.putIfAbsent()`, preventing duplicate
literal entries.

Declarations are published through `SymbolTable.put()` by the corresponding
publishers. Composite initializations do not require independent entries
for their complete textual representations.

## Lexer Parser SymbolTable Flow

```mermaid
sequenceDiagram
    participant Lexer
    participant Parser as parser.Parser
    participant Publisher as parser.publishers.Publisher
    participant Director as utils.builders.Director
    participant Builder as utils.builders.LexemeInfoBuilder
    participant ST as utils.SymbolTable

    Lexer->>Parser: yylex() returns token + lval
    Parser->>Director: makeWithMetadata / makeDefaultXxx
    Director->>Builder: configure attributes
    Parser->>Publisher: new Declaration / MultipleDeclaration / SingleDeclaration
    Publisher->>Builder: type/subtype/source/use/initialValue
    Publisher->>ST: put(scope#identifier, builder.build())
    ST-->>Publisher: previous LexemeInfo or null
    Publisher-->>Parser: keys() list of published names
    Parser-->>Lexer: continue reduction
```

## Publisher to SymbolTable Sequence

```mermaid
sequenceDiagram
    participant Parser as parser.Parser
    participant Publisher as parser.publishers.*
    participant Director as utils.builders.Director
    participant Metadata as Metadata View
    participant Builder as utils.builders.LexemeInfoBuilder
    participant ST as utils.SymbolTable
    participant MacroPub as parser.facades.MacrosPublisher
    participant Factory as parser.initializations.Factory

    Parser->>Publisher: new SingleDeclaration / MultipleDeclaration / DeclarationBlock
    Parser->>Director: makeWithMetadata(publisher, metadata)
    Director->>Metadata: read type, subtype, use, source, limits, parameters, initialValue
    Director->>Builder: copy attributes into LexemeInfoBuilder
    Parser->>Publisher: identifier(name) or identifiers(list)
    Parser->>Publisher: scope(programName)
    Publisher->>Builder: build()
    Publisher->>ST: put(scope#identifier, LexemeInfo)
    ST-->>Publisher: previous LexemeInfo or null
    Publisher-->>Parser: keys()

    opt Array or STRING metadata
        Metadata->>Factory: createPrimitiveInitialization(symbolTable, subtype)
        Factory-->>Metadata: DefaultInitialization
    end

    opt Enumeration declaration
        Publisher->>MacroPub: publish(symbolTable, macroNames, prefix)
        MacroPub->>Director: makeWithMetadata(builder, new MacroMetadata(...))
        MacroPub->>ST: put(prefix + macroName, LexemeInfo)
    end
```

## Symbol Table Population from the Parser

```mermaid
classDiagram
    class SymbolTable {
        +put(String, LexemeInfo) LexemeInfo
        +putIfAbsent(String, LexemeInfo) LexemeInfo
        +get(String) LexemeInfo
        +size() int
    }
    class LexemeInfo {
        type Type
        subtype Subtype
        customType String
        use Use
        source Source
        inferiorLimits List~String~
        superiorLimits List~String~
        parameters List~String~
        initialValue Object
    }
    class Publisher {
        <<interface>>
        +publish() void
        +keys() List~String~
    }
    SymbolTable "1" <-- "many" Publisher : writes to
    Director ..> LexemeInfo : builds

    note "right of SymbolTable: Keys are mangled: FB#varName for scoped variables, TypeName for types"
```

### Population Table

| Symbol kind           | Published key form       | Metadata class        | Example key            |
|-----------------------|--------------------------|-----------------------|------------------------|
| Function block        | function block name      | FunctionBlockMetadata | MAIN                   |
| IO variable           | scope#identifier         | via Declaration       | MAIN#X                 |
| Fuzzifier component   | programName#termName     | FuzzifierMetadata     | MAIN#TEMP              |
| Defuzzifier component | programName#termName     | DefuzzifierMetadata   | MAIN#OUTPUT            |
| Linguistic term       | identifier               | TermMetadata          | TEMP                   |
| Enumerated macro      | enumeratedName#macroName | via MacrosPublisher   | COLOR#RED              |
| Structure field       | structureName#fieldName  | StructureMetadata     | STRUCT#R               |
| Array element         | arrayName\[index]        | ArrayMetadata         | ARR\[0]                |
| Pragma                | <fb>@option#NAME         | PragmaMetadata        | MAIN\@option#BIT_WIDTH |
| Default literal       | literal spelling         | DefaultInitialization | 0, FALSE, 0.0          |

## Charts

Chart: `assets/parser_grammar_stats.png` — Bison grammar statistics: declared tokens, non-terminals, and initialization types, counted from `src/main/java/compiler/parser/Parser.y` and `src/main/java/compiler/parser/Parser.java`.

Chart: `assets/loc_per_module.png` — non-comment lines of code per module, counted from `src/main/java/compiler`; module values come from the canonical snapshot `doc/stats_general.json`.

Chart: `assets/cyclomatic_complexity.png` — average cyclomatic complexity per package; no source-backed cyclomatic complexity metric is available, so the value is reported as unavailable.

Chart: `assets/test_coverage.png` — line coverage per package from the JaCoCo report at `target/site/jacoco/jacoco.xml`; the parser coverage value is unavailable because the report is absent.

## Supported Grammar Summary

### Grammar Metrics

| Metric               | Value           | Source                                                           |
|----------------------|-----------------|------------------------------------------------------------------|
| Declared tokens      | 82              | src/main/java/compiler/parser/Parser.y %token declarations       |
| Non-terminals        | 141             | src/main/java/parser/Parser.java SymbolKind S_YYACCEPT and above |
| Initialization types | 7               | concrete parser.initializations leafs and nodes classes          |
| Parser generator     | GNU Bison 3.8.2 | src/main/java/compiler/parser/Parser.java bisonVersion                    |

### Main IEC 61131-7 Blocks

| Block                 | Tokens                                   | Purpose                                   |
|-----------------------|------------------------------------------|-------------------------------------------|
| Function block        | FUNCTION_BLOCK ... END_FUNCTION_BLOCK    | Top-level program unit with name and body |
| Fuzzify               | FUZZIFY ... END_FUZZIFY                  | Linguistic fuzzifier component            |
| Defuzzify             | DEFUZZIFY ... END_DEFUZZIFY              | Linguistic defuzzifier component          |
| Rule block            | RULEBLOCK ... END_RULEBLOCK              | Fuzzy rule with operators and activation  |
| Option                | OPTION ... END_OPTION                    | Manufacturer-specific pragmas             |
| Variable declarations | VAR / VAR_INPUT / VAR_OUTPUT ... END_VAR | Declared variables with scope             |

### Fuzzify / Defuzzify

Fuzzify blocks declare linguistic terms (`TERM name := value;` or membership functions) and are published as components with source FUZZIFY. Defuzzify blocks add an optional `RANGE ( lo .. hi );`, a default value, and a defuzzification method (COG, COGS, COA, LM, RM) and are published with source DEFUZZIFY. Both register term names as parameters.

### Rule Block

A rule block declares OR/AND operators, an activation method, an accumulation method, and rules (`IF condition WITH body`). The parser builds a tree node through `ConditionParsingContext` and converts it to a rule block AST using `RuleblockASTBuilder` with an operator configuration list.

### Variable Declarations Annex B

Variables are declared under `VAR`, `VAR_INPUT`, or `VAR_OUTPUT` with optional retain and initialization lists. Each `DeclarationBlock` is configured with source, use, and declaration scope, then published. Keys use the hash separator.

### Data Types

Elementary types: BOOL, SINT/INT/DINT/LINT, USINT/UINT/UDINT/ULINT, REAL/LREAL, STRING, WSTRING, TIME, DATE, DATE_AND_TIME, TIME_OF_DAY, BYTE/WORD/DWORD/LWORD, plus bit-string and date types. User-defined types: enumerated, subrange, array, structure.

### Initializations

Initialization grammar covers simple spec, boolean spec, custom spec, enumerated spec, array spec, structure spec, string spec, and standard function block spec.

### Data Type Declaration

`TYPE ... END_TYPE` encloses type declarations such as structure, enumerated, subrange, array, and string.

## Key Semantic Actions

Excerpt from `src/main/java/compiler/parser/Parser.y` (reflected in generated `src/main/java/compiler/parser/Parser.java`):

| Grammar rule                               | Semantic action                                                                                                                                                                                                                                             | Effect                                                                                      |
|--------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| program                                    | SymbolTableCleaner.clean(symbolTable)                                                                                                                                                                                                                       | Removes symbol table entries whose use is unknown                                           |
| function_block_declaration                 | SingleDeclaration functionBlock = new SingleDeclaration(symbolTable); Director.makeWithMetadata(functionBlock, new FunctionBlockMetadata(list)); functionBlock.identifier(programName).publish(); ast = new AbstractSyntaxTree(programName, ruleBlockNodes) | Publishes the function block under its name with interface variable keys and builds the AST |
| fb_io_var_declarations                     | DeclarationBlock.source(Source).use(Use.VARIABLE).scope(programName).publish(); yyval = keys()                                                                                                                                                              | Publishes IO variables under programName#identifier and returns keys                        |
| io_var_decl: VAR_INPUT                     | yyval = Source.IN                                                                                                                                                                                                                                           | Sets input source direction                                                                 |
| io_var_decl: VAR_OUTPUT                    | yyval = Source.OUT                                                                                                                                                                                                                                          | Sets output source direction                                                                |
| fuzzify_block                              | Director.makeWithMetadata(fuzzifierDeclaration, new FuzzifierMetadata(fuzzyBlock)); fuzzifierDeclaration.identifier(...).scope(programName).publish()                                                                                                       | Publishes fuzzifier component scoped to the function block                                  |
| defuzzify_block                            | Director.makeWithMetadata(defuzzifierDeclaration, new DefuzzifierMetadata(range, fuzzyBlock, subtype, default)); defuzzifierDeclaration.identifier(...).scope(programName).publish()                                                                        | Publishes defuzzifier component with range, terms, default                                  |
| linguistic_term                            | yyval = new SingleDeclaration(this.symbolTable, builder).identifier(name);                                                                                                                                                                                  | Declares a linguistic term as a single declaration                                          |
| linguistic_term_value: IDENTIFIER          | Director.makeWithMetadata(customTermBuilder, new CustomMetadata(this.symbolTable, ref));                                                                                                                                                                    | Resolves a custom term reference                                                            |
| linguistic_term_value: membership_function | Director.makeWithMetadata(termBuilder, new TermMetadata(points));                                                                                                                                                                                           | Classifies membership function shape via MembershipFunctionClassifier                       |
| defuzz_method: COG                         | yyval = Subtype.COG                                                                                                                                                                                                                                         | Maps method token to Subtype                                                                |
| default_val: numeric_constant              | yyval = new VariableInitialization(value);                                                                                                                                                                                                                  | Wraps a default value literal                                                               |
| rule_block                                 | yyval = RuleblockASTBuilder.build(componentNode, configuration);                                                                                                                                                                                            | Builds the rule block AST from the tree                                                     |

## Facade Utilities

### DimensionCalculator

Source: `src/main/java/compiler/parser/facades/DimensionCalculator.java`.

```java
public static int calculate(List<String> inferiorLimits, List<String> superiorLimits) {
    int dimension = 1;
    for (int i = 0; i < inferiorLimits.size(); i++) {
        int ilimit = Integer.parseInt(inferiorLimits.get(i));
        int slimit = Integer.parseInt(superiorLimits.get(i));
        dimension *= (slimit + 1 - ilimit);
    }
    return dimension;
}
```

Computes the total number of array elements as the product of all dimension sizes.

### RangesParser

Source: `src/main/java/compiler/parser/facades/RangesParser.java`.

```java
public static void parse(final List<String> ranges, final List<String> inferiorLimits,
        final List<String> superiorLimits) {
    boolean toInferior = true;
    for (String rangeLimit : ranges) {
        if (toInferior) {
            inferiorLimits.add(rangeLimit);
        } else {
            superiorLimits.add(rangeLimit);
        }
        toInferior = !toInferior;
    }
}
```

Splits alternating range limit tokens into inferior and superior limit lists.

### MacrosPublisher

Source: `src/main/java/compiler/parser/facades/MacrosPublisher.java`.

```java
public static void publish(final SymbolTable symbolTable, final List<String> macroNames, final String prefix) {
    LexemeInfoBuilder macroBuilder = new LexemeInfoBuilder();
    for (int i = 0; i < macroNames.size(); i++) {
        String macroName = macroNames.get(i);
        Director.makeWithMetadata(macroBuilder, new MacroMetadata(symbolTable, i));
        symbolTable.put(prefix + macroName, macroBuilder.build());
    }
}
```

Publishes enumerated macro literals under a scope prefix.

### IdentifierParser

Source: `src/main/java/compiler/parser/facades/IdentifierParser.java`.

```java
public static ParsedIdentifier parse(final String identifier, final String possibleScope) {
    int octothorpeIdx = identifier.indexOf('#');
    if (-1 == octothorpeIdx) {
        if (possibleScope != null && !possibleScope.isEmpty()) {
            return new ParsedIdentifier(possibleScope + '#' + identifier, possibleScope, identifier);
        }
        return new ParsedIdentifier(identifier, "", identifier);
    }
    String name = identifier.substring(octothorpeIdx + 1);
    String scope = identifier.substring(0, octothorpeIdx);
    return new ParsedIdentifier(identifier, scope, name);
}
```

Splits a possibly mangled identifier into complete name, scope, and base name.

### MembershipFunctionClassifier

Source: `src/main/java/compiler/parser/facades/MembershipFunctionClassifier.java`.

Classifies a membership function shape from x coordinates and degrees. It returns VARIABLE when an x coordinate is a variable, SINGLETON for one point with degree 1, and COMPLEX for empty lists, mismatched sizes, non-ascending x values, or degrees other than 0 and 1. Redundant points on a flat segment or flat extension are removed before classification: the remaining pattern 1,0 or 0,1 is LINEAR, 0,1,0 is TRIANGLE, 0,1,1,0 is TRAPEZOID, and any other pattern is COMPLEX.

### RuleblockASTBuilder

Source: `src/main/java/compiler/parser/facades/RuleblockASTBuilder.java`.

```java
public static RuleBlockNode build(final ParserTreeNode ruleblockTree, final List<Operator> configuration) {
    if (configuration.size() != 4) {
        throw new IllegalArgumentException("ASTBuilder: missing configuration parameters.");
    }
    AbstractAstNode ruleblockAST = getASTWithTreeTraversal(ruleblockTree, configuration);
    if (!(ruleblockAST instanceof RuleBlockNode)) {
        throw new IllegalArgumentException("ASTBuilder: invalid ruleblock tree.");
    }
    return (RuleBlockNode) ruleblockAST;
}
```

Builds the rule block AST from a `ParserTreeNode` using operator configuration (OR, AND, activation, accumulation).

## Differences from Previous Architecture

| Aspect                 | Previous (removed)          | Current                                                                |
|------------------------|-----------------------------|------------------------------------------------------------------------|
| Declaration context    | ContextHandler              | Publisher implementations such as Declaration, Block, DeclarationBlock |
| Parsing context        | ParsingContext              | ConditionParsingContext, ArrayParsingContext, PathInitializationInfo   |
| Name mangling          | NameMangler class           | Inline scope#name in Publisher implementations and IdentifierParser    |
| Symbol-table writes    | Direct ContextHandler calls | Publisher publish methods writing LexemeInfo via SymbolTable put       |
| Default values         | Scattered literal handling  | Director recipes and Factory createPrimitiveInitialization             |
| Legacy metadata holder | Prior DTO design            | Excluded; LexemeInfo is the current DTO                                |

## How to Test

| Test class                       | Directory                                                                 | Coverage                                    |
|----------------------------------|---------------------------------------------------------------------------|---------------------------------------------|
| ParserTest                       | src/test/java/unit/parser/ParserTest.java                                 | Parser grammar and semantic actions         |
| StructInitializationTest         | src/test/java/unit/parser/initializations/StructInitializationTest.java   | Struct initialization paths                 |
| RepeatedInitializationTest       | src/test/java/unit/parser/initializations/RepeatedInitializationTest.java | Repeated and array initialization intervals |
| MembershipFunctionClassifierTest | src/test/java/unit/parser/facades/MembershipFunctionClassifierTest.java   | Membership function shape classification    |

Integration tests live in `src/test/java/integration/lexer/parser/`:

| Test class               | Directory                                                                        | Coverage                               |
|--------------------------|----------------------------------------------------------------------------------|----------------------------------------|
| PrimitiveIT              | src/test/java/integration/lexer/parser/symboltable/PrimitiveIT.java              | Primitive type symbol table population |
| ArrayIT                  | src/test/java/integration/lexer/parser/symboltable/ArrayIT.java                  | Array symbol table population          |
| StructIT                 | src/test/java/integration/lexer/parser/symboltable/StructIT.java                 | Structure symbol table population      |
| EnumerateIT              | src/test/java/integration/lexer/parser/symboltable/EnumerateIT.java              | Enumerated type population             |
| FuzzifierIT              | src/test/java/integration/lexer/parser/symboltable/FuzzifierIT.java              | Fuzzify block population               |
| DefuzzifierIT            | src/test/java/integration/lexer/parser/symboltable/DefuzzifierIT.java            | Defuzzify block population             |
| FunctionBlockInterfaceIT | src/test/java/integration/lexer/parser/symboltable/FunctionBlockInterfaceIT.java | Function block interface keys          |
| OptionIT                 | src/test/java/integration/lexer/parser/symboltable/OptionIT.java                 | Option pragma publication              |
| DeclarationErrorsIT      | src/test/java/integration/lexer/parser/symboltable/DeclarationErrorsIT.java      | Declaration error cases                |
| RuleBlockIT              | src/test/java/integration/lexer/parser/ast/RuleBlockIT.java                      | Rule block AST                         |

Run the module tests with Maven:

```
mvn test -Dtest=ParserTest,StructInitializationTest,RepeatedInitializationTest,MembershipFunctionClassifierTest
mvn verify -Dit.test=*IT
```

## File Tree

```
src/main/java/compiler/parser/
├── Parser.java
├── Parser.y
├── package-info.java
├── facades/
│   ├── DimensionCalculator.java
│   ├── IdentifierParser.java
│   ├── MacrosPublisher.java
│   ├── MembershipFunctionClassifier.java
│   ├── RangesParser.java
│   ├── RuleblockASTBuilder.java
│   └── SymbolTableCleaner.java
├── initializations/
│   ├── Factory.java
│   ├── Initialization.java
│   ├── leafs/
│   │   ├── DefaultInitialization.java
│   │   ├── EnumeratedInitialization.java
│   │   ├── LeafInitialization.java
│   │   ├── MacroInitialization.java
│   │   ├── SubrangeInitialization.java
│   │   └── VariableInitialization.java
│   └── nodes/
│       ├── NodeInitialization.java
│       ├── RepeatedInitialization.java
│       └── StructInitialization.java
├── metadata/
│   ├── ArrayMetadata.java
│   ├── CustomMetadata.java
│   ├── DefuzzifierMetadata.java
│   ├── EnumeratedMetadata.java
│   ├── FunctionBlockMetadata.java
│   ├── FuzzifierMetadata.java
│   ├── MacroMetadata.java
│   ├── PragmaMetadata.java
│   ├── PrimitiveMetadata.java
│   ├── StringMetadata.java
│   ├── StructureMetadata.java
│   ├── SubrangeMetadata.java
│   └── TermMetadata.java
├── publishers/
│   ├── Publisher.java
│   ├── leafs/
│   │   ├── Declaration.java
│   │   ├── multiple/
│   │   │   ├── AnnonymousEnumeratedVariable.java
│   │   │   └── MultipleDeclaration.java
│   │   └── single/
│   │       ├── AnnonymousEnumeratedField.java
│   │       ├── EnumeratedTypeDeclaration.java
│   │       ├── FuzzyDeclaration.java
│   │       ├── SingleDeclaration.java
│   │       └── StructureDeclaration.java
│   └── nodes/
│       ├── Block.java
│       ├── DeclarationBlock.java
│       ├── FuzzyBlock.java
│       └── StructureBlock.java
├── tree/
│   ├── ParserLabel.java
│   └── ParserTreeNode.java
└── utils/
    ├── ArrayParsingContext.java
    ├── ConditionParsingContext.java
    ├── MembershipFunctionShape.java
    ├── ParsedIdentifier.java
    └── PathInitializationInfo.java
```