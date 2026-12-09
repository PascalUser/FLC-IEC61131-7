# Introducción

## Motivación

El estándar **IEC 61131-7** define los *Function Blocks* de Lógica Difusa (Fuzzy Logic Control — FCL) como una extensión del marco de lenguajes para controladores programables establecido en IEC 61131-3. Este estándar permite modelar sistemas de control basados en reglas difusas directamente en el entorno de programación del PLC, integrando bloques de fuzzificación, inferencia y defuzzificación junto con declaraciones de variables y tipos de datos del Anexo B de IEC 61131-3.

Un compilador de FCL debe distinguir dos preguntas. La primera es si el texto respeta la gramática y permite resolver las declaraciones. La segunda es si el controlador resultante se puede representar mediante las operaciones que admite el generador. Esta tesis examina ambas a partir de las especificaciones JFlex y Bison, del árbol sintáctico y del modelo que recibe el generador de C++.

## Objetivos

**Objetivo general:** Desarrollar un compilador para el lenguaje FCL definido en IEC 61131-7 que procese programas completos, realice análisis léxico y sintáctico, construya una tabla de símbolos semánticamente rica y reporte diagnósticos precisos.

**Objetivos específicos:**

1. Implementar un analizador léxico basado en JFlex que cubra todos los literales del Anexo B (numéricos, temporales, cadenas, identificadores, palabras reservadas) mediante cadenas de transformadores (Chain of Responsibility) y analizadores semánticos por categoría (Template Method, Strategy).
2. Implementar un analizador sintáctico LALR(1) basado en GNU Bison que cubra la gramática completa de IEC 61131-7 (bloques FUZZIFY, DEFUZZIFY, RULEBLOCK, OPTION) y declaraciones de variables/tipos del Anexo B.
3. Diseñar una tabla de símbolos (`SymbolTable`) con almacenamiento diferenciado por tipo de símbolo (SIMPLE, ARRAY, STRUCT, ENUMERATE, SUBRANGE) usando el patrón Repository y DTO inmutable (`LexemeInfo`).
4. Implementar resolución de nombres jerárquica mediante *name mangling* (`FB#TYPE#FIELD`) para ámbitos anidados (function_block, type, struct, array, enum).
5. Construir una jerarquía polimórfica de inicializaciones (`Initialization` y subclases) que modele valores por defecto, literales, estructuras anidadas, arrays con repetición y enumerados.
6. Establecer una estrategia de testing que garantice cobertura léxica, sintáctica y de tabla de símbolos, con métricas de calidad (CYCLO, LOC, coverage, acoplamiento).
7. Documentar la evolución arquitectónica desde el diseño inicial hasta la implementación final, justificando decisiones en función de la mantenibilidad.

## Alcance

La entrada es un programa FCL. En `compiler.FlcCompiler.compile()`, el lexer y el parser comparten la tabla de símbolos y el recolector de diagnósticos. Un error de análisis interrumpe el proceso antes de la generación. Si el análisis termina correctamente, el compilador obtiene el árbol sintáctico e intenta adaptarlo a un modelo de controlador. Esta segunda operación puede rechazar un programa que el parser haya reconocido.

Cuando obtiene el modelo, el generador produce la implementación C++, la cabecera y el banco de pruebas. El capítulo sobre generación estudia esos archivos. La simulación del modelo aporta evidencia sobre casos de prueba concretos. La ejecución física en un PLC o en una FPGA requiere otra clase de verificación.

## Ciclo de vida iterativo con única entrega

La tesis organiza la exposición por responsabilidades del sistema. El historial de cambios y las pruebas permiten examinar la evolución de una implementación concreta. Para atribuir a una iteración una decisión, una motivación o un resultado medido, se requiere la revisión correspondiente del autor.
