"""Post-agent orchestration contract, with provider and workflow mocked."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from run_all_agents import StepRecord, StepSpec, StepState, run_source_first_audit


class StageCFinalizationTests(unittest.TestCase):
    def test_current_agent_requests_rebuilt_and_candidate_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent = StepRecord('docs_update_parser', 'agent', 'opencode', False, [])
            agent.state = StepState.SUCCEEDED
            agent.agent_outcome = 'PATCH_PROPOSED'
            agent.evidence_request_ids = ['req_example']
            agent.proposed_patch_file = 'output/proposed_patches/docs_update_parser.patch'
            f = root / agent.proposed_patch_file
            f.parent.mkdir(parents=True)
            f.write_text('proposal\n')
            spec = StepSpec('docs_audit_parser', 'audit', ['audit_module', 'parser'], 'audit')
            rec = StepRecord(spec.step_id, spec.description, spec.kind, spec.blocking, spec.command)
            with patch('run_all_agents.ROOT', root), \
                 patch('scripts.src.source_first_workflow.run_module', return_value={'status': 'REVIEW_REQUIRED'}) as rebuild, \
                 patch('scripts.src.document_proposal_audit.write_agent_audit', return_value={'status': 'BLOCKED'}) as inspect, \
                 patch('run_all_agents.audit_module', return_value={'status': 'EVIDENCE_VALIDATED'}):
                run_source_first_audit(spec, rec, agent_record=agent)
            rebuild.assert_called_once_with(root, 'parser')
            inspect.assert_called_once_with(root, 'parser', 'proposal\n')
            self.assertEqual(rec.state, StepState.FAILED)
            self.assertEqual(rec.document_audit_status, 'BLOCKED')


if __name__ == '__main__':
    unittest.main()
