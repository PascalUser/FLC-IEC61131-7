# Mantenimiento de la documentación con el harness

## Un problema de trazabilidad

El cambio en el orden de las entradas ofrece un ejemplo del riesgo de mantener manualmente una descripción técnica. Una versión anterior exponía la interfaz desde el parser. Otra la registraba en los parámetros del bloque. Una descripción que siga atribuyendo esa responsabilidad al bloque puede parecer coherente y, sin embargo, inducir a modificar la clase equivocada. El harness organiza las fuentes y las decisiones necesarias para detectar ese desfase.

El sistema distingue lo que se puede extraer de la implementación vigente de lo que exige una fuente histórica. Las declaraciones y los contadores describen una revisión. Para afirmar que una solución reemplazó a otra se necesitan las revisiones pertinentes o el testimonio de quienes tomaron la decisión. Esta distinción es particularmente importante al reconstruir el diseño de la tesis.

## Inventario, propuesta y solicitud

En la modalidad por documento, el orquestador selecciona un destino registrado y genera un inventario de archivos permitidos con huellas de contenido. El agente puede inspeccionar el capítulo y las fuentes presentes en ese informe. En los capítulos que utilizan estadísticas se admite además el archivo validado `output/evidence/stats_general.json`. Un informe desactualizado impide continuar con la propuesta como si sus fuentes siguieran vigentes.

Cuando falta una medición o una vista del sistema, el agente puede separar el cambio editorial que ya tiene respaldo de la evidencia que aún necesita obtener. ¿Cómo se evita que esa solicitud termine convertida en una afirmación publicada?

[Tratamiento separado de un cambio editorial y de una solicitud de evidencia](../diagrams/thesis_harness.mmd){#fig-harness width=50%}

Una solicitud describe el propósito, el módulo, el objeto que se desea medir o representar y las fuentes inspeccionadas. El orquestador comprueba su procedencia y registra su identidad. El resolutor puede producir, por ejemplo, una distribución de archivos Java por paquete y su gráfico. Una solicitud de diagrama que no dispone de generador específico queda diferida con su motivo. En ambos casos, la revisión del contenido sigue a cargo del autor.

Un agente puede presentar una propuesta independiente, informar que no hay cambios de texto o declarar que la tarea está bloqueada. En los tres casos puede adjuntar solicitudes respaldadas por fuentes. Si la evidencia es esencial, registrar la necesidad mantiene visible el bloqueo. El identificador permite consultar la resolución y retomar el capítulo cuando se dispone de material suficiente.

## Revisión y publicación

En el flujo orientado a módulos, la extracción de fuentes precede a la reconstrucción de un borrador y su auditoría. En el flujo por documento, el cambio propuesto se contrasta con la base y se limita al archivo seleccionado. El administrador de revisión conserva la propuesta y su historial. Si cambian sus dependencias, la propuesta debe comprobarse de nuevo antes de publicarse.

Las fuentes de los diagramas se conservan como Mermaid. Durante la construcción de la tesis se preparan copias temporales de los capítulos, se renderizan las figuras y se integran con Pandoc. Las mediciones y los gráficos calculados se generan bajo `output/`. Esta separación permite revisar el texto y las fuentes visuales con Git y reconstruir los productos de presentación.

## Límites de la automatización

La coincidencia de una huella permite comprobar que se consultó la misma versión de una fuente. Decidir si el texto explica correctamente esa fuente requiere una evaluación adicional. Del mismo modo, que una figura se pueda renderizar deja abierta la cuestión de si representa la colaboración adecuada entre componentes. El proceso conserva esas decisiones para la revisión humana y evita publicar automáticamente las respuestas de un agente.
