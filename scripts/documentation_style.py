"""Detect textual diagrams and obsolete build commands in published Markdown.

Conservative structural heuristics: not a semantic classifier. Code, grammar,
mathematical notation, shell pipelines and ordinary prose remain allowed.
"""
from pathlib import Path
import re
import sys

FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')
BOX = re.compile(r'[┌┐└┘├┤┬┴┼│─━╔╗╚╝║═▼▲►◄]')
ASCII_BOX = re.compile(r'^\s*(?:\+[-=]{3,}\+|[+|`]-{2,}\s*\w)')
ARROW = re.compile(r'-{2,}>|<[-=]{2,}|[─━]+[►▶>]|[▼▲]|^\s*[|│]\s*$')
OLD_BUILD = re.compile(r'(?im)(?:^\s*(?:\$\s*)?(?:\./)?(?:gradlew|gradle|mvnw)\b|`(?:\./)?(?:gradlew|gradle|mvnw)\b[^`]*`|\bbuild/reports/jacoco/|\bjacocoTestReport\b)')


def is_text_diagram(lines):
    """Require multiple structural lines; avoid treating a single arrow as a figure."""
    structural = [line for line in lines if BOX.search(line) or ASCII_BOX.search(line)]
    if len(structural) >= 2 and any(BOX.search(line) or ASCII_BOX.search(line) for line in structural):
        return True
    arrows = [line for line in lines if ARROW.search(line)]
    return len(arrows) >= 3 or (len(arrows) >= 2 and any(re.match(r'^\s*(?:[|│vV▼▲]|[-=]+>)\s*$', x) or ASCII_BOX.search(x) for x in arrows))


def fenced_blocks(text):
    """Yield complete fences with one-based opening line and zero-based span."""
    lines = text.splitlines(keepends=True)
    start = None
    marker = None
    language = ''
    for i, line in enumerate(lines):
        match = FENCE.match(line.rstrip('\r\n'))
        if start is None:
            if match:
                start, marker, language = i, match[1], match[2].strip().lower()
        elif match and match[1][0] == marker[0] and len(match[1]) >= len(marker) and not match[2].strip():
            yield start, i+1, language, lines[start+1:i]
            start = None


def validate_document_style(filepath, content):
    violations = []
    for start, end, language, lines in fenced_blocks(content):
        if language.split()[:1] in [[], ['text'], ['txt'], ['plaintext'], ['ascii'], ['{.text}'], ['{.txt}']] and is_text_diagram(lines):
            violations.append(f'  Line {start+1}: Text diagram prohibited; request an external Mermaid diagram.')
    if 'thesis' in Path(filepath).parts:
        for match in OLD_BUILD.finditer(content):
            violations.append(f'  Line {content.count(chr(10), 0, match.start())+1}: Obsolete build command; verify pom.xml and use Maven.')
    return violations


if __name__ == '__main__':
    issues = []
    for directory in sys.argv[1:]:
        for path in sorted(Path(directory).glob('*.md')):
            issues.extend(f'{path}: {message}' for message in validate_document_style(path, path.read_text(encoding='utf-8')))
    if issues:
        print('\n'.join(issues), file=sys.stderr)
    raise SystemExit(bool(issues))
