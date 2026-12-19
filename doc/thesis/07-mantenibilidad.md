# Mantenibilidad y calidad

## Criterio y alcance de la medición

La mantenibilidad se examina a partir de los cambios del diseño y de la distribución de responsabilidades. Una modificación que afecta a varias representaciones exige comprobar sus contratos. Para identificar dónde concentrar esa revisión se midieron el tamaño del código, la complejidad del bytecode y las dependencias entre paquetes. Los valores corresponden a las fuentes del compilador en la revisión `e032fad` y al informe de pruebas descrito en el capítulo siguiente.

El inventario de `compiler` y sus subpaquetes identifica 46 paquetes, 185 clases, nueve interfaces y seis enumeraciones de nivel superior. Las clases y las interfaces suman 194 declaraciones. Los 200 archivos Java contabilizados son otra unidad de medida. La coincidencia con el total de tipos en esta revisión no permite deducir el número de declaraciones a partir de archivos en otras versiones.

## Distribución del código

El extractor estima 10 653 líneas en el ámbito de `compiler`. Omite líneas vacías y las identificadas como exclusivamente de comentario. Incluye fuentes generadas y excluye los descriptores `package-info.java`. La figura separa los cinco subárboles principales para comparar el peso de cada uno.

[Archivos y líneas de producción en los cinco módulos del compilador](../../output/charts/module_inventory.png){#fig-inventory width=100%}

Los cinco módulos reúnen 198 archivos y 10 557 líneas. La diferencia de dos archivos y 96 líneas corresponde al paquete raíz, donde se encuentran `FlcCompiler` y `GeneratedFile`. El parser aporta 5 763 líneas, algo más de la mitad del total. En ese volumen interviene el analizador generado por Bison. Para modificar una producción conviene revisar la gramática y sus acciones antes de interpretar el tamaño del archivo generado como esfuerzo manual.

## Complejidad y conexiones entre paquetes

En los cinco módulos, JaCoCo suma 2 086 unidades de complejidad ciclomática y 879 métodos. El cociente es 2,37 por método. Se sumaron los contadores cubiertos y no cubiertos de cada paquete para ambas magnitudes. Así, cada método tiene el mismo peso en el promedio. El parser alcanza 3,03 y el AST 1,02. La diferencia resulta compatible con la presencia de decisiones de análisis en el primero y nodos de representación en el segundo. Para localizar métodos difíciles de modificar hace falta examinar también la distribución individual.

El acoplamiento se calculó contando paquetes internos distintos conectados mediante importaciones explícitas. El valor aferente (Ca) cuenta los paquetes que importan desde el paquete observado. El eferente (Ce) cuenta sus destinos. Esta comparación permite examinar si las utilidades del proyecto tienen responsabilidades similares.

| Paquete                             | Ca | Ce |
|:------------------------------------|---:|---:|
| `compiler.generator.lowers.utils`   |  6 |  5 |
| `compiler.lexer.semantics.utils`    |  1 |  1 |
| `compiler.lexer.transformers.utils` |  1 |  0 |
| `compiler.parser.utils`             |  5 |  4 |

Las utilidades de adaptación tienen seis consumidores internos y dependen de cinco paquetes. Las de transformación léxica tienen un consumidor y ninguna dependencia interna detectada por este método. Agruparlas bajo una sola categoría de utilidades ocultaría la diferencia. Un cambio en las claves del controlador merece revisar sus consumidores, mientras que una transformación léxica admite una comprobación inicialmente más localizada.

El recuento se limita a importaciones de producción resueltas por el extractor. Quedan fuera las dependencias externas y las relaciones que no se expresan mediante esas importaciones.
