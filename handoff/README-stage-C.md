# Etapa C — correcciones 0047f–0047h

Base inspeccionada: `PascalUser/FLC-IEC61131-7`, rama `feature/refactoring`, con 0047e publicado. Se conservan las modificaciones manuales del autor en `doc/modules/parser.md` y en `doc/diagrams/`. No se modifica GitHub, ni se renumeran las etapas D y E.

## Patches y alcance

- **0047f**: política de diagramas externos, solicitudes orientadas a preguntas de diseño, auditoría estructural del Markdown post-patch en repositorio Git temporal, detección de referencias de paquete/tipo obsoletas, etiqueta/ruta discordante y Mermaid incrustado. El informe de agente requiere revisión humana incluso si no hay bloqueadores.
- **0047g**: catálogo `output/diagram_catalogs/<module>.json`, generador de jerarquía de paquetes a partir de imports, generador acotado del Composite de inicializaciones de Parser, artefactos externos con hashes, patch independiente de publicación. Se reutilizan bytes idénticos en `doc/diagrams/`; los diagramas existentes no reproducidos se listan para revisión, no se certifican. El borrador no incrusta Mermaid ni enlaza un candidato aún no publicado. Solicitudes no soportadas quedan DEFERRED; un artefacto FULFILLED puede seguir pendiente de publicación. El Composite no demuestra rendimiento. Las comprobaciones léxicas son deliberadamente estrechas; un cambio de implementación puede diferir la solicitud.
- **0047h**: reejecuta resolución/reconstrucción después de nuevas solicitudes del agente; audita la propuesta de esta ejecución, no una propuesta vieja de output. Escribe `output/document_audits/<module>.agent.json`. El fallo estructural bloquea `docs_audit_<module>`; una propuesta válida sigue requiriendo revisión. Las propuestas de OpenCode y reconstrucción determinista son alternativas sobre la base actual, no patches acumulativos.

## Instalación

Desde la raíz de la rama publicada, extraer este directorio dentro de `handoff/`, revisar `git status --short`, y comprobar/aplicar en orden. No usar `--unidiff-zero` ni `--reject` para forzar contextos.

```sh
for patch in handoff/stage-c-patches/0047{f,g,h}-*.patch; do
  git apply --check --whitespace=error "$patch" || break
  git apply --whitespace=error "$patch" || break
done

git diff --check
docker compose exec -u devuser docs python3 -m unittest discover -s scripts/tests -q
```

Si hay un error de contexto, detenerse. No continuar con el siguiente patch sin reconciliar el anterior.

## Smoke sin tokens

```sh
docker compose exec -u devuser docs python3 run_all_agents.py \
  --source-first-docs --modules parser \
  --only module_evidence_parser,docs_source_first_parser,docs_audit_parser \
  --skip-opencode --skip-thesis \
  --state-file output/harness_parser_stage_c_offline.json
```

Opcionalmente, para probar explícitamente el resolvedor Composite sin esperar que el agente lo solicite, copiar `handoff/stage-c-patches/parser-composite-request.json` a `output/parser-composite-request.json` en el host y registrar:

```sh
docker compose exec -u devuser docs python3 scripts/evidence_requests.py register --input output/parser-composite-request.json
```

Repetir el smoke offline. Este caso es una solicitud manual del revisor, no una solicitud originada por OpenCode. Revisar el catálogo y la propuesta `output/proposed_patches/diagram_parser_initialization_composite.patch`. No aplicarla sin verificar Mermaid y código. Tras aprobar y aplicar solo ese patch, repetir el smoke para que el catálogo pueda reconocer el artefacto publicado y el borrador lo enlace.

## Smoke real

```sh
docker compose exec -u devuser docs python3 run_all_agents.py \
  --source-first-docs --modules parser \
  --only module_evidence_parser,docs_source_first_parser,docs_update_parser,docs_audit_parser \
  --resume-agent-sessions \
  --agent-session-dir output/agent_sessions/parser_stage_c_0047h \
  --opencode-model opencode/flint-40b-free \
  --skip-thesis --state-file output/harness_parser_stage_c_live.json
```

No `--resume` del manifiesto. No reparación automática con una segunda llamada al modelo. Revisar los informes:

- `output/diagram_catalogs/parser.json`
- `output/source_first_harness/parser.json`
- `output/document_audits/parser.json`
- `output/document_audits/parser.agent.json` (solo si se auditó un resultado actual del agente)
- `output/document_drafts/parser.comparison.json`
- `output/harness_parser_stage_c_live.json`
- Los patches de esta ejecución bajo `output/proposed_patches/`.

`REVIEW_REQUIRED` es normal; `BLOCKED` o `FAILED` requiere resolver el hallazgo. No confundir `SUCCEEDED` de OpenCode con aprobación del contenido. Un resultado NO_CHANGES no limpia diagramas inline históricos. No borrar registros o sesiones antiguas para ocultar evidencia obsoleta: una solicitud FULFILLED antigua incompatible con la nueva versión del generador puede bloquear el rebuild y requerir migración explícita.

## Validación y límites

Los tres patches pasaron `git apply --check --whitespace=error` y aplicación secuencial sobre un repositorio temporal reconstruido con los contextos de los archivos publicados. Cuatro tests estructurales se ejecutaron con el nuevo código, el scanner Java reproducido de GitHub y un stub de las funciones de escritura no invocadas. El quinto test (finalización del orquestador) está incluido para ejecutar en la suite real. Los módulos y tests nuevos pasaron py_compile. No se pudo clonar el repositorio completo en el entorno de ejecución (DNS), por lo que no se comprobó la aplicación sobre todo el checkout, la suite completa, Mermaid renderizado ni OpenCode real. El generador específico Composite verifica patrones léxicos, no un AST Java completo ni semántica general. No se automatiza una segunda llamada al agente por cada solicitud ni se convierte un diagrama en prueba de escalabilidad de rendimiento. La aceptación final de etapa C depende de la prueba local y de la revisión del autor.
