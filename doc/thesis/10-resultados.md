# Resultados: cobertura del estándar

## Subconjunto soportado

A partir de la gramática (`Parser.y`) y el lexer (`Lexer.flex`), el compilador reconoce:

* Los cuatro tipos derivados de IEC 61131-3 Anexo B: enumerado, subrango, arreglo y estructura, incluyendo estructuras anidadas y arreglos multidimensionales de estructuras con inicializadores parciales y factores de repetición (`N(valor)`).
* Entre los subtipos elementales listados en `Subtype.java` se encuentran booleano, enteros con/sin signo (8/16/32/64 bits), reales (32/64 bits), temporales (`TIME`, `DATE`, `TIME_OF_DAY`, `DATE_AND_TIME`), cadenas de bits (`BYTE`/`WORD`/`DWORD`/`LWORD`) y cadenas de caracteres (`STRING`/`WSTRING`).
* Bloques `FUZZIFY`/`DEFUZZIFY` (términos lingüísticos como *singleton* o lista de puntos, métodos de defuzzificación `COG`/`COGS`/`COA`/`LM`/`RM`) y `RULEBLOCK` (operadores `AND`/`OR`/`ACT`/`ACCU`, condiciones con `IS`/`NOT`, conclusiones múltiples con peso opcional `WITH`), a nivel sintáctico.
* Bloques `OPTION` con pragmas.

## Resultados cuantitativos

El gráfico permite comparar la cantidad de código de producción con el de pruebas. La cobertura responde a otra pregunta: qué líneas se ejecutaron durante la medición. Por eso su lectura depende de la disponibilidad del informe de JaCoCo.

[Inventario de fuentes Java y cobertura de líneas cuando está disponible](../../output/charts/general_statistics.png)

El gráfico se genera a partir de las fuentes de producción y de pruebas. Las líneas no vacías y no exclusivamente de comentario son un indicador descriptivo, no una medida de calidad. La cobertura de líneas requiere el XML de JaCoCo; su existencia no demuestra que las pruebas se hayan ejecutado recientemente. La complejidad, el acoplamiento y otras métricas requieren extractores validados antes de publicar valores. No se presentan estimaciones anteriores como resultados vigentes.

## Extensibilidad hacia IEC 61131-3

La siguiente tabla plantea posibles extensiones y las partes del compilador que sería necesario revisar. Su viabilidad debe evaluarse con implementaciones y pruebas específicas.

| Extensión                        | Cómo se logra                                                                                              |
|----------------------------------|------------------------------------------------------------------------------------------------------------|
| **ST (Structured Text)**         | Extender gramática `Parser.y` con expresiones ST; reutilizar `SymbolTable`, `LexemeInfo`, `Initialization` |
| **LD/FBD/SFC/IL**                | Nuevos parsers generados (Bison/Flex) compartiendo `SymbolTable`, `LexemeInfo`, `DiagnosticsHandler`       |
| **Nuevo tipo IEC**               | Añadir `Subtype` + caso en `Factory` + reglas gramaticales                                                 |
| **Nueva familia numérica**       | Subclase `NumbersAnalyzer`/`BaseNumbersAnalyzer` + registrar en `LexicalAnalyzers`                         |
| **Nuevo tipo de inicialización** | Subclase `Initialization` + registrar en `Factory`                                                         |
| **Nueva categoría léxica**       | Cadena `Transformer` en `LexicalPreprocessors` + `SemanticAnalyzer` en `LexicalAnalyzers`                  |
| **Nueva regla gramatical**       | Reglas en `Parser.y` + acciones semánticas usando `Publisher`/`LexemeInfoBuilder`                          |
| **Nuevo diagnóstico**            | Subclase `Error`/`Warning` + registrar en `DiagnosticsHandler`                                             |

## Trabajo pendiente — marcado explícitamente en el código

El propio código fuente documenta, vía comentarios `// TODO:`, las verificaciones semánticas que quedan fuera del alcance de esta versión:

* Control de errores sobre enumerados literales inexistentes (`initialized_custom_with_identifier`, `initialized_enumerated`)
* Chequeo semántico de rangos de subrango (`range`)
* Conversión de constantes con prefijo de tipo (`numeric_constant`)
* Verificación de compatibilidad de tipo entre un prefijo temporal y su literal (`time_constant`)

Estas quedan propuestas como trabajo futuro en el Capítulo 11.
