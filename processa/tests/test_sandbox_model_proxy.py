"""The live model proxy for the sandbox: Processa's limits and its call, and the sandbox-side adapter. Plain unittest: no site."""

import asyncio
import hashlib
import hmac
import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from processa.agents_sandbox.sandbox import model_proxy
from processa.processa_engine.agent_runtime import llm_stub
from processa.processa_engine.agent_runtime.llm_types import StepResult, StepToolCall, ToolSpec

SESSION = SimpleNamespace(name="sess-1")
BODY = {"system": "be brief", "transcript": [{"role": "user", "content": "hi"}], "tools": [{"name": "t", "description": "d"}], "max_tokens": 9999}


class FakeFrappe:
	def __init__(self, conf=None):
		self.conf = {"sandbox_model_proxy_model": "Staging Model", **(conf or {})}
		self.store = {}
		self.cache = MagicMock()
		self.cache.get_value.side_effect = lambda key: self.store.get(key)
		self.cache.set_value.side_effect = lambda key, value, expires_in_sec=None: self.store.__setitem__(key, value)
		self.utils = SimpleNamespace(today=lambda: "2026-12-07")
		self.logger = MagicMock()
		self.db = MagicMock()
		self.db.get_value.return_value = 1  # a named model is marked Allow In Sandbox


def fake_adapter(result):
	adapter = MagicMock()

	async def step(system, transcript, tools=None, max_tokens=0):
		adapter.seen = (system, transcript, tools, max_tokens)
		return result

	adapter.step = step
	return adapter


class TestProxyServer(unittest.TestCase):
	def run_check(self, body=BODY, conf=None, fake=None):
		fake = fake or FakeFrappe(conf)
		with patch.object(model_proxy, "frappe", fake):
			return model_proxy.check(SESSION, body), fake

	def test_nothing_is_made_without_a_configured_model(self):
		with patch.object(model_proxy, "frappe", FakeFrappe({"sandbox_model_proxy_model": ""})):
			with self.assertRaisesRegex(model_proxy.ProxyRefused, "No live model"):
				model_proxy.check(SESSION, BODY)

	def test_the_model_the_agent_names_is_used_when_it_is_allowed_and_else_the_configured_one(self):
		request, fake = self.run_check({**BODY, "model": " BA Agent - claude-haiku-5-5 "})
		self.assertEqual(request["model"], "BA Agent - claude-haiku-5-5")
		fake.db.get_value.assert_called_once_with("AI Model", "BA Agent - claude-haiku-5-5", "allow_in_sandbox")
		self.assertEqual(self.run_check({**BODY, "model": ""})[0]["model"], "Staging Model")

	def test_a_named_model_that_is_not_allowed_in_the_sandbox_is_refused_and_counts_nothing(self):
		fake = FakeFrappe()
		fake.db.get_value.return_value = 0
		with self.assertRaisesRegex(model_proxy.ProxyRefused, "not allowed"):
			self.run_check({**BODY, "model": "Bug Agent - claude-opus-5-5"}, fake=fake)
		self.assertEqual(fake.store, {})

	def test_a_named_model_needs_no_configured_one(self):
		request, _f = self.run_check({**BODY, "model": "M"}, conf={"sandbox_model_proxy_model": ""})
		self.assertEqual(request["model"], "M")

	def test_a_bad_or_oversized_request_is_refused(self):
		for bad in ({}, {**BODY, "transcript": []}, {**BODY, "tools": [{"description": "no name"}]},
				{**BODY, "tools": [{"name": "x"}] * 31}, {**BODY, "system": "x" * 250_000}):
			with self.assertRaises(model_proxy.ProxyRefused, msg=str(bad)[:40]):
				self.run_check(bad)

	def test_max_tokens_is_capped_and_the_session_has_a_call_limit(self):
		request, fake = self.run_check()
		self.assertEqual(request["max_tokens"], 2048)
		self.assertEqual(request["model"], "Staging Model")
		with patch.object(model_proxy, "frappe", fake):
			for _ in range(29):
				model_proxy.check(SESSION, BODY)
			with self.assertRaisesRegex(model_proxy.ProxyRefused, "calls in this session"):
				model_proxy.check(SESSION, BODY)

	def test_the_day_budget_stops_a_call_once_used_up(self):
		fake = FakeFrappe({"sandbox_model_proxy_tokens_per_day": 100})
		fake.store["sandbox_model_proxy:day:2026-12-07"] = 100
		with self.assertRaisesRegex(model_proxy.ProxyRefused, "tokens today"):
			self.run_check(fake=fake)

	def test_step_returns_the_result_describes_tools_without_running_them_and_counts_tokens(self):
		result = StepResult(content="ok", tool_calls=[StepToolCall(id="1", name="t", arguments={"a": 1})], prompt_tokens=10, completion_tokens=5)
		adapter = fake_adapter(result)
		fake = FakeFrappe()
		with patch.object(model_proxy, "frappe", fake), patch.object(model_proxy, "_adapter", return_value=adapter):
			answer = model_proxy.step(SESSION, BODY)
		self.assertEqual(answer["content"], "ok")
		self.assertEqual(answer["tool_calls"][0]["name"], "t")
		self.assertEqual(fake.store["sandbox_model_proxy:day:2026-12-07"], 15)
		tools = adapter.seen[2]
		self.assertTrue(isinstance(tools[0], ToolSpec) and tools[0].human)
		self.assertEqual(adapter.seen[3], 2048)

	def test_a_missing_or_disabled_model_or_key_is_refused(self):
		fake = FakeFrappe()
		fake.db.get_value.return_value = SimpleNamespace(provider="Anthropic", enable_model=0)
		with patch.object(model_proxy, "frappe", fake), self.assertRaisesRegex(model_proxy.ProxyRefused, "switched off"):
			model_proxy._adapter("Staging Model")

	def adapter_for(self, row):
		fake = FakeFrappe()
		fake.db.get_value.return_value = row
		with (
			patch.object(model_proxy, "frappe", fake),
			patch("processa.processa_engine.agent_runtime.llm_factory.adapter_for_provider", return_value="anthropic"),
			patch("processa.processa_engine.agent_runtime.llm_factory.model_api_key", return_value="k"),
			patch("processa.processa_engine.agent_runtime.llm_factory.get_llm_adapter") as get_adapter,
		):
			model_proxy._adapter("Dev Agent - claude-opus-5-5")
		return get_adapter.call_args

	def test_the_provider_is_asked_for_the_models_api_name_not_the_records_name(self):
		call = self.adapter_for(SimpleNamespace(provider="Anthropic", enable_model=1, model_api_name="claude-opus-5-5"))
		self.assertEqual(call.args, ("anthropic", "claude-opus-5-5", "k"))

	def test_a_model_without_an_api_name_is_asked_for_by_its_record_name(self):
		call = self.adapter_for(SimpleNamespace(provider="Anthropic", enable_model=1, model_api_name=None))
		self.assertEqual(call.args, ("anthropic", "Dev Agent - claude-opus-5-5", "k"))


