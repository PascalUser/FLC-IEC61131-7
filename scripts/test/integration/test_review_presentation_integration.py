"""Review presentation contracts, without provider calls or browser dependencies."""
from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.src.document_evidence import (
    EvidenceMismatch, build_document_evidence, describe_evidence_difference,
    evidence_difference_items, report_path, require_current_evidence,
)
from scripts.src.document_review import overview
from scripts.src.document_targets import get_document_target
from scripts.src.execution_state import atomic_write_json
from scripts.src.review_presentation import render_review_page

ROOT = Path(__file__).resolve().parents[3]


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts: list[str] = []
        self.current: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.current is not None:
            self.scripts.append(''.join(self.current))
            self.current = None


def test_log_follow_and_safe_structured_rendering():
    # A minimal DOM test double is sufficient for the shared renderer's
    # contract; actual layout is checked separately in a browser.
    driver = r'''
const assert = require('node:assert/strict');
class Element {
constructor(tag) {
    this.tagName = tag; this.children = []; this.dataset = {};
    this.classList = {add() {}}; this._text = ''; this.scrollTop = 0;
    this.clientHeight = 100; this.scrollHeight = 100;
}
append(...items) { this.children.push(...items); }
replaceChildren(...items) { this.children = items; this._text = ''; }
set textContent(value) { this.children = []; this._text = String(value); this.scrollHeight = this._text.length * 10; }
get textContent() { return this._text + this.children.map(item => item.textContent).join(''); }
}
global.document = {createElement: tag => new Element(tag)};
'''
    assertions = r'''
const root = new Element('div');
const error = 'Missing or stale document evidence: readme (source modified: "x;y")';
ReviewPresentation.availability(root, {
agent:'readme-writer', evidence_summary:'Stale evidence', evidence_error:error,
evidence_diagnostics:[{kind:'source modified',path:'"x;y"'}],
proposal_error:'Stored proposal unavailable: '+error
});
assert.equal(root.children.length, 3);
assert.equal(root.children[1].children[2].tagName, 'ul');
assert.equal(root.children[1].children[2].children.length, 1);
assert.match(root.children[2].textContent, /See evidence diagnostics above/);
ReviewPresentation.sources(root, [{path:'<img src=x>',sha256:'abc',claims:['One\nTwo']}]);
assert.match(root.textContent, /<img src=x>/);
assert.match(root.textContent, /One\nTwo/);
ReviewPresentation.heartbeat(root, {manifest_status:'RUNNING',current_step:'test',running:true,
step_heartbeat:{elapsed_sec:65,remaining_sec:100,idle_sec:5,stdout_bytes:0,stderr_bytes:0,events:{text:2}}});
assert.match(root.textContent, /1m 5s/);
assert.match(root.textContent, /Supervisor activity is not provider progress/);
const log = new Element('pre'); log.textContent = 'x'.repeat(100); log.scrollTop = 10;
ReviewPresentation.updateLog(log, 'y'.repeat(200)); assert.equal(log.scrollTop, 10);
log.scrollTop = log.scrollHeight - log.clientHeight;
ReviewPresentation.updateLog(log, 'z'.repeat(300)); assert.equal(log.scrollTop, log.scrollHeight);
'''
    script = (ROOT / 'scripts/src/review_presentation.js').read_text(encoding='utf-8')
    subprocess.run(['node', '-'], input=driver + '\n' + script + '\n' + assertions,
                   text=True, check=True, capture_output=True, timeout=30)


class ReviewPresentationIntegrationTests(unittest.TestCase):
    def test_shared_assets_and_script_syntax(self):
        for name in ('review_documents.html', 'review_ui.html'):
            with self.subTest(page=name):
                page = render_review_page(ROOT / 'scripts/src' / name, 'fixture-token')
                self.assertIn('fixture-token', page)
                self.assertNotIn('__CSRF_TOKEN__', page)
                self.assertEqual(page.count('const ReviewPresentation ='), 1)
                self.assertIn('white-space: pre-wrap', page)
                self.assertIn('ReviewPresentation.updateLog(', page)
                parser = Scripts()
                parser.feed(page)
                self.assertEqual(len(parser.scripts), 2)
                subprocess.run(['node', '--check', '-'], input='\n'.join(parser.scripts),
                               text=True, check=True, capture_output=True, timeout=30)

    def test_structured_diagnostics_preserve_cli_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            target = get_document_target('readme')
            (root / 'README.md').write_text('# Example\n', encoding='utf-8')
            (root / 'scripts/src').mkdir(parents=True)
            relative = 'scripts/src/review_presentation.js'
            (root / relative).write_text('// before\n', encoding='utf-8')
            subprocess.run(['git', '-C', str(root), 'add', 'README.md', relative], check=True)
            report = build_document_evidence(root, target)
            self.assertIn(relative, {row['path'] for row in report['sources']})
            atomic_write_json(root / report_path(target), report)
            self.assertEqual(require_current_evidence(root, target), report)
            (root / relative).write_text('// after\n', encoding='utf-8')
            with self.assertRaises(EvidenceMismatch) as failure:
                require_current_evidence(root, target)
            exc = failure.exception
            assert isinstance(exc, EvidenceMismatch)
            current = build_document_evidence(root, target)
            expected = [{'kind': 'source modified', 'path': json.dumps(relative)}]
            self.assertEqual(exc.items, expected)
            self.assertEqual(describe_evidence_difference(report, current),
                             f'source modified: {json.dumps(relative)}')
            view = overview(root, 'readme')
            self.assertIsNone(view['evidence'])
            self.assertIsNone(view['proposal'])
            self.assertEqual(view['evidence_diagnostics'], expected)
            self.assertEqual(view['evidence_error'], str(exc))

    def test_diagnostics_bound_and_escape_untrusted_paths(self):
        old = {'sources': [], 'base_sha256': 'a', 'findings': []}
        current = {**old, 'sources': [
            {'path': f'scripts/{n};\n"file.py', 'sha256': 'b'} for n in range(12)
        ]}
        items = evidence_difference_items(old, current)
        self.assertEqual(len(items), 9)
        self.assertEqual(items[-1], {'kind': '4 more differences'})
        self.assertIn('\\n', items[0]['path'])
        self.assertNotIn('\n', items[0]['path'])
        self.assertEqual(evidence_difference_items({}, current),
                         [{'kind': 'invalid evidence report structure'}])


if __name__ == '__main__':
    unittest.main()
