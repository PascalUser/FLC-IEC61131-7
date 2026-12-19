"""Regression tests for editorial rules, not a substitute for visual review."""
import unittest
from pathlib import Path
from scripts.src.documentation_style import validate_document_style


class DocumentationStyleTests(unittest.TestCase):
    @staticmethod
    def issues(text, chapter='doc/thesis/04.md'):
        return validate_document_style(Path(chapter), text)

    def test_unicode_and_ascii_diagrams_blocked(self):
        for body in ('┌──────┐\n│ A    │\n└──────┘\n   ▼\nB', '+-----+\n|  A  |\n+-----+\n  |\n  v\nB',
                     'A\n |\n v\nB\n |\n v\nC', 'A --> B\nB --> C\nC --> D'):
            with self.subTest(body=body):
                self.assertTrue(self.issues('```txt\n'+body+'\n```\n'))
                self.assertTrue(self.issues('~~~\n'+body+'\n~~~\n', 'doc/modules/parser.md'))

    def test_valid_code_and_grammar(self):
        self.assertFalse(self.issues('```\nprogram:\n  declarations\n  block\n;\n```\n'
                                     '```java\nif (a > b) { return a; }\n```\n'
                                     '```bash\nmvn verify -Dit.test=ArrayIT\n```\n'
                                     '```text\nx -> y\n```\n'))

    def test_obsolete_commands(self):
        for line in ('./gradlew test', './mvnw verify', 'gradle test', 'Use `gradlew test`.', 'open build/reports/jacoco/test/html/index.html'):
            with self.subTest(line=line):
                self.assertTrue(self.issues('```bash\n'+line+'\n```\n'))
        self.assertFalse(self.issues('```bash\nmvn verify\n```\n'))

    def test_legitimate_nested_fence_example(self):
        self.assertFalse(self.issues('````markdown\n```txt\n┌─┐\n└─┘\n```\n````\n'))

    def test_build_claims_across_publication_surfaces(self):
        for path in ['README.md', 'doc/HARNESS.md', 'doc/modules/parser.md', 'doc/thesis/08.md']:
            for line in ['Run `gradlew.bat verify`.', 'Este proyecto usa Gradle.',
                         'Configure `settings.gradle`.', 'Edite el archivo `build.gradle.kts`.']:
                with self.subTest(path=path, line=line):
                    self.assertTrue(self.issues(line, path))
        for allowed in ['Smith compares Gradle and Maven.', '> Run `gradlew build` (external manual).',
                        'See the external manual for build.gradle.', 'Run `mvn verify`.']:
            self.assertFalse(self.issues(allowed))

    def test_plain_text_assets_and_legitimate_tree_or_log(self):
        diagram = '+--------+\n| parser |\n+--------+'
        self.assertTrue(self.issues(diagram, 'doc/diagram/overview.txt'))
        self.assertTrue(self.issues('\n'.join('    '+line for line in diagram.splitlines())))
        self.assertFalse(self.issues('```text\nsrc/\n├── main/\n│   └── Entry.java\n└── test/\n```'))
        self.assertFalse(self.issues('```text\n[INFO] A --> B\n[INFO] B --> C\n[INFO] C --> D\n```'))
        self.assertFalse(self.issues('```ebnf\nA --> B\nB --> C\nC --> D\n```'))

    def test_project_tool_inventory_is_distinct_from_an_external_citation(self):
        self.assertTrue(self.issues('## Herramientas usadas\n\n* **Gradle 8.x** — <https://gradle.org/>'))
        self.assertFalse(self.issues('## Herramientas usadas\n* Maven\n## Bibliografía\n* **Gradle 8.x**'))
        self.assertTrue(self.issues('```txt\n[Lexer] --> [Parser]\n```'))
