# Marco teórico

## Del término lingüístico al valor de control

En un conjunto difuso, la pertenencia de un elemento se expresa mediante un grado entre cero y uno (Zadeh, 1965). En el ejemplo del péndulo, el término `ns` del ángulo tiene vértices en 103, 117 y 127. Su pertenencia crece linealmente de cero a uno y luego vuelve a cero. Para el valor 120, el punto se encuentra sobre la rama descendente. La proporción que queda hasta el extremo es (127 − 120) / (127 − 117) = 0,7. Ese grado describe la compatibilidad del valor con el término.

El bloque `FUZZIFY` reúne las funciones de pertenencia de una entrada. En `RULEBLOCK` se combinan proposiciones sobre esas funciones y se asigna la activación resultante a términos de salida. El bloque `DEFUZZIFY` define cómo obtener un valor concreto. La distinción entre estos tres pasos permite ubicar dónde se introduce una diferencia numérica.

En la variante estudiada, la conjunción toma el menor grado de las condiciones presentes. Cuando varias reglas tienen la misma conclusión, se conserva el mayor grado. Cada término de salida es un *singleton*, es decir, un único valor $v_j$. Si su grado acumulado es $g_j$, el método de centro de gravedad de los valores discretos (CoGS) calcula

$$
y = \frac{\sum_j g_j v_j}{\sum_j g_j}, \qquad \sum_j g_j > 0.
$$

Si únicamente se activa el valor 149, cualquier peso positivo produce 149. Con varios valores activos importa la proporción entre sus pesos. Si todos los grados son cero, la expresión carece de resultado. Estas tres situaciones orientan la selección de casos de prueba.

## Representaciones de un compilador

El análisis léxico reconoce unidades del texto mediante reglas regulares. JFlex genera el autómata que recorre la entrada. El analizador sintáctico recibe la categoría de cada unidad y su valor semántico. A partir de la gramática, GNU Bison genera un analizador LALR(1) que decide cuándo desplazar un símbolo o reducir una secuencia a una construcción de la gramática. Las acciones asociadas a las reducciones permiten conservar información para etapas posteriores (Aho et al., 2006).

El árbol sintáctico abstracto (AST) retiene relaciones como la dependencia de una conclusión respecto de una condición. La tabla de símbolos permite averiguar qué declara el nombre citado en esa condición. La adaptación, también llamada *lowering*, transforma ambas representaciones en otra más próxima a las operaciones del destino. El número de bits, las posiciones de las variables y los índices de los términos adquieren allí un significado operativo.

## Mantenibilidad como criterio de diseño

Una forma de examinar la mantenibilidad es elegir una modificación concreta e identificar las partes que deben cambiar y las pruebas que permiten verificarla. Por ejemplo, admitir una entrada omitida en una regla exige mantener coherentes la representación intermedia, el evaluador y los simuladores. La cantidad de clases, la complejidad y las dependencias complementan ese análisis. Para medir el esfuerzo real de mantenimiento se necesitarían, además, registros comparables de tiempo y defectos.
