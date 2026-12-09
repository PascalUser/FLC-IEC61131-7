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
ARROW = re.compile(r'^\s*->\s|--+>|<[-=]{2,}|[─━]+[►▶>]|[▼▲]|^\s*[|│]\s*$')
# Only actionable commands and positive claims about the project's own build.
# Mentions in comparisons, external bibliographies and quoted passages are valid.
BUILD_COMMAND = re.compile(
    r'(?i)(?:^\s*(?:\$\s*)?|`|\b(?:run|use|execute|ejecutar?|ejecute|usar?)\s+|&&\s*)'
    r'(?:(?:\./|\.\\)?(?:gradlew(?:\.bat)?|mvnw(?:\.cmd)?)\b|'
    r'gradle\s+(?:clean|assemble|build|test|check|run|javadoc|--?[\w-]+)\b)'
    r'|\bbuild/reports/jacoco/|\bjacocoTestReport\b')
BUILD_CLAIM = re.compile(
    r'(?i)\b(?:edit|configure|edite?|configur[ae]|modifi(?:car|que)|in our|en nuestro)\s+'
    r'(?:the |el |archivo |fichero )*`?(?:build|settings)\.gradle(?:\.kts)?\b'
    r'|\b(?:this project|the project|el proyecto|este proyecto|el compilador|the compiler)\s+'
    r'(?:uses|is built with|usa|utiliza|se (?:compila|construye) con)\s+`?Gradle\b')
TOOLS_SECTION = re.compile(r'^#{1,6}\s+(?:herramientas (?:usadas|utilizadas|del proyecto)|'
                          r'project tools|tools used|build tools)\s*$', re.I)
GRADLE_TOOL = re.compile(r'^\s*[-*+]\s+[*_`]*gradle\b', re.I)
DIRECTORY_BRANCH = re.compile(r'^\s*(?:[│|]\s*)*(?:[├└]─+|[+|`]--+)\s+[^<>|]+$')
LOG_LINE = re.compile(r'^\s*(?:\[?(?:INFO|DEBUG|WARN(?:ING)?|ERROR|TRACE)]?\s|\d{4}-\d\d-\d\d[T ])', re.I)


def is_text_diagram(lines):
    """Require multiple structural lines; avoid treating a single arrow as a figure."""
    lines = [line for line in lines if not LOG_LINE.match(line)]
    branches = [line for line in lines if BOX.search(line) or ASCII_BOX.search(line)]
    if branches and all(DIRECTORY_BRANCH.match(line.rstrip()) for line in branches):
        return False
    if len(branches) >= 2:
        return True
    if any(line.count('-->') > 1 or re.search(r'\[[^]]+]\s*--?>\s*\[', line) for line in lines):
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


def style_findings(filepath, content):
    """Return (line, category, message) records shared by both audit paths."""
    violations = []
    plain = content.splitlines()
    diagram_message = 'Text diagram prohibited; request an external Mermaid diagram.'

    def check_build(line_number, line_text):
        if BUILD_COMMAND.search(line_text) or BUILD_CLAIM.search(line_text):
            category = 'unsupported-maven-wrapper' if re.search(r'\bmvnw\b', line_text, re.I) else 'gradle-command-in-maven-repository'
            violations.append((line_number, category, 'Obsolete build command or configuration; verify pom.xml and use Maven.'))

    for start, end, language, lines in fenced_blocks(content):
        lang = language.split()[0].strip('{}.') if language else ''
        if lang in {'', 'text', 'txt', 'plaintext', 'ascii'} and is_text_diagram(lines):
            violations.append((start+1, 'text_diagram', diagram_message))
        if lang in {'', 'text', 'txt', 'plaintext', 'sh', 'bash', 'shell', 'console', 'cmd', 'bat', 'powershell'}:
            for number, line in enumerate(lines, start+2):
                if not LOG_LINE.match(line):
                    check_build(number, line)
        plain[start:end] = [''] * (end-start)

    # Markdown indented code and standalone TXT figures have no fence.
    block = []
    tools_level = 0
    for number, line in enumerate(plain + [''], 1):
        if line and (Path(filepath).suffix.lower() == '.txt' or line.startswith(('    ', '\t'))):
            block.append(line)
        else:
            if block and is_text_diagram(block):
                violations.append((number-len(block), 'text_diagram', diagram_message))
            block.clear()
        heading = re.match(r'^(#{1,6})\s+', line)
        if heading and (not tools_level or len(heading[1]) <= tools_level):
            tools_level = len(heading[1]) if TOOLS_SECTION.fullmatch(line) else 0
        if tools_level and GRADLE_TOOL.match(line):
            violations.append((number, 'gradle-command-in-maven-repository', 'Obsolete build tool in project inventory; verify pom.xml.'))
        if line and not line.lstrip().startswith(('>', '<!--')) and not LOG_LINE.match(line):
            check_build(number, line)
    return violations


def validate_document_style(filepath, content):
    return [f'  Line {line}: {message}' for line, _, message in style_findings(filepath, content)]


if __name__ == '__main__':
    issues = []
    for directory in sys.argv[1:]:
        for path in sorted(Path(directory).glob('*.md')):
            issues.extend(f'{path}: {message}' for message in validate_document_style(path, path.read_text(encoding='utf-8')))
    if issues:
        print('\n'.join(issues), file=sys.stderr)
    raise SystemExit(bool(issues))
