"""A map fetched from the BA site: each agent gets the model the same agent has on this site, so the model proxy can check it here."""

import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from processa.agents_sandbox.sandbox import ba_site


class FakeFrappe:
	"""get_all answers the agents this site has: rows is a list of (agent_id, ai_model); what was asked is kept."""

	def __init__(self, rows):
		self.rows, self.asked = rows, []

	def get_all(self, doctype, filters=None, fields=None, **_kw):
		self.asked.append((doctype, filters, fields))
		wanted = filters["agent_id"][1]
		return [SimpleNamespace(agent_id=a, ai_model=m) for a, m in self.rows if a in wanted]


def config(*agents):
	return {"agent_configurations": [{"name": f"BA {a}", "agent_id": a, "ai_model": f"BA model of {a}"} for a in agents], "ai_skills": []}


def run(rows, cfg):
	fake = FakeFrappe(rows)
	with patch.object(ba_site, "frappe", fake):
		return ba_site.use_staging_models(cfg), fake


class TestUseStagingModels(unittest.TestCase):
	def test_an_agent_takes_the_model_its_twin_has_here(self):
		out, fake = run([("agent_a", "Staging Model A"), ("agent_b", "Staging Model B")], config("agent_a", "agent_b"))
		self.assertEqual([r["ai_model"] for r in out["agent_configurations"]], ["Staging Model A", "Staging Model B"])
		self.assertEqual(fake.asked, [("AI Agent Configuration", {"agent_id": ["in", ["agent_a", "agent_b"]]}, ["agent_id", "ai_model"])])  # one read

	def test_only_the_model_changes(self):
		cfg = config("agent_a")
		before = copy.deepcopy(cfg)
		out, _ = run([("agent_a", "Staging Model A")], cfg)
		out["agent_configurations"][0]["ai_model"] = before["agent_configurations"][0]["ai_model"]
		self.assertEqual(out, before)

	def test_an_agent_this_site_lacks_keeps_the_ba_model(self):
		out, _ = run([("agent_a", "Staging Model A")], config("agent_a", "agent_b"))
		self.assertEqual([r["ai_model"] for r in out["agent_configurations"]], ["Staging Model A", "BA model of agent_b"])

	def test_an_agent_without_a_model_here_keeps_the_ba_model(self):
		for none in (None, ""):
			out, _ = run([("agent_a", none)], config("agent_a"))
			self.assertEqual(out["agent_configurations"][0]["ai_model"], "BA model of agent_a")

	def test_an_agent_id_used_twice_here_is_not_guessed(self):
		out, _ = run([("agent_a", "Staging Model A"), ("agent_a", "Staging Model A2")], config("agent_a"))
		self.assertEqual(out["agent_configurations"][0]["ai_model"], "BA model of agent_a")

	def test_a_record_with_no_agent_id_is_left_alone_and_without_records_nothing_is_read(self):
		cfg = {"agent_configurations": [{"name": "X", "ai_model": "BA model"}]}
		out, fake = run([("agent_a", "Staging Model A")], cfg)
		self.assertEqual(out["agent_configurations"][0]["ai_model"], "BA model")
		self.assertEqual(fake.asked, [])
		out, fake = run([], {"server_scripts": []})
		self.assertEqual((out, fake.asked), ({"server_scripts": []}, []))

	def test_fetch_returns_the_config_with_the_models_replaced(self):
		answers = {"find_map": {"model": {"name": "M"}}, "read_map": {"title": "T", "process_id": "p", "xml": "<x/>"},
			"export_config": {"config": config("agent_a")}}
		with patch.object(ba_site, "_call", lambda op, params: answers[op]), patch.object(ba_site, "frappe", FakeFrappe([("agent_a", "Staging Model A")])):
			found = ba_site.fetch("p")
		self.assertEqual(found["config"]["agent_configurations"][0]["ai_model"], "Staging Model A")
