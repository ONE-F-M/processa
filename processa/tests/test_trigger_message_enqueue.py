from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.processa_engine.instances import starting


class TestTriggerMessageEnqueue(FrappeTestCase):
	def test_the_start_waits_for_the_callers_save_to_commit(self):
		with (
			patch.object(starting, "_models_listening_for", return_value=["Some Map"]),
			patch.object(starting.frappe, "enqueue") as enqueue,
		):
			starting.trigger_process_by_message("Some_Message", "{}", "Bank Account", "ACC-1")
		self.assertTrue(enqueue.call_args.kwargs["enqueue_after_commit"])
		self.assertEqual(enqueue.call_args.kwargs["context_docname"], "ACC-1")
