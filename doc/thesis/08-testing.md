# Testing y validación

## Estrategia de pruebas

Las pruebas permiten evaluar el comportamiento del compilador en distintos niveles de abstracción. Una prueba unitaria aísla una transformación o una operación de un componente; una prueba de integración observa el efecto de combinar el análisis léxico, sintáctico y semántico sobre una entrada FCL. Las pruebas de sistema ejercitan el flujo de compilación y los artefactos resultantes. La separación facilita localizar regresiones sin confundir la aceptación de un componente con la aceptación del compilador completo.

El proyecto utiliza Maven como sistema de construcción. El archivo `pom.xml` configura Surefire para las pruebas unitarias (`*Test.java`) y Failsafe para las pruebas de integración y sistema (`*IT.java`). No se requiere un wrapper del proyecto.

## Pruebas unitarias

La organización de las pruebas bajo `src/test/java/unit/` permite seleccionar componentes sin ejecutar toda la suite. Algunos ejemplos presentes en el árbol de fuentes son:

| Componente       | Archivos representativos                                                      |
|------------------|-------------------------------------------------------------------------------|
| Lexer            | `LexerTokenizationTest`, `LexerSymbolTableTest`, `LexerDiagnosticHandlerTest` |
| Parser           | `ParserTest`, `SemanticAnalyzerTest`                                          |
| Inicializaciones | `RepeatedInitializationTest`, `StructInitializationTest`                      |
| AST              | `RuleBlockTreeTest`, `OperatorFactoryTest`                                    |
| Generación       | `CodeGeneratorTest`, `IntegerDomainResolverTest`                              |
| Repositorio      | `SymbolTableTest`                                                             |

Esta clasificación identifica qué componente es objeto de prueba; no equivale a una medición de cobertura ni demuestra que todas sus condiciones de error estén comprobadas.

```bash
mvn test
mvn test -Dtest=LexerTokenizationTest,LexerSymbolTableTest
mvn test -Dtest=ParserTest,SemanticAnalyzerTest
mvn test -Dtest=RepeatedInitializationTest,StructInitializationTest
```

## Pruebas de integración

En `src/test/java/integration/lexer/parser/`, las pruebas de tabla de símbolos (`ArrayIT`, `EnumerateIT`, `StructIT`, `SubrangeIT`, `PrimitiveIT`) reúnen el lexer y el parser alrededor de ejemplos FCL. También existen pruebas dedicadas al AST (`RuleBlockIT`), a las reglas semánticas (`RuleSemanticsIT`) y a la construcción del modelo (`ControllerLowerIT`). Al ejecutar `verify`, Failsafe realiza las pruebas de integración y comprueba su resultado en la fase correspondiente; el selector `it.test` permite elegir casos concretos.

```bash
mvn verify -Dit.test=ArrayIT,EnumerateIT,StructIT,SubrangeIT,PrimitiveIT
mvn verify -Dit.test=RuleBlockIT,RuleSemanticsIT,ControllerLowerIT
```

## Pruebas de sistema y simulación

El árbol `src/test/java/system/` contiene `ApplicationIT`, `CompilerGoldenMasterIT` y `ControllerSimulationIT`. Esta última construye el `ControllerModel` a partir de un programa FCL y compara el comportamiento de `ReferenceSimulator` y `QuantizedSimulator`. En particular, comprueba salidas definidas en casos concretos, el caso sin regla activa y un límite de error sobre las entradas del controlador de péndulo. Se trata de una validación en Java del modelo, no de una medición de síntesis o ejecución física en FPGA.

```bash
mvn verify -Dit.test=ApplicationIT,CompilerGoldenMasterIT,ControllerSimulationIT
```

## Cobertura y análisis estático

JaCoCo instrumenta las pruebas y genera el informe en la fase `test` configurada en `pom.xml`. El archivo `target/site/jacoco/jacoco.xml`, si está disponible y corresponde a las fuentes analizadas, permite obtener cobertura de líneas. Como el informe está asociado a `test`, no debe presentarse automáticamente como cobertura conjunta de todas las pruebas de integración. Los resultados cuantitativos se presentan en el capítulo de resultados a partir de evidencia actual, no de porcentajes históricos.

La fase `verify` incorpora además Checkstyle y SpotBugs. La primera revisa convenciones de código conforme al archivo de configuración del proyecto; la segunda identifica posibles defectos mediante análisis estático. Superar ambos controles no garantiza ausencia de errores, pero aporta evidencia de calidad y permite detectar problemas antes de publicar una modificación.

```bash
mvn verify
```

Los informes de Surefire y Failsafe se encuentran en `target/surefire-reports/` y `target/failsafe-reports/`. Para reproducir los resultados se deben conservar la versión de las fuentes y la configuración de Maven utilizadas. La ejecución de aceptación del HARNESS con la opción `--maven` integra esta verificación en el proceso de documentación.
