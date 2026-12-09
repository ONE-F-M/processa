"""The sandbox baseline, the model stub and the Testing Agent's prompt step. Plain unittest: no site, no database."""

import os
import unittest
from unittest.mock import MagicMock, patch

from processa.agents_sandbox import baseline
from processa.patches.v1_0 import testing_agent_knows_the_sandbox_baseline as prompt_patch
from processa.processa_engine.agent_runtime import llm_factory, llm_stub


class FakeFrappe:
	"""Just enough of frappe for baseline._make: a dict of records and insert()."""

	class ValidationError(Exception):
		pass

	def __init__(self, refuse=None):
		self.records, self.inserted, self.refuse = set(), [], refuse
		self.db = MagicMock()
		self.db.exists.side_effect = lambda doctype, name: (doctype, name) in self.records

	def get_doc(self, values):
		doc = MagicMock()

		def insert(**_kw):
			if values["doctype"] == self.refuse:
				raise self.ValidationError("An enabled model needs an API key.")
			key = {"Process": "process_name", "AI Provider": "provider", "AI Model": "model_name", "AI Agent Configuration": "agent_name"}
			self.records.add((values["doctype"], values[key[values["doctype"]]]))
			self.inserted.append(values)

		doc.insert.side_effect = insert
		return doc


def run_ensure(fake):
	with patch.object(baseline, "frappe", fake):
		return baseline.ensure()


class TestBaseline(unittest.TestCase):
	def test_it_creates_four_records_and_a_second_run_creates_none(self):
		fake = FakeFrappe()
		self.assertEqual(run_ensure(fake), 4)
		self.assertEqual(run_ensure(fake), 0)
		self.assertEqual([v["doctype"] for v in fake.inserted], ["Process", "AI Provider", "AI Model", "AI Agent Configuration"])

	def test_the_process_has_a_description_an_owner_and_a_role(self):
		process = FakeFrappe()
		run_ensure(process)
		values = process.inserted[0]
		self.assertTrue(values["description"] and values["process_owner"])
		self.assertEqual(values["roles"], [{"role": baseline.PROCESS_ROLE}])

	def test_the_model_is_off_with_a_made_up_provider_and_no_key(self):
		fake = FakeFrappe()
		run_ensure(fake)
		model = fake.inserted[2]
		self.assertEqual((model["enable_model"], model["provider"]), (0, baseline.PROVIDER))
		self.assertNotIn("api_key", model)

	def test_the_agent_has_the_required_fields_points_at_the_model_and_stays_draft(self):
		fake = FakeFrappe()
		run_ensure(fake)
		agent = fake.inserted[3]
		for field in ("agent_name", "agent_id", "agent_framework"):
			self.assertTrue(agent[field])
		self.assertEqual((agent["ai_model"], agent["lifecycle_status"]), (baseline.MODEL, "Draft"))  # Draft: not revalidated on save

	def test_a_refusal_names_the_record_and_the_rule_and_is_not_worked_around(self):
		fake = FakeFrappe(refuse="AI Model")
		with patch.object(baseline, "frappe", fake), self.assertRaises(RuntimeError) as ctx:
			baseline.ensure()
		self.assertIn("AI Model", str(ctx.exception))
		self.assertIn("needs an API key", str(ctx.exception))
		self.assertNotIn(("AI Agent Configuration", baseline.AGENT_NAME), fake.records)

	def test_missing_lists_what_is_absent(self):
		fake = FakeFrappe()
		with patch.object(baseline, "frappe", fake):
			self.assertEqual(len(baseline.missing()), 4)
			baseline.ensure()
			self.assertEqual(baseline.missing(), [])


class TestStub(unittest.TestCase):
	def test_it_is_on_only_when_the_environment_says_1(self):
		for value, expected in ((None, False), ("", False), ("0", False), ("true", False), ("1", True)):
			env = {k: v for k, v in os.environ.items() if k != llm_stub.ENV_VAR}
			if value is not None:
				env[llm_stub.ENV_VAR] = value
			with patch.dict(os.environ, env, clear=True):
				self.assertIs(llm_stub.stub_enabled(), expected, value)

	def test_site_config_cannot_turn_it_on(self):
		env = {k: v for k, v in os.environ.items() if k != llm_stub.ENV_VAR}
		frappe = MagicMock(conf={llm_stub.ENV_VAR: "1", "sandbox_model_stub": 1})
		with patch.dict(os.environ, env, clear=True), patch.dict("sys.modules", {"frappe": frappe}):
			self.assertFalse(llm_stub.stub_enabled())

	def test_a_normal_site_gets_the_real_adapter_and_the_sandbox_gets_the_stub(self):
		env = {k: v for k, v in os.environ.items() if k != llm_stub.ENV_VAR}
		with patch.dict(os.environ, env, clear=True), patch(
			"processa.processa_engine.agent_runtime.llm_openai.OpenAIAdapter", create=True) as real:
			adapter = llm_factory.get_llm_adapter("openai", "m", "k", timeout_seconds=1)
			self.assertIs(adapter, real.return_value)
		with patch.dict(os.environ, {llm_stub.ENV_VAR: "1"}):
			self.assertIsInstance(llm_factory.get_llm_adapter("openai", "m", "k", timeout_seconds=1), llm_stub.StubAdapter)

	def test_the_stub_answers_with_the_fixed_reply(self):
		import asyncio

		result = asyncio.run(llm_stub.StubAdapter().step("system", []))
		self.assertEqual((result.content, result.tool_calls), (llm_stub.FIXED_REPLY, []))  # no tool call: the loop ends on this reply


class TestPrompt(unittest.TestCase):
	PROMPT = "5a. skip.\n6. Tag a test @ui when about what a person sees.\n7. run.\n"

	def test_step_5b_names_the_seeded_records_and_the_no_model_reason(self):
		after = prompt_patch.patched(self.PROMPT)
		for name in (baseline.PROCESS, baseline.MODEL, baseline.AGENT_NAME, baseline.AGENT_ID):
			self.assertIn(name, after)
		self.assertIn("test.skip(true, 'environment: no model in the sandbox')", after)
		self.assertIn("never create a Script Approval Request", after)
		self.assertEqual(after.replace(prompt_patch.STEP, ""), self.PROMPT)

	def test_it_does_nothing_twice_or_without_the_anchor(self):
		self.assertIsNone(prompt_patch.patched(prompt_patch.patched(self.PROMPT)))
		self.assertIsNone(prompt_patch.patched("no step six"))
		self.assertIsNone(prompt_patch.patched(None))


if __name__ == "__main__":
	unittest.main()
