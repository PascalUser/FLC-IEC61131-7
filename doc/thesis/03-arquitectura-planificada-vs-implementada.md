# Arquitectura planificada vs. implementada

El diseño por etapas separa el reconocimiento léxico, el análisis sintáctico y la información compartida en la tabla de símbolos. Esa colaboración se mantuvo al integrar el generador. La evolución relevante aparece al comparar cómo dos revisiones resuelven una misma obligación del compilador. Se toman como punto de partida las primeras soluciones documentadas en el historial, sin atribuirles el carácter de requisitos originales de los autores.

## ¿Quién conserva el orden de la interfaz?

El orden de los argumentos de una llamada debe coincidir con el que utiliza el controlador. En el péndulo, intercambiar `angulo` y `velocidad` preservaría la cantidad y el tipo de los argumentos, pero aplicaría funciones de pertenencia distintas a cada valor. Una comprobación de tipos por sí sola dejaría pasar ese error.

En [507a414](https://github.com/PascalUser/FLC-IEC61131-7/commit/507a4144f8f98c03e11b4852684c576f9265ef5b), el parser reunía las claves en `interfaceVariables` y exponía la lista mediante `getInterfaceVariables()`. El consumidor necesitaba esa lista además de la información semántica de cada clave. En [6b4fc44](https://github.com/PascalUser/FLC-IEC61131-7/commit/6b4fc4444f7046b41de2974fd033df5285410ed2), la lista pasó a los parámetros del símbolo que representaba el bloque. Así podía recuperarse desde el repositorio, aunque la gramática aún tenía que construirla expresamente.

La revisión [a5bbde3](https://github.com/PascalUser/FLC-IEC61131-7/commit/a5bbde3c4bdf5aa83939760422b59a92dcd13e29) trasladó el registro del orden a `SymbolTable.Entry`. ¿Cómo se conserva la posición cuando se completa la información de una clave ya publicada?

[Orden de las variables al construir la interfaz del controlador](../diagrams/thesis_order.mmd){#fig-order width=31%}

La primera inserción fija la posición. Al reemplazar los metadatos se conserva el número anterior. `LoweringContext` recorre las claves ordenadas y distingue las variables por su origen. La gramática deja de mantener una segunda lista para el generador. El costo es almacenar un ordinal por entrada y ordenar las claves al consultarlas. Además, el mecanismo presupone que la publicación respeta el orden de declaración. `ControllerLowerIT` comprueba que tanto las variables como sus conjuntos lleguen en el orden esperado.

## De un ancho predeterminado a un ancho derivado del dominio

Antes de [cc3cfa1](https://github.com/PascalUser/FLC-IEC61131-7/commit/cc3cfa171eac0a5f586dcc8bf132cd5f5d3f63a2), `BitWidthConstructor` elegía ocho bits y emitía una advertencia cuando faltaba `PRAGMA bit_width`. Ese valor coincidía con los ejemplos de ocho bits, pero resultaba insuficiente para representar todo el dominio de una entrada `UINT`. La solución actual calcula el mayor ancho necesario entre las entradas y las salidas cuando el programa omite la opción. Un valor explícito conserva prioridad y se comprueba contra los límites del generador.

La incorporación de subrangos en [1e86cb3](https://github.com/PascalUser/FLC-IEC61131-7/commit/1e86cb36b8cfdc74de3dadae81c424a6e8a0a9c4) permite distinguir la magnitud de un valor de la cantidad de estados que deben codificarse. El intervalo de 10 000 000 a 10 000 001 tiene dos valores posibles. Al restar el extremo inferior, ambos caben en un bit. La prueba correspondiente en `ControllerLowerIT` verifica el caso junto con entradas y salidas cuyo dominio también cabe en un bit.

El beneficio es poder representar dominios pequeños aun cuando estén lejos de cero. La contrapartida es que quien intercambia datos con el controlador debe conocer el desplazamiento. Además, una sola variable de dominio amplio puede aumentar el ancho común. El efecto sobre el área del circuito requeriría medir la síntesis.

## Reglas que utilizan solo parte de las entradas

La primera representación de las reglas exigía que cada fila indicara un término para cada entrada. Si una regla dependía únicamente de `a`, exigir también una condición sobre `b` alteraba la formulación del controlador. Incluso asignar el primer término de `b` habría introducido una condición ajena al programa.

En [156af8d](https://github.com/PascalUser/FLC-IEC61131-7/commit/156af8dcbbc53f3fdb114b5fdd1505c3c9d86d64), `RuleLower` pasó a conservar una marca explícita en las columnas sin referencia. `MinMaxMethod` omite esas posiciones al emitir el mínimo. El simulador aplica el mismo criterio. La matriz mantiene una columna por variable y una regla puede expresar directamente su dependencia parcial.

Este cambio evita duplicar reglas para cubrir valores irrelevantes de otra entrada. A cambio, todos los consumidores de la matriz deben distinguir la ausencia del índice cero, que designa un término válido. La prueba de integración verifica la fila y las pruebas de `MinMaxMethod` y `MinMaxEvaluation` examinan su interpretación. La ventaja se puede comprobar en la semántica de una regla concreta, sin inferir una mejora de velocidad.

## Balance de las decisiones

La figura resume las alternativas inmediatamente anteriores y posteriores a cada revisión. Cada fila corresponde a una decisión distinta.

[Alternativas de diseño contrastadas en el historial del compilador](../diagrams/architecture_evolution.mmd){#fig-evolution width=85%}

Los tres cambios precisaron contratos entre componentes. El orden pertenece a la publicación de símbolos, el ancho se calcula a partir de los dominios y la ausencia de una condición se conserva al traducir la regla. Cada solución elimina una suposición que el consumidor debía hacer. El costo se desplaza hacia propiedades que ahora deben probarse explícitamente al modificar el compilador.