class TestProxyAdapter(unittest.TestCase):
	SETTINGS = {"url": "https://p.example/api/method/x", "session": "sess-1", "key": "k"}

	def run_step(self, post=None, tools=None):
		adapter = llm_stub.ProxyAdapter(self.SETTINGS)
		with patch("requests.post", post or MagicMock()) as sent:
			return asyncio.run(adapter.step("sys", [{"role": "user", "content": "hi"}], tools=tools)), sent

	def reply(self, message):
		return MagicMock(return_value=SimpleNamespace(json=lambda: {"message": message}))

	def test_a_call_is_signed_with_the_session_key_and_the_answer_becomes_a_step_result(self):
		message = {"accepted": True, "step": {"content": "real", "tool_calls": [{"id": "1", "name": "t", "arguments": {"a": 1}}], "prompt_tokens": 3}}
		tool = ToolSpec(fn=lambda: None, name="t", description="d", human=True)
		result, sent = self.run_step(self.reply(message), tools=[tool])
		self.assertEqual((result.content, result.tool_calls[0].name, result.prompt_tokens), ("real", "t", 3))
		raw = sent.call_args.kwargs["data"]
		self.assertEqual(sent.call_args.kwargs["headers"]["X-Signature"], hmac.new(b"k", raw, hashlib.sha256).hexdigest())
		body = json.loads(raw)
		self.assertEqual((body["session"], body["tools"][0]["name"]), ("sess-1", "t"))

	def test_a_refusal_or_an_unreachable_processa_answers_like_the_stub_with_the_reason(self):
		refused, _s = self.run_step(self.reply({"accepted": False, "error": "limit used up"}))
		self.assertIn("limit used up", refused.content)
		self.assertTrue(refused.content.startswith(llm_stub.FIXED_REPLY))
		down, _s = self.run_step(MagicMock(side_effect=ConnectionError()))
		self.assertIn("not reached", down.content)

	def test_the_agents_model_is_sent_with_the_call_and_the_sandbox_stub_model_is_not(self):
		from processa.agents_sandbox import baseline

		message = {"accepted": True, "step": {"content": "real"}}
		adapter = llm_stub.ProxyAdapter(self.SETTINGS, "BA Agent - claude-haiku-5-5")
		with patch("requests.post", self.reply(message)) as sent:
			asyncio.run(adapter.step("sys", [{"role": "user", "content": "hi"}]))
		self.assertEqual(json.loads(sent.call_args.kwargs["data"])["model"], "BA Agent - claude-haiku-5-5")
		with patch.object(llm_stub, "proxy_settings", return_value=self.SETTINGS):
			self.assertEqual(llm_stub.stub_adapter("Some Model").model, "Some Model")
			self.assertEqual(llm_stub.stub_adapter(baseline.MODEL).model, "")
			self.assertEqual(llm_stub.stub_adapter().model, "")

	def test_the_proxy_is_used_only_when_the_image_names_a_complete_settings_file(self):
		with patch.dict("os.environ", {}, clear=True):
			self.assertIsInstance(llm_stub.stub_adapter(), llm_stub.StubAdapter)
			self.assertNotIsInstance(llm_stub.stub_adapter(), llm_stub.ProxyAdapter)
		for content, expected in ((json.dumps(TestProxyAdapter.SETTINGS), llm_stub.ProxyAdapter), (json.dumps({"url": "u"}), llm_stub.StubAdapter),
				("not json", llm_stub.StubAdapter)):
			with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
				fh.write(content)
				fh.flush()
				with patch.dict("os.environ", {llm_stub.PROXY_FILE_VAR: fh.name}):
					self.assertIs(type(llm_stub.stub_adapter()), expected)
		with patch.dict("os.environ", {llm_stub.PROXY_FILE_VAR: "/nonexistent/file.json"}):
			self.assertIs(type(llm_stub.stub_adapter()), llm_stub.StubAdapter)


