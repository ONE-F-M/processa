import json
import unittest

from processa.ai_agent_observability.observability import tool_call_status

REFUSED = {"state": "refused", "reason": "target_not_exposed", "text": "Nothing was started."}


class TestRefusedDelegationStatus(unittest.TestCase):
	def test_refused_delegation_is_denied(self):
		self.assertEqual(tool_call_status(json.dumps(REFUSED)), "Denied")
		self.assertEqual(tool_call_status(json.dumps({"bug_agent_result": REFUSED})), "Denied")

	def test_unfinished_delegation_is_an_error(self):
		answer = "The other agent did not complete this (failed): timed out"
		self.assertEqual(tool_call_status(answer), "Error")

	def test_successful_delegation_stays_success(self):
		done = {"dev_agent_result": {"a2a_task": "x", "state": "completed", "text": "PR opened"}}
		self.assertEqual(tool_call_status(json.dumps(done)), "Success")

	def test_another_tools_refused_state_stays_success(self):
		self.assertEqual(tool_call_status(json.dumps({"order": {"state": "refused"}})), "Success")
