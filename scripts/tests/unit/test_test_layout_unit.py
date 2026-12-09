"""Check discoverable Harness test modules against the test protocol."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
SUITES = ("unit", "integration", "system")


class TestLayoutUnitTests(unittest.TestCase):
    def test_discovery_paths_and_suffixes(self):
        violations = []
        counts = {suite: 0 for suite in SUITES}
        for path in sorted(ROOT.rglob("test*.py")):
            relative = path.relative_to(ROOT)
            if "__pycache__" in relative.parts:
                continue
            if len(relative.parts) != 2 or relative.parts[0] not in SUITES:
                violations.append(f"Unexpected test location: {relative}")
                continue
            suite = relative.parts[0]
            pattern = rf"test_[a-z0-9]+(?:_[a-z0-9]+)*_{suite}\.py"
            if not re.fullmatch(pattern, path.name):
                violations.append(f"Incorrect {suite} test name: {relative}")
                continue
            counts[suite] += 1
        for suite in ("unit", "integration"):
            if not counts[suite]:
                violations.append(f"Empty regression suite: {suite}")
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
