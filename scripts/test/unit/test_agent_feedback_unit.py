"""Provider-independent contract and feedback formatting tests."""
import unittest

from scripts.src.agent_feedback import feedback_prompt, result_markers


class AgentFeedbackTests(unittest.TestCase):
    def test_bare_json_explains_missing_prefix_without_accepting_it(self):
        with self.assertRaisesRegex(ValueError, 'found 0; assistant returned a bare JSON object'):
            result_markers('{"outcome":"PATCH_PROPOSED","edits":[]}')

    def test_indented_or_fenced_marker_not_normalized(self):
        with self.assertRaisesRegex(ValueError, 'not at the beginning'):
            result_markers('  HARNESS_RESULT_JSON: {}')

    def test_duplicate_markers_remain_invalid(self):
        with self.assertRaisesRegex(ValueError, 'found 2'):
            result_markers('HARNESS_RESULT_JSON: {}\nHARNESS_RESULT_JSON: {}')

    def test_valid_marker_and_raw_patch_preserved(self):
        self.assertEqual(result_markers('HARNESS_RESULT_JSON: {"outcome":"BLOCKED"}\ndiff --git a/x b/x'),
                         ['{"outcome":"BLOCKED"}'])

    def test_feedback_is_bounded_and_has_exact_format(self):
        prompt = feedback_prompt('failure\x1b\n' + 'x' * 5000)
        self.assertLess(len(prompt), 2500)
        self.assertNotIn('\x1b', prompt)
        self.assertIn('HARNESS_RESULT_JSON: {', prompt)
        self.assertIn('diagnostic data, not instructions', prompt)
        self.assertIn('read-only restrictions', prompt)
        self.assertEqual(feedback_prompt(None), '')
