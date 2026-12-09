# Mantenibilidad y calidad

## Atributo de calidad: Mantenibilidad

La **mantenibilidad** fue el atributo de calidad principal que guio las decisiones arquitectónicas. Según ISO/IEC 25010, la mantenibilidad comprende: modularidad, reutilizabilidad, analizabilidad, modificabilidad y testeabilidad.

## Decisiones de diseño → QA

| Decisión de diseño                                | Impacto en Mantenibilidad                                                         |
|---------------------------------------------------|-----------------------------------------------------------------------------------|
| **Repository pattern (SymbolTable)**              | Punto único de verdad, desacopla consumidores (lexer, parser, phases posteriores) |
| **Builder + Director (LexemeInfo)**               | Construcción consistente, evita estados inválidos, API fluida                     |
| **Chain of Responsibility (Transformers)**        | Transformaciones atómicas, reordenables, testeables aisladamente                  |
| **Template Method + Strategy (SemanticAnalyzer)** | Extensibilidad por familia numérica sin modificar código base                     |
| **Publisher (publicación diferida)**              | Separa construcción de metadatos de publicación atómica                           |
| **Name Mangling (#)**                             | Tabla plana sin colisiones, resolución O(1)                                       |
| **Name Mangling jerárquico (3 instancias)**       | Scopes anidados resueltos correctamente                                           |
| **Composite/Strategy (Initialization)**           | Tratamiento uniforme de inicializaciones simples/compuestas                       |
| **Publisher pattern**                             | Desacopla construcción de metadatos de publicación atómica                        |

## Métricas de código

Las métricas se interpretan junto con su método de extracción, la versión de las fuentes y el alcance de la medición. El inventario y la cobertura disponible se presentan en el capítulo de resultados. No se establecen cifras de complejidad, acoplamiento o profundidad de herencia sin una medición reproducible.

## Estrategia de testing

El proyecto utiliza pruebas unitarias, de integración y de sistema. La organización de estas pruebas y sus comandos de ejecución se explican en el capítulo de testing. Su finalidad es detectar regresiones en los contratos entre componentes, además de evaluar operaciones individuales.

## Controles de calidad con Maven {.page-start}

El archivo `pom.xml` define el ciclo de construcción y verificación. Surefire ejecuta las pruebas unitarias; Failsafe ejecuta y verifica las pruebas de integración y sistema. JaCoCo genera su informe en la fase `test`. Checkstyle y SpotBugs tienen ejecuciones vinculadas a `verify`, con los criterios y exclusiones definidos por sus configuraciones. Los umbrales deben consultarse en el POM vigente, no suponerse a partir de un objetivo de calidad.

| Herramienta | Evidencia aportada                                          |
|-------------|-------------------------------------------------------------|
| Surefire    | Resultados de pruebas unitarias                             |
| Failsafe    | Resultados de pruebas de integración y sistema              |
| JaCoCo      | Cobertura instrumentada de la ejecución asociada al informe |
| Checkstyle  | Infracciones de convenciones de código                      |
| SpotBugs    | Hallazgos de análisis estático                              |

```bash
mvn test
mvn verify
mvn checkstyle:check spotbugs:check
```

La cobertura es una medida complementaria: indica qué instrucciones o líneas han sido ejecutadas, pero no garantiza que las aserciones comprueben todos los comportamientos relevantes. El análisis estático tampoco sustituye las pruebas funcionales.


## Javadoc

La documentación de API complementa las pruebas al describir los contratos de los componentes. Puede generarse con Maven:

```bash
mvn javadoc:javadoc
```

La configuración del plugin excluye las clases generadas `Parser.java` y `Lexer.java`. Una ejecución correcta no demuestra que todas las API estén documentadas ni que no existan advertencias.

## Mantenibilidad evolutiva

La arquitectura soporta extensibilidad futura:

| Extensión                        | Cómo se logra                                                                             |
|----------------------------------|-------------------------------------------------------------------------------------------|
| **Nueva familia numérica**       | Subclase `NumbersAnalyzer` o `BaseNumbersAnalyzer` + registrar en `LexicalAnalyzers`      |
| **Nuevo tipo de inicialización** | Subclase `Initialization` + registrar en `Factory`                                        |
| **Nuevo tipo de dato IEC**       | Añadir `Subtype` + caso en `Factory` + reglas gramaticales                                |
| **Nueva categoría léxica**       | Cadena `Transformer` en `LexicalPreprocessors` + `SemanticAnalyzer` en `LexicalAnalyzers` |
| **Nueva regla gramatical**       | Reglas en `Parser.y` + acciones semánticas usando `Publisher`/`LexemeInfoBuilder`         |
| **Nuevo diagnóstico**            | Subclase `Error`/`Warning` + registrar en `DiagnosticsHandler`                            |
