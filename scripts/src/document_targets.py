"""Explicit Markdown target allowlist shared by the Harness and review backend.

Registration describes a document; it does not authorize an agent invocation,
proposal application or publication. Only legacy_module targets currently have
an implemented source-first review pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True)
class DocumentTarget:
    target_id: str
    path: Path
    category: str
    evidence_profile: str
    agent: str | None
    supports_rebuild: bool = False
    legacy_module: str | None = None


# Preserve legacy module ordering and identifiers used by review fingerprints.
_LEGACY_MODULES = ('parser', 'lexer', 'ast', 'generator', 'repository')
_MODULES = _LEGACY_MODULES + ('compiler', 'codegen', 'lowering', 'simulation', 'utils')
_THESIS_CHAPTERS = (
    '00-portada', '01-introduccion', '02-marco-teorico',
    '03-arquitectura-planificada-vs-implementada', '04-arquitectura-implementada',
    '04.1-arbol-sintaxis-ruleblock', '04.2-lowering', '04.3-generacion-codigo',
    '04.4-simulacion', '04.5-pipeline-compilador', '05-analisis-lexico',
    '06-analisis-sintactico', '07-mantenibilidad', '08-testing', '09-harness',
    '10-resultados', '11-conclusiones', '12-bibliografia',
)

_TARGETS = (
    DocumentTarget('readme', Path('README.md'), 'project', 'repository', 'readme-writer'),
    DocumentTarget('harness', Path('doc/HARNESS.md'), 'harness', 'harness', 'harness-documenter'),
    DocumentTarget('harness-environment', Path('doc/HARNESS_ENVIRONMENT.md'), 'harness', 'harness', 'harness-documenter'),
    DocumentTarget('harness-review', Path('doc/HARNESS_REVIEW.md'), 'harness', 'harness', 'harness-documenter'),
    DocumentTarget('agent-session-continuation', Path('doc/agent-session-continuation.md'), 'harness', 'harness', 'harness-documenter'),
    DocumentTarget('patch-protocol', Path('doc/PATCH_PROTOCOL.md'), 'policy', 'harness', None),
    DocumentTarget('test-protocol', Path('doc/TEST_PROTOCOL.md'), 'policy', 'harness', None),
    *(DocumentTarget(module, Path('doc/modules') / f'{module}.md', 'module', 'module',
                     'doc-writer', supports_rebuild=module in _LEGACY_MODULES,
                     legacy_module=module if module in _LEGACY_MODULES else None)
      for module in _MODULES),
    *(DocumentTarget(f'thesis-{chapter}', Path('doc/thesis') / f'{chapter}.md',
                     'thesis', 'thesis',
                     None if chapter in {'00-portada', '12-bibliografia'} else 'thesis-writer')
      for chapter in _THESIS_CHAPTERS),
)

# Fail at import if a future registry edit introduces an ambiguous identity.
if (len({item.target_id for item in _TARGETS}) != len(_TARGETS)
        or len({item.path for item in _TARGETS}) != len(_TARGETS)):
    raise ValueError('Duplicate document target ID or path')

DOCUMENT_TARGETS = MappingProxyType({item.target_id: item for item in _TARGETS})
REVIEW_MODULES = tuple(item.legacy_module for item in _TARGETS if item.legacy_module is not None)


def get_document_target(target_id: str) -> DocumentTarget:
    """Resolve exact registered IDs; never accept paths or aliases."""
    if not isinstance(target_id, str) or target_id not in DOCUMENT_TARGETS:
        raise ValueError('Unsupported document target')
    return DOCUMENT_TARGETS[target_id]


def module_document_path(module: str) -> str:
    """Resolve only the existing reviewable module scope, not all module docs."""
    if module not in REVIEW_MODULES:
        raise ValueError('Unsupported module')
    return get_document_target(module).path.as_posix()


def registered_document_paths(root: Path) -> list[Path]:
    """Return existing registered Markdown files; reject symlink traversal.

    Missing documents are omitted (also supports partial test workspaces).
    Unregistered Markdown, generated artifacts and agent policies are never
    discovered implicitly. Unsafe registered paths fail closed.
    """
    root = Path(root)
    paths = []
    for target in _TARGETS:
        current = root
        for part in target.path.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError(f'Unsafe document target symlink: {target.path.as_posix()}')
        if current.is_file():
            paths.append(current)
        elif current.exists():
            raise ValueError(f'Document target is not a file: {target.path.as_posix()}')
    return sorted(paths)
