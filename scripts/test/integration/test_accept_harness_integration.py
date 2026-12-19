"""Offline acceptance wrapper tests; no Docker, model or browser calls."""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.test.system import accept_harness as acceptance


class AcceptanceRunnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'repository'
        self.root.mkdir()
        acceptance.git(self.root, 'init', '-q')
        for name in acceptance.ROOT_FILES:
            self.put(name, 'placeholder\n')
        self.put('.gitignore', 'output/\nhandoff/\n.env\n.env.*\n!.env.example\n__pycache__/\n')
        self.put('doc/modules/parser.md', '# Parser\n')
        acceptance.git(self.root, 'add', '-f', '--', '.')

    def put(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        return path

    def test_snapshot_copies_current_sources_not_secrets_or_local_state(self):
        self.put('doc/modules/parser.md', '# Edited parser\n')
        self.put('scripts/src/new_test.py', '# new untracked test\n')
        self.put('.env', 'SECRET=never-copy\n')
        self.put('output/agent_sessions/old.json', '{}')
        self.put('handoff/pending.patch', 'pending')
        original_index = (self.root / '.git/index').read_bytes()
        target = self.root / 'output/acceptance-copy'
        before = acceptance.make_snapshot(self.root, target)
        self.assertEqual((target / 'doc/modules/parser.md').read_text(), '# Edited parser\n')
        self.assertTrue((target / 'scripts/src/new_test.py').is_file())
        self.assertFalse((target / '.env').exists())
        self.assertFalse((target / 'output').exists())
        self.assertFalse((target / 'handoff').exists())
        self.assertEqual((self.root / '.git/index').read_bytes(), original_index)
        self.assertEqual(acceptance.fingerprint(target, list(before)), before)
        self.assertEqual(acceptance.git(target, 'status', '--porcelain'), b'')

    def test_tracked_generated_paths_and_environment_are_rejected(self):
        self.put('output/old.json', '{}')
        acceptance.git(self.root, 'add', '-f', 'output/old.json')
        with self.assertRaisesRegex(ValueError, 'Generated or handoff'):
            acceptance.source_names(self.root)
        acceptance.git(self.root, 'rm', '--cached', '-f', 'output/old.json')
        self.put('.env', 'SECRET=test')
        acceptance.git(self.root, 'add', '-f', '.env')
        with self.assertRaisesRegex(ValueError, 'environment file is tracked'):
            acceptance.source_names(self.root)

    def test_symlink_cannot_enter_snapshot(self):
        (self.root / 'doc/link.md').symlink_to(self.root / 'README.md')
        with self.assertRaisesRegex(ValueError, 'Unsafe source symlink'):
            acceptance.source_names(self.root)

    def result_fixture(self):
        def write(rel_path, value):
            return self.put('output/' + rel_path, json.dumps(value))
        write('acceptance-parser.json', {'steps': [
            *[{'step_id': key, 'state': 'REVIEW_REQUIRED'} for key in acceptance.PARSER_STEPS],
            {'step_id': 'docs_update_parser', 'state': 'SKIPPED'}]})
        for i, (subject, status) in enumerate(acceptance.REQUESTS.items()):
            artifact = None
            if status == 'FULFILLED':
                relative = f'output/requests/artifacts/req-{i}.json'
                path = self.put(relative, '{}')
                artifact = {'path': relative, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            write(f'requests/registry/req-{i}.json', {'requested_by': 'acceptance', 'subject': subject,
                  'status': status, 'artifact': artifact})
        write('diagram_catalogs/parser.json', {'diagrams': [
            {'path': 'doc/diagram/' + name, 'status': 'PUBLISHED_REVIEWED'} for name in acceptance.APPROVED]})
        write('document_audits/parser.json', {'status': 'REVIEW_REQUIRED', 'findings': []})
        stats = {'jacoco_line_coverage': None}
        write('evidence/stats_general.json', stats)
        write('synthesis/context.json', {'thesis_view': {'stats': stats}})
        self.put('output/charts/general_statistics.png', '').write_bytes(b'\x89PNG\r\n\x1a\n')
        with zipfile.ZipFile(self.root / 'output/Tesis.docx', 'w') as document:
            document.writestr('word/document.xml', '<test/>')
            document.writestr('word/media/image1.png', b'png')

    def test_review_required_is_not_a_blocker_but_missing_approval_is(self):
        self.result_fixture()
        self.assertEqual(acceptance.verify_results(self.root)['document_audit'], 'REVIEW_REQUIRED')
        self.put('output/diagram_catalogs/parser.json', '{"diagrams": []}')
        with self.assertRaisesRegex(ValueError, 'Expected current author approval'):
            acceptance.verify_results(self.root)

    def test_tampered_fulfilled_request_is_rejected(self):
        self.result_fixture()
        self.put('output/requests/artifacts/req-0.json', '{"invented": 999}')
        with self.assertRaisesRegex(ValueError, 'Evidence hash mismatch'):
            acceptance.verify_results(self.root)


if __name__ == '__main__':
    unittest.main()