class TestModelModeTool(unittest.TestCase):
	def test_the_operation_matches_the_fast_action_and_the_script_compiles(self):
		from processa.agents_sandbox.sandbox import fast_actions
		from processa.patches.v1_0 import add_testing_agent_model_mode_tool as patch_

		self.assertIn("model_mode", fast_actions.SPEC_TOOL_ACTIONS)
		self.assertEqual(fast_actions.FAST_ACTION_ARGS["model_mode"], ("mode",))
		self.assertEqual(patch_.OPERATION["value"], "model_mode")
		names = [f["name"] for f in patch_.OPERATION["fields"]]
		self.assertIn("run_id", names)
		self.assertEqual(names[-1], "mode")
		self.assertNotIn("kwargs", names)
		compile(patch_.SCRIPT, "model_mode", "exec")

	def test_the_prompt_step_goes_in_once_before_step_6_and_a_prompt_without_that_line_is_left_alone(self):
		from processa.patches.v1_0 import add_testing_agent_model_mode_tool as patch_

		new = patch_.patched("5. x\n6. Tag a test @ui y")
		self.assertTrue(new.index("5d.") < new.index("6. Tag"))
		self.assertIsNone(patch_.patched(new))
		self.assertIsNone(patch_.patched("5. x\n7. other"))


class TestModelModeOnTheMap(unittest.TestCase):
	MAP = (
		'<definitions><adHocSubProcess id="sandbox_tools" name="Tools"></adHocSubProcess><bpmndi:BPMNPlane>'
		'<bpmndi:BPMNShape id="d" bpmnElement="sandbox_tools" isExpanded="true"><ns4:Bounds x="380" y="420" width="970" height="490"/></bpmndi:BPMNShape>'
		"</bpmndi:BPMNPlane></definitions>"
	)

	def test_the_tool_is_added_once_with_a_live_or_stub_choice(self):
		from processa.patches.v1_0 import add_testing_agent_model_mode_tool as patch

		new = patch.map_xml(self.MAP)
		self.assertIn('<scriptTask id="model_mode"', new)
		self.assertIn("&quot;live&quot;, &quot;stub&quot;", new)
		self.assertIn("<script>Sandbox Tool: Model Mode</script>", new)
		self.assertIsNone(patch.map_xml(new))
		self.assertIsNone(patch.map_xml(self.MAP.replace("sandbox_tools", "other")))

# Run by the Testing Agent acceptance suite.
