"""Isolated CLI argument validation; no subprocesses or provider calls."""
import contextlib
import io
import unittest

from run_all_agents import parse_args


class ExecutionCLIUnitTests(unittest.TestCase):
    def test_cli_limits_positive(self):
        args = parse_args(['--agent-timeout', '2', '--step-timeout', '3', '--terminate-grace', '1'])
        self.assertEqual((args.agent_timeout, args.step_timeout, args.terminate_grace), (2, 3, 1))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_args(['--agent-timeout', '0'])


if __name__ == '__main__':
    unittest.main()
