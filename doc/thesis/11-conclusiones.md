# Conclusiones y trabajo futuro

## Conclusiones

El compilador traduce una descripción de control en FCL a una implementación en C++, su cabecera y un banco de pruebas para el subconjunto estudiado. Para lograrlo fue necesario conservar dos clases de información. La tabla identifica las variables, sus dominios y sus términos. El árbol conserva las relaciones que determinan qué condiciones se combinan y sobre qué salidas actúan. La adaptación reúne ambas representaciones y permite explicar por qué ciertas construcciones reconocidas quedan fuera de la generación.

La evolución del diseño se aprecia en decisiones que cambian el significado de la interfaz entre componentes. El orden de primera inserción permite recuperar la firma del controlador. El desplazamiento de los dominios hace posible codificar intervalos alejados de cero. La marca de entrada ausente conserva la intención de las reglas parciales. Cada una de estas decisiones implica una obligación para las etapas posteriores y una prueba que puede revelar si se incumple.

El estudio numérico permitió distinguir dos riesgos. En el péndulo, el grado cuantizado de una condición puede diferir del ideal y aun así dar exactamente la misma fuerza cuando solo contribuye un término. En el camión, un error medio pequeño convive con entradas para las que el centroide carece de valor. La primera situación se estudia midiendo desviaciones. La segunda exige definir el comportamiento del controlador.

La evidencia de mantenibilidad es principalmente estructural. El historial y las pruebas permiten identificar dónde se concentran los cambios y qué componentes deben conservar un contrato común. Las métricas de cobertura y acoplamiento ayudan a orientar nuevas pruebas. Para determinar si el esfuerzo de evolución disminuyó haría falta medirlo a lo largo de cambios comparables.

## Trabajo futuro

La primera prioridad es especificar qué ocurre cuando ningún término recibe activación. Una salida predeterminada constante permite resolver el caso con una selección explícita antes de la división. Una política de conservación del valor anterior, en cambio, obliga a definir el estado inicial y la persistencia entre invocaciones. Ambas decisiones deben reflejarse en el modelo, los simuladores y el código emitido. Los extremos del ejemplo del camión ofrecen casos de aceptación concretos.

El siguiente paso experimental es ejecutar el C++ con los mismos vectores y comparar sus salidas con el modelo cuantizado. Para los controladores con varias salidas conviene verificar también el empaquetado y la extracción de cada campo. Tras esa comparación será posible evaluar la síntesis en una plataforma definida y medir latencia, frecuencia y recursos para distintos anchos.

La extensión del lenguaje puede avanzar incorporando un operador por vez, con una definición de su semántica y casos que diferencien la operación nueva de las existentes. Incorporar disyunciones, por ejemplo, exige preservar la agrupación de condiciones cuando ya no basta una fila evaluada mediante un mínimo. Ese criterio proporciona una forma de ampliar el compilador sin perder la capacidad de explicar y comprobar cada traducción.
