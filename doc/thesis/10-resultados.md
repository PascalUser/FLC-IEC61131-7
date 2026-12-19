# Resultados y alcance de la validación

## Del programa fuente al controlador

Los programas de péndulo invertido, estacionamiento de un camión y autoenfoque recorrieron la cadena de compilación y produjeron los archivos esperados en las pruebas de referencia. Estos casos combinan entradas enteras, términos de pertenencia, inferencia por mínimos y máximos y salidas discretas con CoGS. La ejecución verifica esas combinaciones concretas. Una evaluación de conformidad con IEC 61131-7 exigiría una matriz independiente de requisitos normativos y casos de prueba.

El límite de la traducción se hizo explícito en las pruebas negativas. Por ejemplo, una disyunción se puede representar durante el análisis y se rechaza al adaptar las reglas. Análogamente, una salida definida mediante una forma extendida se rechaza donde se requieren valores aislados. La distinción permite explicar por qué una construcción reconocida no llega al C++.

El máximo error del péndulo se observó con velocidad 226. La figura recorre los 256 códigos del ángulo a esa velocidad para mostrar cómo varía la pérdida en torno al máximo.

[Error de la fuerza para velocidad 226 en el péndulo invertido](../../output/charts/pendulum_error.png){#fig-experiment width=100%}

Para el ángulo 129, el cálculo real entrega 74,665 y el cuantizado devuelve 70. Apenas tres posiciones después, en 132, ambos devuelven 51. La diferencia depende de los términos activos y de cómo las pendientes enteras modifican sus pesos.

## Error numérico en la grilla completa

Se utilizó `SimulationComparison` con paso uno sobre los controladores de ocho bits almacenados en `src/test/resources/golden/luca`. Para el péndulo y el camión se recorrieron 65 536 pares de entradas por programa. Para el autoenfoque se recorrieron 16 777 216 ternas y se evaluaron las tres salidas en cada punto. Se informan errores absolutos en la escala 0 a 255, redondeados a tres decimales. Las dos últimas columnas cuentan las salidas indefinidas en el cálculo cuantizado y en la referencia.

| Controlador y salida   | Media |  Máx. | Indef. cuant. | Indef. ref. |
|:-----------------------|------:|------:|--------------:|------------:|
| Péndulo, fuerza        | 0,837 | 4,665 |             0 |           0 |
| Camión, dirección      | 0,226 | 4,389 |           512 |         512 |
| Autoenfoque, izquierda | 0,204 | 3,876 |             0 |           0 |
| Autoenfoque, centro    | 0,370 | 4,456 |             0 |           0 |
| Autoenfoque, derecha   | 0,204 | 3,876 |             0 |           0 |

En el péndulo, el máximo se observó en (129, 226). Equivale aproximadamente al 1,83 % del fondo de escala y queda por debajo del límite de cinco unidades establecido en la prueba de regresión. La comparación cubre todos los pares discretos de ese programa. Un controlador con otros términos de pertenencia puede presentar una desviación diferente.

En el autoenfoque, los dos canales laterales presentan los mismos valores de media y máximo al nivel de precisión informado. Los vectores que alcanzan el máximo son (23, 10, 61) para la izquierda y (61, 10, 23) para la derecha. El canal central alcanza su máximo en (11, 79, 23). Informar únicamente el promedio del controlador ocultaría que la salida central tiene un error medio mayor que cada lateral.

## El caso del camión

El error medio del camión es menor que el del péndulo. Sin embargo, en 512 de 65 536 entradas, un 0,78125 % de la grilla, la versión cuantizada carece de salida. La referencia registra también 512 casos. El máximo entre los pares comparables se alcanza en (173, 154).

Los términos del ángulo del camión tienen grado cero en los extremos 0 y 255. Para cada extremo hay 256 posiciones posibles de la otra entrada. En esas dos franjas ninguna regla aporta peso al centroide. Las 512 combinaciones explican la totalidad de las ausencias en cada modelo. El promedio de 0,226 se calcula sobre las 65 024 combinaciones restantes. Este resultado muestra por qué es necesario informar la ausencia de respuesta además del error.

La política `DEFAULT` del programa no se implementa en el código emitido. El compilador advierte al respecto, pero la expresión del centroide sigue dividiendo por la suma de los grados. Aumentar el ancho de representación no resolvería por sí solo el problema, ya que la referencia real también queda indefinida en esos puntos.

## Reproducción y límites

La medición se puede repetir desde la raíz del proyecto tras compilar las clases de prueba. El programa auxiliar utiliza las mismas clases de análisis y simulación del repositorio. Enumera la salida, el tamaño de la grilla, los dos conteos de indefinición, los errores y un vector que alcanza el máximo. Con un JDK que admite la ejecución directa de archivos fuente, se utiliza el siguiente comando.

```bash
mvn test-compile
java -Xmx512m -cp target/classes:target/test-classes \
    scripts/src/MeasureControllers.java
```

El archivo `controllers-e032fad.csv` conserva la salida completa de la medición. Al agregar `--slice` al comando se reproduce la serie `pendulum-e032fad.csv` utilizada para la figura. Ambas series están en `doc/thesis/evidence/` y corresponden a la revisión indicada en sus nombres.

La grilla es exhaustiva para estos dominios, de modo que el promedio no procede de una muestra aleatoria. La principal limitación es la selección de programas y el uso compartido del modelo. Los resultados no cuantifican la diferencia entre el controlador simulado y un circuito sintetizado ni el comportamiento de una planta en el tiempo.
