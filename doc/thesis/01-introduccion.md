# Introducción

En un péndulo invertido, la fuerza que aplica el controlador depende del ángulo y de la velocidad. Una de las reglas del ejemplo que acompaña este trabajo indica que, si el ángulo es ligeramente negativo y la velocidad es cercana a cero, corresponde aplicar una fuerza ligeramente positiva. Para ejecutar esa regla se necesita precisar qué significa «ligeramente», cómo se combinan las condiciones y qué valor entrega el controlador cuando varias reglas se activan a la vez.

El lenguaje Fuzzy Control Language (FCL) permite describir esas decisiones con variables, términos lingüísticos y reglas. El problema de compilación consiste en conservar sus relaciones al traducirlas a operaciones concretas. En particular, cuando el destino utiliza aritmética entera, la cantidad de bits y el redondeo pueden modificar la respuesta incluso si la traducción conserva la estructura de todas las reglas.

## Objetivo y preguntas de trabajo

El objetivo general es diseñar, implementar y evaluar un compilador de FCL que produzca código C++ orientado a Vivado HLS para un subconjunto explícito de controladores. La norma IEC 61131-7 proporciona el marco del lenguaje. El sistema de declaraciones y tipos se apoya en construcciones de IEC 61131-3.

El trabajo aborda tres preguntas. ¿Qué información debe sobrevivir al análisis para que el generador pueda interpretar cada regla? ¿Dónde conviene distinguir un error del programa de una limitación del destino? ¿Qué diferencia introduce la aritmética cuantizada respecto de un cálculo de referencia? La primera pregunta guía el diseño de la tabla de símbolos y del árbol sintáctico. La segunda determina el contrato de adaptación. La tercera da lugar a una evaluación numérica sobre programas completos.

## Alcance y método

El desarrollo siguió un ciclo iterativo con una entrega integrada. Se construyeron y probaron por etapas el reconocimiento de lexemas, la gramática, la resolución de nombres, la representación de reglas y la generación. Para estudiar la evolución del diseño se contrastan revisiones de código que resolvieron de formas distintas un mismo problema. Se identifican las consecuencias observables en las pruebas y los costos que permanecen.

La validación emplea tres controladores del repositorio. Se compara el código producido con archivos de referencia y se recorren las combinaciones de entrada en dos modelos de simulación. Este método permite estudiar la traducción y el error numérico. La síntesis, la frecuencia de reloj, la utilización de recursos de una FPGA y la estabilidad de un lazo físico requieren experimentos adicionales.

El péndulo sirve como ejemplo conductor. Su regla 24 se sigue desde el texto hasta la fila de índices que utiliza el generador. El caso del camión muestra qué ocurre cuando ninguna regla aporta peso y el autoenfoque permite examinar varias salidas para una misma entrada.
