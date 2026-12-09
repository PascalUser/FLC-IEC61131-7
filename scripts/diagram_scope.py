"""Conservative, versioned evidence profiles for two author-reviewed diagrams.
The global execution snapshot is deliberately not changed. A profile is bound
 to the exact reviewed Mermaid bytes; edited or unknown diagrams use schema 1.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

PROFILES = {
    ('parser', 'doc/diagrams/parser_class_diagram_initialization_composite.mmd',
     'a7883d8afe6741af917c596221df9cdb68640bf960fb3ad1913f15499c4f556a'):
        ('parser_initializations_v1', ('compiler/parser/initializations/',)),
    ('parser', 'doc/diagrams/parser_package_flowchart.mmd',
     '5aefdd68da9fb9b03bd66b99ce379f8a8b6e996c0716de97747371572b147a25'):
        ('parser_overview_v1', ('compiler/parser/', 'compiler/lexer/',
                                'compiler/ast/', 'compiler/repository/')),
}
JAVA_TOKEN = re.compile(
    r'[A-Za-z_$][A-Za-z0-9_$]*|'
    r'(?:[0-9]|\.[0-9])(?:[A-Za-z0-9_.]|(?<=[eEpP])[+-])*'
    r'|>>>=|>>=|<<=|>>>|>>|<<|\.\.\.|::|->|\+\+|--|&&|\|\||==|!=|<=|>=|'
    r'[+*/%&|^\-]=|[{}()\[\];,.@=><!~?:+*/%&|^\-]'
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def java_digest(data: bytes) -> str:
    """Hash Java 8 lexical tokens, preserving literal bytes and token boundaries.

    Unicode escapes are processed before lexing in Java; unsupported input is
    hashed as raw bytes rather than guessed. Comments are not architecture facts.
    """
    try:
        source = data.decode('utf-8')
    except UnicodeError:
        return 'raw:' + sha(data)
    if re.search(r'\\u', source) or '"""' in source:
        return 'raw:' + sha(data)
    tokens = []
    i = 0
    while i < len(source):
        c = source[i]
        if c in ' \t\r\n\f':
            i += 1
            continue
        if source.startswith('//', i):
            end = re.search(r'[\r\n]', source[i:])
            i = i + end.start() if end else len(source)
            continue
        if source.startswith('/*', i):
            end = source.find('*/', i + 2)
            if end < 0:
                return 'raw:' + sha(data)
            i = end + 2
            continue
        if c in ('"', "'"):
            j = i + 1
            while j < len(source) and source[j] != c:
                if source[j] in '\r\n':
                    return 'raw:' + sha(data)
                j += 2 if source[j] == '\\' else 1
            if j >= len(source):
                return 'raw:' + sha(data)
            tokens.append(source[i:j + 1])
            i = j + 1
            continue
        token = JAVA_TOKEN.match(source, i)
        if not token:
            return 'raw:' + sha(data)
        tokens.append(token.group())
        i = token.end()
    return 'tokens-v1:' + sha(json.dumps(tokens, ensure_ascii=False,
                                        separators=(',', ':')).encode('utf-8'))


def scope_evidence(root: Path, module: str, path: str, diagram_sha: str) -> dict | None:
    profile = PROFILES.get((module, path, diagram_sha))
    if profile is None:
        return None
    name, prefixes = profile
    root = Path(root).resolve()
    entries = []
    for prefix in prefixes:
        base = root / 'src/main/java' / prefix
        if not base.is_dir() or any(p.is_symlink() for p in (base, *base.parents) if p != root):
            raise ValueError('Missing or unsafe evidence scope: ' + prefix)
        count = 0
        for file in sorted(base.rglob('*')):
            if file.is_symlink():
                raise ValueError('Unsafe scoped symlink: ' + str(file))
            if not file.is_file() or file.suffix not in {'.java', '.y', '.flex'}:
                continue
            if not file.resolve().is_relative_to(root):
                raise ValueError('Evidence scope escapes root')
            count += 1
            data = file.read_bytes()
            # Grammar and lexer specifications retain exact byte identities.
            value = java_digest(data) if file.suffix == '.java' else 'raw:' + sha(data)
            entries.append([file.relative_to(root).as_posix(), value])
        if not count:
            raise ValueError('Empty evidence scope: ' + prefix)
    payload = {'profile': name, 'files': sorted(entries)}
    return {'profile': name, 'sha256': sha(json.dumps(payload, sort_keys=True,
                 separators=(',', ':')).encode('utf-8'))}
