"""Critical documentation contracts without provider calls or output writes."""
import json
import re
import unittest
from pathlib import Path

from run_all_agents import build_pipeline, parse_args

ROOT = Path(__file__).resolve().parents[3]


class HarnessDocumentationContractTests(unittest.TestCase):
    def test_documented_offline_selection(self):
        guide = (ROOT / "doc/HARNESS.md").read_text(encoding="utf-8")
        steps = "module_evidence_parser,docs_source_first_parser,docs_audit_parser"
        self.assertIn("--only " + steps, guide)
        args = parse_args(["--source-first-docs", "--modules", "parser", "--only", steps,
                           "--skip-opencode", "--skip-thesis", "--state-file", "output/parser_offline.json"])
        pipeline = {s.step_id: s for s in build_pipeline(["parser"], source_first_docs=True)}
        self.assertTrue(args.skip_opencode and args.skip_thesis)
        self.assertTrue(all(pipeline[name].kind != "opencode" for name in steps.split(",")))

    def test_guide_links_and_commands_exist(self):
        for name in ("README.md", "doc/HARNESS.md"):
            file = ROOT / name
            content = file.read_text(encoding="utf-8")
            for target in re.findall(r"(?<!!)\[[^]\n]+]\(([^)\s]+)\)", content):
                if "://" not in target and not target.startswith("#"):
                    with self.subTest(document=name, target=target):
                        self.assertTrue((file.parent / target.split("#", 1)[0]).exists())
            for target in re.findall(r"(?:python3|bash) (scripts/[\w/.-]+\.(?:py|sh))", content):
                with self.subTest(command=target):
                    self.assertTrue((ROOT / target).is_file())

    def test_generated_paths_and_persistent_diagrams(self):
        guide = (ROOT / "doc/HARNESS.md").read_text(encoding="utf-8")
        for path in ("output/evidence/stats_general.json", "output/charts/general_statistics.png",
                     "output/synthesis/context.json", "doc/diagrams/", "doc/diagram_reviews/"):
            self.assertIn(path, guide)
        for name in ("doc/HARNESS.md", "README.md", "doc/thesis/09-harness.md"):
            body = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("doc/_synthesis_context.json", body)
            self.assertNotIn("doc/stats_general.json", body)
            self.assertNotIn("```mermaid", body)

    def test_diagram_command_is_proposal_only(self):
        config = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
        command = config["command"]["diagram-refresh"]
        self.assertIn("propose", command["template"].lower())
        self.assertIn("never", command["template"].lower())
        self.assertEqual(command["agent"], "diagram-architect")
        for entry in config["command"].values():
            self.assertIn(entry["agent"], config["agent"])
        for agent in config["agent"].values():
            self.assertFalse(agent["tools"]["write"])
            self.assertFalse(agent["tools"]["edit"])

    def test_guide_figure_example_resolves_from_the_chapter(self):
        guide = (ROOT / 'doc/HARNESS.md').read_text(encoding='utf-8')
        example = re.search(r'\[the parser chapter]\(([^)]+)\)', guide)
        self.assertIsNotNone(example)
        chapter = ROOT / 'doc' / example[1]
        anchor = re.search(r'`\{#(fig-[\w-]+) width=100%}`', guide)
        self.assertIsNotNone(anchor)
        figure = re.search(r'^\[[^]]+]\(([^)]+\.mmd)\)\{#' + re.escape(anchor[1]) + r'\b',
                           chapter.read_text(encoding='utf-8'), re.MULTILINE)
        self.assertIsNotNone(figure)
        self.assertTrue((chapter.parent / figure[1]).is_file())
