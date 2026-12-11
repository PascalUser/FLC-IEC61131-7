"""Pre-release CLI contract: removed options are unknown, not no-ops."""
import contextlib
import io
import unittest
from unittest.mock import patch

from run_all_agents import main


class CurrentStatisticsCliTests(unittest.TestCase):
    def test_removed_options_are_not_recognized(self):
        for flag in ("--include-legacy-stats", "--skip-legacy-stats"):
            with self.subTest(flag=flag), contextlib.redirect_stderr(io.StringIO()), \
                    patch("run_all_agents.execute_step") as execute:
                with self.assertRaises(SystemExit) as error:
                    main([flag, "--modules", "parser"])
                exc = error.exception
                assert isinstance(exc, SystemExit)
                self.assertEqual(exc.code, 2)
                execute.assert_not_called()
