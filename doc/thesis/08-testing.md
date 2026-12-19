# Estrategia de pruebas y validación

## Qué se comprueba en cada nivel

Una prueba léxica puede determinar si la escritura de un número produce el valor esperado. Para averiguar si ese número termina asociado a la variable correcta se necesita observar el análisis de una declaración completa. Para establecer si modifica la respuesta del controlador se requiere además construir y evaluar el modelo. La estrategia de pruebas organiza esas observaciones por el tipo de fallo que permiten identificar.

El inventario de `src/test/java` reúne 72 archivos Java sin contar descriptores de paquete. De ellos, 36 terminan en `Test.java` y 18 en `IT.java`. El resto incluye código auxiliar. La cantidad de archivos y la de casos ejecutados difieren porque una clase puede agrupar varios métodos y una prueba parametrizada se repite con distintas entradas.

## Pruebas unitarias y de integración

Las pruebas unitarias aíslan operaciones como la transformación de una cadena, la construcción de un nodo o el cálculo de una pertenencia. En particular, las de `MinMaxMethod` inspeccionan cómo se emite el cálculo de las reglas y las de `MinMaxEvaluation` contrastan el comportamiento de la simulación. Probar ambos consumidores resulta necesario cuando cambia el significado de una celda de la matriz.

En las pruebas de integración, `ControllerLowerIT` combina el análisis de programas con la construcción del modelo. Sus casos incluyen entradas en distinto orden, omisiones de variables, subrangos con desplazamiento y prioridades entre el tipo y la opción explícita de ancho. Los casos de rechazo examinan usos como una disyunción, una entrada sin `FUZZIFY` y una salida que necesita otro método de defuzzificación. Se comprueba así dónde termina el subconjunto traducible.

## Archivos de referencia y simulación

`CompilerGoldenMasterIT` compara los nombres de los tres archivos y las secuencias de tokens de C++ con las referencias del péndulo, el camión y el autoenfoque. La comparación ignora diferencias de espacios, comentarios y mayúsculas. Esto permite tolerar cambios de presentación y la normalización de nombres. También puede ocultar diferencias relevantes para un compilador de C++ que distingue mayúsculas. El ensayo debe complementarse con compilación en el entorno de destino.

`ApplicationIT` ejercita la interfaz de consola. `ControllerSimulationIT` contrasta respuestas calculadas a mano y exige que, en el recorrido completo del péndulo, el máximo error absoluto sea a lo sumo cinco unidades y todas las salidas cuantizadas estén definidas. El límite pertenece a esa prueba concreta. Los otros controladores se informan con los valores medidos.

## Ejecución y cobertura

Para la revisión `e032fad` se utilizó una compilación limpia con Maven 3.9.9 y OpenJDK 21. El proyecto genera bytecode con destino Java 8. En el entorno de medición, Mockito requirió precargar el agente de Byte Buddy para la instrumentación. La secuencia de objetivos fue la siguiente.

```bash
mvn clean test failsafe:integration-test failsafe:verify
python3 scripts/src/generate_general_statistics.py
```

Surefire ejecutó 917 pruebas unitarias sin fallos, errores ni omisiones. Failsafe informó 274 casos de integración y sistema, de los cuales 265 se ejecutaron sin fallos ni errores y nueve quedaron omitidos. Los casos omitidos quedan fuera del recuento de pruebas superadas.

## Interpretación de la cobertura {.page-start}

El informe XML de JaCoCo se produjo en la fase `test`, antes de las pruebas de Failsafe. En los cinco subárboles analizados, se ejecutaron 3 218 de las 4 451 líneas contabilizadas por JaCoCo, lo que representa un 72,3 %. El denominador corresponde a las líneas que identifica el análisis del bytecode. Por eso difiere del inventario de líneas de fuente.

[Cobertura de líneas de los cinco módulos en el informe de JaCoCo](../../output/charts/module_coverage.png){#fig-coverage width=95%}

La cobertura del AST fue 98,9 %, la del léxico 88,9 %, la del repositorio 84,7 %, la del parser 71,7 % y la del generador 48,1 %. El generador presenta la menor proporción en la fase unitaria. Parte de su comportamiento se examina después mediante pruebas de integración. Para cuantificar ese aporte habría que producir otro informe tras Failsafe y comparar los mismos contadores. La medición disponible orienta la revisión de ramas del generador y no permite inferir cuántos defectos quedan.
