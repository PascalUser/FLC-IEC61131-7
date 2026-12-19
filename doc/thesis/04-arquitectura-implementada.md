# Arquitectura implementada

## La información que atraviesa el compilador

La clase `FlcCompiler` coordina una compilación. Al invocar `compile()` crea una tabla de símbolos y un recolector de diagnósticos que comparte con el analizador léxico y el sintáctico. Mientras el parser solicita tokens, sus acciones completan declaraciones y construyen el árbol de reglas. La información que recibe la etapa siguiente procede de dos fuentes complementarias.

[Convergencia de las declaraciones y las reglas en el modelo del controlador](../diagrams/thesis_model.mmd){#fig-model width=43%}

Para traducir `angulo IS ns` se necesita conocer la relación entre los dos nombres y la definición del término. El árbol identifica el operando y la condición. La tabla permite localizar la variable, averiguar su dominio y recuperar la descripción de `ns`. Con ambas piezas se determina la posición que debe ocupar el término en la regla.

## Identidad, ámbito y representación

La clave `PENDULO_INVERTIDO#ANGULO` identifica una entrada del bloque. Su componente de fuzzificación se recupera agregando `@fuzzifier`. El término `NS` pertenece a esa entrada y tiene una clave propia, `PENDULO_INVERTIDO#ANGULO#NS`. La velocidad puede tener otro término del mismo nombre y con vértices diferentes. El ámbito distingue las dos funciones incluso cuando ambas se citan en una misma regla.

`LexemeInfo` agrupa los metadatos consultables de una entrada. El origen distingue entradas, salidas y variables internas. El uso diferencia, entre otros casos, una variable de una constante o un tipo. Cuando la declaración refiere a un tipo definido por el usuario, la clave del tipo permite continuar la búsqueda. Las listas de límites describen dominios acotados y los parámetros de los componentes difusos conservan los nombres de sus términos.

El contrato se aprecia al modificar el ejemplo. Si se cambia la forma de `ns` sin alterar el orden de los términos, la condición conserva sus índices y cambia el cálculo de pertenencia. Si se reordenan los términos, la etapa de adaptación debe recalcular los índices incluso cuando los vértices permanecen iguales.

## Diagnósticos y validez de la salida

El compilador examina tanto el resultado de `parse()` como los errores registrados durante el análisis. Si la lectura falla o el análisis resulta inválido, devuelve una lista vacía. Si el análisis concluye, `ControllerLower` intenta construir un modelo y puede rechazarlo por restricciones de representación. Solo un modelo presente habilita la emisión.

El recolector permite conservar advertencias aun cuando se producen archivos. Un caso importante es `DEFAULT`. El programa puede declarar qué hacer cuando ninguna regla se activa y el generador puede advertir que omite esa política. El usuario de la interfaz debe considerar también el informe de la compilación al evaluar el resultado.
