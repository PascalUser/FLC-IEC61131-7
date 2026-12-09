"""Regression tests for editorial rules, not a substitute for visual review."""
import unittest
from pathlib import Path
from scripts.documentation_style import validate_document_style


class DocumentationStyleTests(unittest.TestCase):
    def issues(self, text, chapter='doc/thesis/04.md'):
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
