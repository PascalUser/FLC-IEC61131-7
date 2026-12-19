"""Model errors have bounded, distinct diagnostics without provider payloads."""
import unittest

from scripts.src.provider_errors import classify_provider_failure


class ProviderModelErrorsTests(unittest.TestCase):
    def test_deprecated_model_from_observed_opencode_error(self):
        self.assertEqual(classify_provider_failure(
            'AI.Error.InvalidRequest: Model flint-40b-free has been deprecated. '
            'Use flint-v1.1-free instead.'), 'provider-model-deprecated')

    def test_other_retirement_terms(self):
        for message in ('Model example has been retired', 'Model example is discontinued'):
            with self.subTest(message=message):
                self.assertEqual(classify_provider_failure(message), 'provider-model-deprecated')

    def test_missing_model_is_not_misclassified_as_deprecated(self):
        for message in ('Model unavailable', 'Model x not found', 'Unsupported model'):
            with self.subTest(message=message):
                self.assertEqual(classify_provider_failure(message), 'provider-model-unavailable')

    def test_quota_and_unrelated_deprecation_remain_distinct(self):
        self.assertEqual(classify_provider_failure('Model x: quota exceeded; HTTP 429'),
                         'provider-rate-limit:unknown-window')
        self.assertIsNone(classify_provider_failure('Deprecated config option'))
        self.assertIsNone(classify_provider_failure(''))


if __name__ == '__main__':
    unittest.main()
