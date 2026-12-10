# HARNESS de documentación

## Propósito

El HARNESS apoya el mantenimiento de la documentación técnica del compilador FLC. Su diseño separa la extracción reproducible de hechos, la elaboración de propuestas por agentes, las comprobaciones independientes y las decisiones del autor. La documentación existente no constituye por sí sola evidencia de la implementación.

## Fuentes y evidencia

El código Java, las especificaciones Bison y JFlex, las pruebas y la configuración de construcción proporcionan las fuentes de implementación. El inventario de cada módulo registra paquetes, tipos, rutas y relaciones observables. Una relación derivada de una importación no prueba una llamada en tiempo de ejecución; una prueba asociada no demuestra cobertura ni resultados satisfactorios.

Las solicitudes de evidencia permiten plantear mediciones, diagramas o correcciones a generadores sin inventar datos. Los resolutores deterministas vinculan las solicitudes con las fuentes actuales. Si una medición no puede obtenerse con un método verificable, queda pendiente o bloqueada.

## Flujo de reconstrucción y revisión

El modo `--source-first-docs` de `run_all_agents.py` permite seleccionar módulos y etapas. Para Parser, el flujo extrae el inventario, resuelve solicitudes, prepara un catálogo de diagramas, reconstruye un borrador y lo audita. Opcionalmente, el agente propone cambios y nuevas solicitudes; una auditoría posterior examina los resultados. El documento anterior se utiliza para identificar posibles pérdidas después de construir el borrador determinista, no para justificar sus afirmaciones.

La interfaz local Review Manager permite inspeccionar evidencias y propuestas, editar su resultado, registrar una aprobación o rechazo y publicar explícitamente. Los Mermaid publicados residen en `doc/diagrams/`; las constancias de aprobación vinculan su contenido con una huella de las fuentes. La aprobación de una propuesta no equivale a su publicación, y una publicación no equivale a un commit. El autor mantiene el control de Git.

El registro explícito de documentos permite seleccionar objetivos mediante `--documents`, entre ellos el README, las guías del HARNESS y capítulos de la tesis. Cada objetivo utiliza un perfil de evidencia que delimita archivos de texto versionados y registra huellas de su contenido actual. Una propuesta de agente se materializa en un repositorio Git temporal y se audita sin modificar el original. El registro de propuesta vincula la ejecución, el objetivo, la evidencia, el patch y el candidato. Una nueva ejecución con agente invalida el registro anterior; una propuesta obsoleta no queda habilitada para publicación. La interfaz documental mantiene la edición manual, la aprobación explícita y la comprobación de vigencia, sin sustituir el flujo de módulos y diagramas.

## Agentes y control de ejecución

Los agentes y comandos se definen en `opencode.json`. Sus funciones incluyen documentación de módulos, diagramas, estadísticas, README, tesis, validación y Javadoc. La política de cambios exige propuestas revisables en lugar de ediciones directas. El orquestador registra estados, resultados y propuestas; permite ejecutar etapas deterministas sin realizar llamadas a modelos.

La reanudación de etapas y la continuación de sesiones de agentes son mecanismos diferentes. Los checkpoints y la base de sesiones de OpenCode permiten continuar tareas bajo condiciones verificables; la disponibilidad de modelos, las cuotas y la respuesta del proveedor no están garantizadas.

Las ejecuciones utilizan límites temporales por proceso externo, registros incrementales de actividad y manifiestos persistentes por ejecución. El bloqueo del espacio de trabajo evita la concurrencia entre el orquestador y las operaciones de revisión supervisadas. La cancelación cooperativa y los estados de tiempo agotado e interrupción permiten distinguir fallos de ejecución de resultados sujetos a revisión. Estos mecanismos no prueban la actividad de un proveedor durante el silencio, no revierten cambios publicados y no garantizan la recuperación después de una terminación abrupta. Las pruebas de aceptación offline utilizan una copia aislada del repositorio; los escenarios de agentes simulados no acreditan disponibilidad real del proveedor ni corrección semántica de los documentos.

## Artefactos y compilación

Las fuentes de documentación y los Mermaid persistentes se versionan. Los inventarios, gráficos calculados, contexto de síntesis, propuestas y registros de ejecución se generan bajo `output/`. Los gráficos estadísticos utilizan mediciones verificables; la cobertura de líneas requiere un informe JaCoCo disponible y su presencia no certifica la ejecución reciente de las pruebas.

La construcción mediante `scripts/build_thesis.sh` regenera las estadísticas, prepara copias temporales de los capítulos, renderiza las referencias Mermaid y utiliza Pandoc para generar `output/Tesis.docx`. No modifica las fuentes de los capítulos ni los Mermaid durante la compilación. Los PNG renderizados no se incorporan al repositorio.

La guía y los capítulos se contrastan con el sistema de construcción declarado en `pom.xml`. La validación editorial identifica instrucciones de construcción obsoletas y patrones de diagramas en texto. El registro de evidencia permite pedir al responsable una vista más acotada cuando una figura pierde legibilidad al reducirla. El autor evalúa si la nueva vista conserva las relaciones necesarias antes de publicarla.

## Alcance y limitaciones

El HARNESS facilita la trazabilidad entre el código, las evidencias y la documentación durante el desarrollo iterativo. La aplicabilidad de un patch, la ejecución de una etapa, la validación sintáctica de Mermaid y la compilación de la tesis son comprobaciones distintas. Ninguna demuestra por sí sola la corrección semántica de una explicación ni una mejora de mantenibilidad. Las afirmaciones no verificadas requieren evidencia adicional o revisión humana.

La guía operativa `doc/HARNESS.md` y las guías de entorno y revisión describen los comandos y procedimientos de uso. El funcionamiento de los agentes depende de la configuración y de los servicios externos disponibles.
