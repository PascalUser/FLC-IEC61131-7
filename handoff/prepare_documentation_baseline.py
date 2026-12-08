#!/usr/bin/env python3
"""Generate, never apply, a source-first documentation baseline patch.

Run in the FLC repository. Uses the existing Java declaration scanner and
current working-tree bytes, not archived statistics or LLM output.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import textwrap
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

OUT = Path('output/documentation_baseline')
FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})([^\r\n]*)$')
FIGURE = re.compile(r'^ {0,3}(!?)\[((?:\\.|[^]\\])+)]\((<[^>]+>|[^()\s]+)(?:[ \t]+(?:"[^"]*"|\'[^\']*\'))?\)[ \t]*$')
SAFE_NAME = re.compile(r'[A-Za-z0-9_./-]+\Z')
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg'}
CANONICAL = ('lexer', 'parser', 'ast', 'generator', 'repository')
TITLES = {'lexer': 'Lexical Analyzer', 'parser': 'Parser', 'ast': 'Abstract Syntax Tree',
          'generator': 'Code Generation Module', 'repository': 'Repository',
          'compiler': 'Compiler Entry Points', 'codegen': 'Code Generator',
          'lowering': 'Lowering', 'simulation': 'Simulation Test Support',
          'utils': 'Repository Compatibility Reference'}
PREFIXES = {
    'lexer': ('compiler.lexer',), 'parser': ('compiler.parser',),
    'ast': ('compiler.ast',), 'generator': ('compiler.generator',),
    'repository': ('compiler.repository',), 'compiler': ('compiler', 'api', ''),
    'codegen': ('compiler.generator',), 'lowering': ('compiler.generator.lowers',),
    'simulation': ('utils.simulation', 'system.simulation'),
}
KEY_FILES = {
    'lexer': ['compiler/lexer/Lexer.flex', 'compiler/lexer/Lexer.java'],
    'parser': ['compiler/parser/Parser.y', 'compiler/parser/Parser.java',
               'compiler/parser/initializations/Initialization.java',
               'compiler/parser/initializations/nodes/StructInitialization.java',
               'compiler/parser/initializations/nodes/RepeatedInitialization.java',
               'compiler/parser/publishers/Publisher.java'],
    'ast': ['compiler/ast/AbstractSyntaxTree.java'],
    'generator': ['compiler/generator/ControllerModel.java', 'compiler/generator/CodeGenerator.java',
                  'compiler/generator/lowers/ControllerLower.java'],
    'codegen': ['compiler/generator/ControllerModel.java', 'compiler/generator/CodeGenerator.java'],
    'lowering': ['compiler/generator/lowers/ControllerLower.java', 'compiler/generator/lowers/Lower.java'],
    'repository': ['compiler/repository/SymbolTable.java', 'compiler/repository/LexemeInfo.java',
                   'compiler/repository/DiagnosticsHandler.java'],
    'compiler': ['Main.java', 'api/Application.java', 'compiler/FlcCompiler.java', 'compiler/GeneratedFile.java'],
    'simulation': ['utils/simulation/ReferenceSimulator.java', 'utils/simulation/QuantizedSimulator.java',
                   'system/simulation/ControllerSimulationIT.java'],
}
# Narrow facts checked against literal declarations/calls in the live files.
# If a witness changes, omit its claim rather than infer a replacement.
FACTS = {
    'lexer': [('src/main/java/compiler/lexer/Lexer.flex', ['%class Lexer', 'import compiler.parser.Parser;'],
               'The JFlex specification declares Lexer and imports the Parser class.')],
    'parser': [('src/main/java/compiler/parser/Parser.y', ['%language "Java"', '%define api.parser.class {Parser}', '%define api.package {compiler.parser}', 'import compiler.repository.SymbolTable;'],
                'The Bison grammar declares the Java Parser in compiler.parser and imports the shared symbol table.')],
    'ast': [('src/main/java/compiler/ast/AbstractSyntaxTree.java', ['extends AbstractAstNode', 'List<RuleBlockNode> ruleBlocks'],
             'AbstractSyntaxTree extends AbstractAstNode and accepts a list of rule-block nodes.')],
    'repository': [('src/main/java/compiler/repository/SymbolTable.java', ['LexemeInfo get(String lexeme)', 'LexemeInfo put(String lexeme, LexemeInfo info)'],
                    'SymbolTable exposes lookup and insertion of LexemeInfo by lexeme.')],
    'lowering': [('src/main/java/compiler/generator/lowers/ControllerLower.java', ['implements Lower<ControllerModel>', 'Optional<ControllerModel> adapt()'],
                  'ControllerLower implements the lowering contract for ControllerModel and exposes adapt().')],
    'codegen': [('src/main/java/compiler/generator/CodeGenerator.java', ['CodeGenerator(final ControllerModel model)', 'String generateCpp()', 'String generateHeader()', 'String generateTestBench('],
                 'CodeGenerator accepts a ControllerModel and exposes C++ implementation, header and test-bench generation methods.')],
    'compiler': [('src/main/java/compiler/FlcCompiler.java', ['List<GeneratedFile> compile()', 'parser.parse()', 'ControllerLower.newInstance(symbolTable, root, diagnostics).adapt()', 'generator.generateCpp()', 'generator.generateHeader()', 'generator.generateTestBench('],
                  'FlcCompiler.compile invokes parsing, controller lowering and code generation, returning generated files.')],
    'simulation': [('src/test/java/utils/simulation/ReferenceSimulator.java', ['ReferenceSimulator(final ControllerModel model)', 'double[] evaluate(final double... inputs)'],
                    'ReferenceSimulator accepts a ControllerModel and exposes evaluation of double inputs.'),
                   ('src/test/java/utils/simulation/QuantizedSimulator.java', ['QuantizedSimulator(final ControllerModel model)', 'OptionalInt[] evaluate(final int... inputs)'],
                    'QuantizedSimulator accepts a ControllerModel and exposes evaluation of integer inputs.')],
}
FACTS['generator'] = FACTS['codegen'] + FACTS['lowering']

# Candidate references only; names do not certify semantics. Explicitly scoped
# to the current repository's documented diagram topics, not all catalog files.
DIAGRAMS = {
    'lexer': ['lexer_package_flowchart', 'lexer_class_diagram', 'lexer_intervals_object', 'lexer_parser_sequence'],
    'parser': ['parser_package_flowchart', 'parser_class_diagram_facades', 'parser_class_diagram_initializations',
               'parser_class_diagram_initializations_hierarchy', 'parser_class_diagram_initialization_composite',
               'parser_evidence_initialization_composite', 'parser_class_diagram_metadata',
               'parser_class_diagram_publishers', 'parser_class_diagram_semantics', 'parser_class_diagram_utils',
               'parser_sequence_diagram_lexer', 'publisher_sequence', 'symboltable_storage'],
    'ast': ['ast_package_flowchart', 'ast_class_diagram', 'ast_construction_sequence'],
    'codegen': ['codegen_package_flowchart', 'codegen_class_diagram', 'codegen_controller_sequence'],
    'lowering': ['lowering_package_flowchart', 'lowering_class_diagram', 'lowering_controller_sequence'],
    'repository': ['package_dependencies', 'utils_class_diagram', 'symboltable_storage', 'diagnostics_hierarchy'],
    'compiler': ['compiler_package_flowchart', 'compiler_class_diagram', 'compiler_pipeline_sequence'],
    'simulation': ['simulation_package_flowchart', 'simulation_class_diagram', 'simulation_comparison_sequence'],
}
DIAGRAMS['generator'] = DIAGRAMS['codegen'] + DIAGRAMS['lowering']
CHARTS = {
    'lexer': ['transformer_chain_lengths', 'diagnostics_error_vs_warning'],
    'parser': ['parser_grammar_stats'], 'ast': ['ast_node_distribution'],
    'generator': ['lowering_overview'], 'codegen': [], 'lowering': ['lowering_overview'],
    'repository': ['enum_sizes', 'symboltable_type_distribution', 'lexemeinfo_field_population',
                   'diagnostics_error_vs_warning'], 'compiler': ['general_statistics'], 'simulation': [],
}
GLOBAL_CHARTS = ['loc_per_module', 'package_coupling', 'cyclomatic_complexity', 'test_coverage']


def git(root, *args, data=None):
    result = subprocess.run(['git', *args], cwd=root, input=data, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf-8', 'replace').strip() or 'Git failed')
    return result.stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe(root, rel):
    rel = Path(rel)
    if rel.is_absolute() or '..' in rel.parts:
        raise ValueError(f'Unsafe path: {rel}')
    current = root
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f'Symlink not supported: {rel}')
    return current


def read(root, rel):
    return safe(root, rel).read_bytes().decode('utf-8')


def lines(s):
    parts = s.split('\n')
    return [x + '\n' for x in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def diff_file(rel, old, new):
    if old == new:
        return ''
    name = Path(rel).as_posix()
    if not SAFE_NAME.fullmatch(name):
        raise ValueError(f'Unsupported diff path: {name}')
    result = [f'diff --git a/{name} b/{name}\n']
    if old is None:
        result.append('new file mode 100644\n')
    for line in difflib.unified_diff(lines(old or ''), lines(new),
                                    '/dev/null' if old is None else 'a/' + name,
                                    'b/' + name, n=3):
        result.append(line if line.endswith('\n') else line + '\n\\ No newline at end of file\n')
    return ''.join(result)


def link(document, target, label=None):
    target = Path(target)
    label = (label or target.name).replace('\\', '\\\\').replace('[', r'\[').replace(']', r'\]')
    return f'[{label}]({quote(os.path.relpath(target, Path(document).parent), safe="/.-_")})'


def normalized(code):
    return textwrap.dedent(code.replace('\r\n', '\n').strip('\n')).strip('\n')


def assets(root):
    diagrams = {}
    for file in sorted(safe(root, 'doc/diagrams').glob('*.mmd')):
        rel = file.relative_to(root).as_posix()
        raw = read(root, rel)
        diagrams[rel] = {'normalized': normalized(raw), 'sha256': sha(raw.encode()),
                         'legacy_md5': hashlib.md5(raw.strip().encode(), usedforsecurity=False).hexdigest()[:8]}
    images = {file.relative_to(root).as_posix() for file in safe(root, 'doc/assets').rglob('*')
              if file.is_file() and file.suffix.lower() in IMAGE_SUFFIXES
              and safe(root, file.relative_to(root)).is_file()}
    return diagrams, images


def resolve_local(root, document, destination):
    url = urlsplit(destination.removeprefix('<').removesuffix('>'))
    raw = unquote(url.path)
    if url.scheme or url.netloc or url.query or url.fragment or raw.startswith('/') or '\\' in raw or '\x00' in raw:
        return None
    current = Path(document).parent
    for part in Path(raw).parts:
        if part == '..' and current == Path('.'):
            return None
        current = current.parent if part == '..' else current / part
        if current.is_absolute() or '..' in current.parts:
            return None
        safe(root, current)
    return current.as_posix()


def transform_figures(root, document, content, diagrams, images, report, *, thesis=False, allow_legacy_hash=False):
    """Only standalone links and closed top-level Mermaid fences. Preserve examples."""
    original = lines(content)
    result = []
    opened = None
    heading = 'Diagram'
    yaml = bool(original and original[0].strip() == '---' and
                any(l.strip() in {'---', '...'} for l in original[1:]))
    comment = False
    for idx, line in enumerate(original):
        stripped = line.rstrip('\r\n')
        if yaml:
            result.append(line)
            if idx > 0 and stripped.strip() in {'---', '...'}:
                yaml = False
            continue
        m = FENCE.fullmatch(stripped)
        if opened is not None:
            start, marker, mermaid, caption = opened
            if m and m[1][0] == marker[0] and len(m[1]) >= len(marker) and not m[2].strip():
                if mermaid:
                    code = ''.join(original[start+1:idx])
                    matches = [p for p, d in diagrams.items() if normalized(code) and d['normalized'] == normalized(code)]
                    event = {'document': document, 'line': start+1, 'kind': 'mermaid',
                             'sha256': sha(code.encode()), 'candidates': matches}
                    if len(matches) == 1:
                        result.append(link(document, matches[0], caption) + ('\n' if line.endswith('\n') else ''))
                        event.update(status='EXACT_MATCH', target=matches[0])
                    else:
                        result.extend(original[start:idx+1])
                        event['status'] = 'AMBIGUOUS' if matches else 'NO_EXACT_MATCH'
                    report.append(event)
                else:
                    result.append(line)
                opened = None
            elif not mermaid:
                result.append(line)
            continue
        if comment or '<!--' in stripped:
            comment = (stripped.rfind('<!--') > stripped.rfind('-->') if '<!--' in stripped else '-->' not in stripped)
            result.append(line)
            continue
        if m and (m[1][0] != '`' or '`' not in m[2]):
            words = m[2].strip().split(maxsplit=1)
            mermaid = bool(words and words[0].lower() == 'mermaid')
            opened = (idx, m[1], mermaid, heading)
            if not mermaid:
                result.append(line)
            continue
        h = re.match(r'^#{1,6}\s+(.+?)\s*#*\s*$', stripped)
        if h:
            heading = h[1]
        f = FIGURE.fullmatch(stripped)
        if f:
            dest = resolve_local(root, document, f[3])
            if dest and (dest.startswith('doc/assets/') or dest.startswith('doc/diagrams/')):
                event = {'document': document, 'line': idx+1, 'kind': 'asset_link', 'target': dest}
                if dest in diagrams:
                    if f[1]:
                        result.append(f'[{f[2]}]({quote(os.path.relpath(dest, Path(document).parent), safe="/.-_")})' + ('\n' if line.endswith('\n') else ''))
                        event['status'] = 'EXTERNALIZED'
                    else:
                        result.append(line)
                        event['status'] = 'EXISTING_REFERENCE'
                    report.append(event)
                    continue
                if dest in images:
                    legacy = re.fullmatch(r'doc/assets/rendered_diagrams/diagram_([0-9a-f]{8})\.png', dest)
                    matches = [p for p, d in diagrams.items() if legacy and d['legacy_md5'] == legacy[1]]
                    if legacy:
                        event['candidates'] = matches
                        if len(matches) == 1 and allow_legacy_hash:
                            event.update(status='LEGACY_HASH_MATCH_REVIEW', original=dest, target=matches[0])
                            dest = matches[0]
                        else:
                            event['status'] = 'LEGACY_PNG_REVIEW'
                    else:
                        event['status'] = 'ASSET_REFERENCE'
                    # Plain links are expanded by the patched thesis builder.
                    if f[1] or dest != event.get('original', dest):
                        # Preserve original caption escapes, rather than re-escape.
                        result.append(f'[{f[2]}]({quote(os.path.relpath(dest, Path(document).parent), safe="/.-_")})' + ('\n' if line.endswith('\n') else ''))
                    else:
                        result.append(line)
                    report.append(event)
                    continue
                if Path(dest).suffix.lower() in IMAGE_SUFFIXES | {'.mmd'}:
                    event['status'] = 'MISSING_REFERENCE'
                    report.append(event)
        result.append(line)
    if opened and opened[2]:
        result.extend(original[opened[0]:])
        report.append({'document': document, 'line': opened[0]+1, 'kind': 'mermaid', 'status': 'UNCLOSED_FENCE'})
    return ''.join(result)


def load_scanner(root):
    # This is the repository's existing lexical scanner, intentionally reused.
    path = safe(root, 'scripts/extract_architecture.py')
    spec = importlib.util.spec_from_file_location('_baseline_extract_architecture', path)
    if spec is None or spec.loader is None:
        raise ValueError('Architecture scanner unavailable')
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    return scanner


def in_prefix(package, prefix):
    return package == prefix or bool(prefix and package.startswith(prefix + '.'))


def module_records(name, prod, tests):
    rows = tests if name == 'simulation' else prod
    prefixes = PREFIXES[name]
    if name == 'compiler':
        return [r for r in rows if r['package'] in prefixes]
    selected = [r for r in rows if any(in_prefix(r['package'], p) for p in prefixes)]
    if name == 'codegen':
        selected = [r for r in selected if not in_prefix(r['package'], 'compiler.generator.lowers')]
    return selected


def related_tests(name, tests):
    prefixes = PREFIXES[name]
    found = []
    for r in tests:
        # Package-name association and explicit import only; not coverage.
        if name == 'compiler':
            match = any(i['name'] in {'compiler.FlcCompiler', 'compiler.GeneratedFile', 'api.Application'} for i in r['imports'])
        else:
            match = any(in_prefix(i['name'], p) for i in r['imports'] for p in prefixes)
            if name == 'codegen':
                match = any(in_prefix(i['name'], 'compiler.generator') and not in_prefix(i['name'], 'compiler.generator.lowers') for i in r['imports'])
        if match:
            found.append(r)
    return found


def module_doc(root, name, document, prod, tests, diagrams, images, old, events):
    title = TITLES[name]
    if name == 'utils':
        if old:
            local = []
            transform_figures(root, document, old, diagrams, images, local)
            for event in local:
                event['disposition'] = 'legacy repository document replaced by compatibility reference; original preserved in patch'
            events.extend(local)
        return ('# Repository Compatibility Reference\n\n'
                'The current production package is `compiler.repository`. '
                'This filename is retained for existing documentation links.\n\n'
                'See [Repository](repository.md) for the source inventory and diagram/chart references.\n')
    rows = module_records(name, prod, tests)
    if not rows:
        raise ValueError(f'No Java declarations found for {name}; refusing to replace its document')
    scope = 'test' if name == 'simulation' else 'production'
    out = [f'# {title}', '', '## Scope', '',
           f'Source inventory of {scope} Java declarations in ' + ', '.join(f'`{p or "default package"}`' for p in sorted({r['package'] for r in rows})) + '.',
           'This is a minimal source-first baseline, not a complete semantic or architectural review.', '']
    verified = []
    for source, witnesses, statement in FACTS.get(name, []):
        if safe(root, source).is_file():
            code = read(root, source)
            if source.endswith('.java'):
                code = load_scanner(root).without_comments_and_literals(code)
            if all(witness in code for witness in witnesses):
                verified.append(statement + ' Source: ' + link(document, source) + '.')
    if verified:
        out += ['## Purpose', ''] + verified + ['']
    if name == 'simulation':
        out += ['Simulation sources listed here belong to `src/test/java/`, not a production compiler package.', '']
    if name in ('codegen', 'lowering'):
        out += ['This is a focused view of the [generator module](generator.md).', '']
    if name == 'generator':
        out += ['Focused views: [Code generation](codegen.md) and [Lowering](lowering.md).', '']
    groups = defaultdict(list)
    for r in rows:
        groups[r['package']].append(r)
    out += ['## Source Packages', '', '| Declared package | Java source files |', '|---|---:|']
    for package, group in sorted(groups.items()):
        out.append(f'| `{package or "default package"}` | {len(group)} |')
    out += ['', f'Total: {len(rows)} Java source files in this scope, excluding package and module descriptors. Generated Java files are included if present.', '', '## Key Sources', '']
    prefix = 'src/test/java/' if name == 'simulation' else 'src/main/java/'
    chosen = [prefix + f for f in KEY_FILES.get(name, []) if safe(root, prefix + f).is_file()]
    for path in chosen:
        out.append('- ' + link(document, path, Path(path).name) + ' — `' + path + '`')
    if not chosen:
        out.append('See the declaration inventory below.')
    out += ['', '## Declaration Inventory', '', '| Source file | Declared top-level types |', '|---|---|']
    for r in sorted(rows, key=lambda r:r['path']):
        path = r['path']
        types = ', '.join(f'`{t["name"]}` ({t["kind"]})' for t in r['types']) or 'No top-level type detected'
        out.append(f'| {link(document, path, path.removeprefix(prefix))} | {types} |')
    if name != 'simulation':
        assoc = related_tests(name, tests)
        out += ['', '## Test Sources', '', 'The following test files explicitly import a type or package in this scope. Association is not evidence of execution or coverage.', '']
        out += ['- ' + link(document, r['path'], r['path'].removeprefix('src/test/java/')) for r in assoc] or ['No matching explicit imports were detected.']
    # Keep existing explicit references and exact matches, not old numeric claims.
    candidates = {'doc/diagrams/' + d + '.mmd' for d in DIAGRAMS.get(name, [])}
    charts = {'doc/assets/' + c + '.png' for c in CHARTS.get(name, []) + GLOBAL_CHARTS}
    if old:
        for p in diagrams:
            if re.search(r'(?<![\w.-])' + re.escape(Path(p).name) + r'(?![\w.-])', old):
                candidates.add(p)
        for p in images:
            if re.search(r'(?<![\w.-])' + re.escape(Path(p).name) + r'(?![\w.-])', old):
                charts.add(p)
        local = []
        transform_figures(root, document, old, diagrams, images, local)
        for event in local:
            if event['status'] == 'EXACT_MATCH':
                candidates.add(event['target'])
            if event['kind'] == 'mermaid':
                event['disposition'] = 'historical block replaced by source-first baseline; original preserved in patch'
            events.append(event)
    # A manually approved diagram may have a nonstandard filename.
    reviews = safe(root, f'doc/diagram_reviews/{name}')
    if reviews.is_dir():
        for review in sorted(reviews.glob('*.mmd.json')):
            data = json.loads(read(root, review.relative_to(root)))
            p = data.get('path')
            if isinstance(p, str) and p in diagrams:
                candidates.add(p)
    out += ['', '## Diagrams', '', 'Existing Mermaid sources relevant to this scope. References do not certify their semantic correctness or review status.', '']
    out += ['- ' + link(document, p) for p in sorted(candidates & diagrams.keys())] or ['No existing diagram candidate was found.']
    out += ['', '## Charts', '', 'Existing image artifacts only. Their provenance, freshness and quantitative claims must be verified separately; no values are imported into this baseline.', '']
    out += ['- ' + link(document, p) for p in sorted(charts & images)] or ['No existing chart candidate was found.']
    out += ['', '## Evidence Limits', '',
            '- The inventory is based on declared packages and lexical top-level type detection.',
            '- Runtime behavior, design-pattern claims, grammar coverage, performance and test coverage require independent evidence.',
            '- Existing diagram and chart references are candidates, not author approvals.', '']
    return '\n'.join(out)


def readme(root, old, diagrams):
    ns = {'m': 'http://maven.apache.org/POM/4.0.0'}
    pom = ET.fromstring(read(root, 'pom.xml'))
    artifact = pom.findtext('m:artifactId', namespaces=ns)
    version = pom.findtext('m:version', namespaces=ns)
    if not artifact or not version:
        raise ValueError('Cannot verify Maven artifact coordinates')
    out = ['# FLC IEC 61131-7 Compiler', '',
           'Compiler for Fuzzy Control Language (FCL). The source inventory below is the starting point for technical documentation; it does not claim full standard conformance.', '',
           '## Build and Test', '', 'See [pom.xml](pom.xml) for Maven build configuration and dependencies.', '']
    for key, title in [('maven.compiler.source', 'Java source level'), ('maven.compiler.target', 'Java target level'),
                       ('jflex.plugin.version', 'JFlex plugin version')]:
        value = pom.findtext('m:properties/m:' + key, namespaces=ns)
        if value:
            out.append(f'- {title}: `{value}`.')
    out += ['', '```bash', 'mvn clean verify', 'mvn test', 'mvn package', '```', '']
    for path, caption in [('src/main/java/compiler/parser/Parser.y', 'Parser specification'),
                          ('src/main/java/compiler/lexer/Lexer.flex', 'Lexer specification')]:
        if safe(root, path).is_file():
            out += [caption + ': ' + link('README.md', path) + '.', '']
    out += ['## Usage', '', '```bash', f'java -jar target/{artifact}-{version}.jar <program.fcl> [output-directory]', '```', '']
    entrypoints = [p for p in ['src/main/java/Main.java', 'src/main/java/api/Application.java', 'src/main/java/compiler/FlcCompiler.java'] if safe(root, p).is_file()]
    if entrypoints:
        out += ['Entry points: ' + ', '.join(link('README.md', p) for p in entrypoints) + '.', '']
    out += ['## Architecture', '']
    for p in ['doc/diagrams/compiler_package_flowchart.mmd', 'doc/diagrams/compiler_pipeline_sequence.mmd', 'doc/diagrams/package_dependencies.mmd']:
        if p in diagrams:
            out.append('- ' + link('README.md', p))
    out += ['', 'Diagram references require architectural review; they are not runtime proof.', '', '## Technical Documentation', '']
    for name in ('compiler', *CANONICAL, 'codegen', 'lowering', 'simulation', 'utils'):
        out.append('- ' + link('README.md', f'doc/modules/{name}.md', TITLES[name]))
    out += ['', '## Documentation Workflow', '', '- [HARNESS](doc/HARNESS.md)', '- [Review Manager](doc/HARNESS_REVIEW.md)', '- [Thesis chapters](doc/thesis/)', '- [Mermaid sources](doc/diagrams/)', '- [Image assets](doc/assets/)', '']
    # Preserve authorship from the existing document, not inferred from Git.
    authors = re.search(r'(?ms)^## Authors\s*\n(.*?)(?=^## |^\*\*\*\s*$|\Z)', old)
    if authors:
        out += ['## Authors', '', authors[1].strip(), '']
    return '\n'.join(out)


ASSET_HELPER = '''def asset_source(root: Path, chapter: Path, destination: str) -> Path | None:
    """Recognize standalone local image references under doc/assets/."""
    raw = destination.removeprefix("<").removesuffix(">")
    url = urlsplit(raw)
    decoded = unquote(url.path)
    if Path(decoded).suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}:
        return None
    if url.scheme or url.netloc or url.query or url.fragment or decoded.startswith("/") or "\\\\" in decoded or "\\x00" in decoded:
        return None
    relative = Path(os.path.normpath(str(chapter.parent.relative_to(root) / decoded)))
    if not relative.is_relative_to(Path("doc/assets")):
        return None
    current = chapter.parent
    for part in Path(decoded).parts:
        current = current.parent if part == ".." else current / part
        if not current.is_relative_to(root) or current.is_symlink():
            raise ValueError(f"Unsafe asset reference: {destination}")
    path = safe_path(root, relative)
    if not path.is_file():
        raise ValueError(f"Missing figure asset: {relative}")
    return path


'''


def patch_renderer(old):
    if 'def asset_source(' in old:
        # Existing implementation must expose the call too. Do not overwrite it.
        if 'asset_source(root, chapter, link[2])' not in old:
            raise ValueError('Existing asset_source needs manual integration')
        return old
    anchor = 'def prepare_chapter('
    call = "                    continue\n            except (ValueError, OSError, UnicodeError) as exc:"
    if old.count(anchor) != 1 or old.count(call) != 1 or 'def diagram_source(' not in old:
        raise ValueError('Expected 0047n thesis renderer not found; cannot safely add chart links')
    new = old.replace(anchor, ASSET_HELPER + anchor, 1).replace(call,
        '                    continue\n'
        '                asset = asset_source(root, chapter, link[2])\n'
        '                if asset is not None:\n'
        '                    result.append(line if stripped.lstrip().startswith("![") else f"![{link[1]}]({link[2]})\\n")\n'
        '                    continue\n'
        '            except (ValueError, OSError, UnicodeError) as exc:', 1)
    compile(new, 'render_mermaid.py', 'exec')
    return new


def patch_harness_doc(old, diagrams):
    start = '## Relational Diagrams — Mermaid'
    end = '## Synthesis Pipeline — Modules to Thesis/README'
    if old.count(start) != 1 or old.count(end) != 1 or old.index(start) > old.index(end):
        return old, False
    section = [start, '', 'Mermaid source files are stored in `doc/diagrams/`. Technical documents refer to them using Markdown links. The Review Manager registers author approvals separately from generated output.', '',
               'The following files exist; their presence alone does not certify their content.', '']
    section += ['- ' + link('doc/HARNESS.md', p) for p in sorted(diagrams)]
    section += ['', '## Thesis Compilation', '', '```bash', 'docker compose exec -u devuser docs bash scripts/build_thesis.sh', '```', '',
                'The builder reads chapters in alphabetical order, expands standalone Mermaid links and local figure links in staged copies, renders Mermaid to temporary PNG files, and compiles with Pandoc. Output: `output/Tesis.docx`.', '',
                'The source Markdown and Mermaid files are not rewritten. Missing Mermaid sources or recognized figure assets block preparation. Existing legacy PNGs remain usable until their Mermaid source is identified.', '', '']
    return old[:old.index(start)] + '\n'.join(section) + old[old.index(end):], True


def patch_thesis_harness(old):
    start = '## Flujo mermaid → PNG en tesis'
    if start not in old:
        return old
    at = old.index(start)
    match = re.search(r'(?m)^## ', old[at+len(start):])
    if not match:
        return old
    stop = at + len(start) + match.start()
    replacement = ('## Flujo mermaid → PNG en tesis\n\n'
                   'Los capítulos referencian los diagramas Mermaid de `doc/diagrams/` y los gráficos existentes de `doc/assets/`. '
                   'El constructor prepara copias temporales bajo `output/`, expande las referencias y renderiza los Mermaid con `mmdc`. '
                   'Pandoc compila esas copias con `config/pandoc/defaults.yaml` y produce `output/Tesis.docx`. '
                   'No se modifican los capítulos originales ni los Mermaid durante la compilación.\n\n')
    return old[:at] + replacement + old[stop:]


def build(root, allow_legacy_hash=False):
    root = root.resolve()
    scanner = load_scanner(root)
    prod = scanner.scan_source(root, Path('src/main/java'), 'production')
    tests = scanner.scan_source(root, Path('src/test/java'), 'test')
    diagrams, images = assets(root)
    tracked = sorted(set(git(root, 'ls-files', '-z').decode().split('\0')) - {''})
    md = [p for p in tracked if p.lower().endswith('.md')]
    report = {'schema_version': 1, 'auto_applied': False, 'working_tree': True,
              'head': git(root, 'rev-parse', 'HEAD').decode().strip(),
              'source_inventory': {'production_java_files': len(prod), 'test_java_files': len(tests),
                                   'scope': 'lexical declarations, excluding package/module descriptors'},
              'diagram_count': len(diagrams), 'image_count': len(images), 'changed_files': [],
              'documents': [], 'figure_events': [], 'limitations': [
                  'Module documents are deliberately rebuilt as minimal baselines; prior prose is not treated as source evidence.',
                  'Existing charts and diagrams are references only, not approvals or current measurements.',
                  'Thesis prose is preserved except for the explicitly outdated build description; no research claims are certified.',
                  'Unmatched or ambiguous thesis Mermaid blocks and missing references remain unchanged for manual review.',
                  'Legacy PNG hash matches are only candidates unless --map-legacy-hash is explicitly enabled.',
                  'Operational instructions, agent policies, handoff and test-resource documentation are not rewritten.' ]}
    source_paths = {r['path'] for r in prod + tests}
    for base in ('src/main/java', 'src/test/java'):
        source_paths.update(p.relative_to(root).as_posix() for p in safe(root, base).rglob('*') if p.is_file() and p.suffix in {'.y', '.flex'})
    source_hashes = [{'path': p, 'sha256': sha(safe(root, p).read_bytes())} for p in sorted(source_paths)]
    report['source_inventory']['snapshot_sha256'] = sha(json.dumps(source_hashes, sort_keys=True, separators=(',', ':')).encode())
    report['source_inventory']['files'] = source_hashes
    changes = {}
    def put(path, new):
        file = safe(root, path)
        old = read(root, path) if file.is_file() else None
        if new != old:
            changes[path] = (old, new)
    for name in TITLES:
        document = f'doc/modules/{name}.md'
        old = read(root, document) if safe(root, document).is_file() else None
        new = module_doc(root, name, document, prod, tests, diagrams, images, old, report['figure_events'])
        put(document, new)
        report['documents'].append({'path': document, 'action': 'SOURCE_BASELINE',
            'old_headings': re.findall(r'(?m)^#{1,6} +(.+)$', old or '')})
    original_readme = read(root, 'README.md')
    readme_events = []
    transform_figures(root, 'README.md', original_readme, diagrams, images, readme_events)
    for event in readme_events:
        event['disposition'] = 'README architecture replaced by source-first baseline; original preserved in patch'
    report['figure_events'].extend(readme_events)
    put('README.md', readme(root, original_readme, diagrams))
    report['documents'].append({'path': 'README.md', 'action': 'SOURCE_BASELINE'})
    harness = 'doc/HARNESS.md'
    if safe(root, harness).is_file():
        new, replaced = patch_harness_doc(read(root, harness), diagrams)
        if replaced:
            put(harness, new)
        report['documents'].append({'path': harness, 'action': 'BUILD_AND_DIAGRAM_SECTIONS_UPDATED' if replaced else 'MANUAL_REVIEW_REQUIRED'})
    for document in md:
        if document.startswith('doc/thesis/'):
            old = read(root, document)
            new = transform_figures(root, document, old, diagrams, images, report['figure_events'], thesis=True, allow_legacy_hash=allow_legacy_hash)
            if document == 'doc/thesis/09-harness.md':
                new = patch_thesis_harness(new)
            put(document, new)
            report['documents'].append({'path': document, 'action': 'FIGURE_REFERENCES_ONLY' if document != 'doc/thesis/09-harness.md' else 'FIGURES_AND_BUILD_DESCRIPTION'})
        elif document not in {d['path'] for d in report['documents']}:
            # Do not rewrite executable examples, policy or archived handoff.
            # Still inventory top-level visual references for explicit review.
            if document.startswith('doc/') and not document.startswith('doc/modules/'):
                transform_figures(root, document, read(root, document), diagrams, images, report['figure_events'])
            report['documents'].append({'path': document, 'action': 'UNRECOGNIZED_MODULE_REVIEW' if document.startswith('doc/modules/') else 'PRESERVED_OUT_OF_SCOPE'})
    # A link-based thesis must retain figure rendering. Guard exact implementation anchors.
    renderer = 'scripts/render_mermaid.py'
    put(renderer, patch_renderer(read(root, renderer)))
    for path, (old, new) in sorted(changes.items()):
        report['changed_files'].append({'path': path, 'before_sha256': sha(old.encode()) if old is not None else None,
                                       'after_sha256': sha(new.encode())})
    patch = ''.join(diff_file(path, old, new) for path, (old, new) in sorted(changes.items()))
    report['patch_sha256'] = sha(patch.encode())
    if patch:
        git(root, 'apply', '--check', '--whitespace=error', '-', data=patch.encode())
    report['git_applicability'] = True
    return patch, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--map-legacy-hash', action='store_true', help='Propose unique legacy 8-character MD5 matches for manual approval in the patch; never auto-apply.')
    args = parser.parse_args()
    try:
        root = Path(git(Path.cwd(), 'rev-parse', '--show-toplevel').decode().strip()).resolve()
        patch, report = build(root, args.map_legacy_hash)
        output = safe(root, OUT)
        output.mkdir(parents=True, exist_ok=True)
        for name, data in [('0047q-documentation-baseline.patch', patch), ('report.json', json.dumps(report, indent=2, ensure_ascii=False) + '\n')]:
            target = safe(root, OUT / name)
            target.write_bytes(data.encode())
        print(f"Proposed {len(report['changed_files'])} file changes; git apply --check passed.")
        print(f'Review {OUT}/report.json and {OUT}/0047q-documentation-baseline.patch')
        print('No source, document, diagram or approval was modified.')
    except (OSError, ValueError, UnicodeError, ET.ParseError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Baseline blocked: {exc}\n')


if __name__ == '__main__':
    main()
