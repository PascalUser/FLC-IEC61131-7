# Análisis sintáctico y resolución semántica

La gramática reconoce construcciones anidadas y determina en qué momento hay información suficiente para interpretarlas. Al leer una lista de identificadores todavía se desconoce el tipo común. Al completar la declaración ya se conocen el tipo y la inicialización, pero el origen de la variable depende del bloque que la contiene. Esa diferencia temporal explica la organización de las acciones semánticas.

## Organización del analizador

La especificación `src/main/java/compiler/parser/Parser.y` reúne las producciones y sus acciones en Java. La figura permite ubicar dónde se preparan los metadatos y dónde se publican en la tabla.

[Responsabilidades internas del parser y relación con el árbol y el repositorio](../diagrams/parser_package_flowchart.mmd){#fig-parser-overview width=100%}

El núcleo sintáctico determina cuándo se completa una construcción. Las clases de metadatos describen su contenido, los publicadores lo asocian con claves y las comprobaciones semánticas contrastan la construcción con lo declarado. La figura organiza responsabilidades. Para determinar el orden concreto de ejecución se examinan las acciones de cada producción.

## Estructura del programa

La producción inicial reduce una sección opcional de tipos y una declaración de bloque de función. La siguiente transcripción abreviada conserva el orden de los símbolos y omite las acciones Java.

```txt
program:
    opt_data_type_declaration
    function_block_declaration
;

function_block_declaration:
    FUNCTION_BLOCK function_block_name
    opt_fb_io_var_declarations_list
    opt_other_var_declarations_list
    opt_function_block_body
    END_FUNCTION_BLOCK
;
```

El nombre del programa proporciona el ámbito de las declaraciones locales. Las secciones `VAR_INPUT` y `VAR_OUTPUT` distinguen la dirección de las variables. `VAR` introduce las internas y puede incluir constantes. El cuerpo puede contener las definiciones de pertenencia, las reglas y las opciones del controlador. Al reducir el bloque se publica su símbolo y se construye el árbol. Al reducir `program`, `SymbolTableCleaner` elimina las entradas cuyo uso sigue siendo `UNKNOWN`.

La separación entre gramática y adaptación se vuelve visible en el cuerpo opcional. La estructura sintáctica admite que falten componentes que el generador necesita. Solo al conocer las variables y el conjunto completo de bloques es posible comprobar, por ejemplo, si existe una definición de pertenencia para cada entrada.

## Publicación de una declaración

Considérese la declaración conjunta de dos entradas de un mismo tipo.

```fcl
VAR_INPUT
    angulo, velocidad : USINT;
END_VAR
```

En el análisis de la lista se reúnen los identificadores. La especificación del tipo proporciona la información común. Al reducir `fb_io_var_declarations`, la acción establece el origen, el uso y el ámbito. El publicador ya puede producir las claves que deben comprobarse. ¿En qué punto se modifica la tabla?

[Comprobación y publicación de una declaración múltiple de entrada](../diagrams/thesis_declaration.mmd){#fig-declaration width=86%}

`distinctNames` permite detectar repeticiones dentro de la lista y `freshKeys` contrasta las claves con el estado del repositorio. La acción llama después a `publish()`. En `MultipleDeclaration`, un recorrido construye los metadatos y almacena cada identificador mediante `put`. La publicación es diferida y se realiza por clave. El código no ofrece una transacción que revierta todas las inserciones del bloque si se detecta un problema posterior.

### Construcción de metadatos

Una declaración de tipo elemental, una estructura y un término difuso requieren atributos diferentes. Las implementaciones de `LexemeInfoView` proporcionan esos atributos. `Director.makeWithMetadata` los transfiere al constructor asociado con la declaración. Así, las acciones que reconocen el tipo pueden preparar una parte de la información antes de que la reducción exterior determine el ámbito.

La declaración simple representa un nombre. Una declaración múltiple comparte una especificación entre varios identificadores. Los bloques reúnen declaraciones que reciben propiedades del contexto común. Esta composición permite preparar un bloque completo a medida que la gramática reduce sus partes.

## Tipos y resolución de nombres

Los tipos elementales incluyen enteros, reales, booleanos, cadenas y tipos temporales. Los derivados permiten expresar restricciones o composiciones adicionales. Un subrango conserva los extremos que limitan el valor. Un enumerado introduce nombres para sus alternativas. Un arreglo necesita límites por dimensión y una descripción del elemento. Una estructura reúne campos identificables dentro del ámbito del tipo.

La referencia a un tipo definido por el usuario conserva una clave que puede seguirse hasta su definición. Esto permite que dos variables compartan el tipo y mantengan valores iniciales diferentes. Cuando la adaptación requiere un dominio entero, sigue la cadena de referencias y examina el tipo resuelto. Una declaración de estructura puede ser válida para el analizador y quedar fuera de las entradas representables del controlador.

La calificación de nombres también interviene en las reglas. Para resolver `fuerza IS ps` se debe verificar la salida y buscar el término dentro de su componente. La existencia de `ps` en una entrada distinta no satisface ese requisito. El árbol puede conservar las referencias resueltas y la etapa posterior recuperar los índices de las variables sin repetir la búsqueda textual en la gramática.

## Inicializaciones compuestas

La interfaz `Initialization` permite consultar una ruta con `find` y copiar el valor mediante `copy`. Una hoja representa un valor terminal. Una estructura puede contener otra estructura o un arreglo. La pregunta central es cómo recorrer una ruta sin que quien realiza la consulta conozca la forma completa del dato.

[Composición recursiva de hojas, estructuras e inicializaciones repetidas](../diagrams/parser_class_diagram_initialization_composite.mmd){#fig-parser-composite width=95%}

En una consulta como `RGB#R`, el primer nodo selecciona el campo `RGB` y delega el resto de la ruta. Una hoja solo resuelve una ruta vacía. El retorno mediante `Optional` permite distinguir una búsqueda sin resultado de un valor encontrado. Las clases de hojas diferencian, entre otros casos, valores predeterminados, variables, enumerados y subrangos.

`RepeatedInitialization` representa intervalos de posiciones. Si una secuencia comparte un valor inicial y una asignación modifica un segmento interior, el nodo puede separar los tramos anterior, modificado y posterior. Esta representación facilita conservar los valores de las posiciones ajenas a la modificación. Cuando se alternan muchos valores distintos, la cantidad de intervalos aumenta. Conviene probar los extremos de cada tramo y las búsquedas que continúan dentro de elementos compuestos.

## Validación de las acciones

Las pruebas `PrimitiveIT`, `ArrayIT`, `StructIT`, `EnumerateIT` y `SubrangeIT` permiten inspeccionar los símbolos producidos por programas concretos. `DeclarationErrorsIT` se concentra en declaraciones problemáticas. `FunctionBlockInterfaceIT` y `SymbolTableCleanupIT` examinan el estado que queda al finalizar el análisis. En las construcciones difusas, `FuzzifierIT`, `DefuzzifierIT` y `OptionIT` verifican la información que después utilizará el adaptador.

Cada observación cubre un riesgo diferente. Un programa puede reducirse hasta el símbolo inicial y dejar una clave incorrecta. También puede publicar los nombres correctos con un intervalo equivocado. Por eso la comprobación del estado posterior al análisis forma parte de la prueba de la gramática.
