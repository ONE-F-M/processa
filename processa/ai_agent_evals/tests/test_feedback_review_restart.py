"""A feedback record that turns Negative after its first save gets one review, and never a second."""

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime

from processa.ai_agent_evals import feedback_review
from processa.ai_agent_evals.tests.test_response_feedback import FeedbackFixture
from processa.api import feedback

MODEL = "Feedback Review Test Map"
JOB = "processa.ai_agent_evals.feedback_review.start_review"
MODELS = "processa.ai_agent_evals.feedback_review._find_matching_models"
START = "processa.ai_agent_evals.feedback_review._maybe_start_instance"


class TestFeedbackReviewRestart(FeedbackFixture):
	def setUp(self):
		super().setUp()
		patcher = patch("frappe.enqueue")
		self.enqueue = patcher.start()
		self.addCleanup(patcher.stop)

	def _rate(self, rating, comment="The answer ignored my request."):
		feedback.rate_response(self.reply.name, rating, comment=comment)
		return frappe.get_doc("AI Response Feedback", {"message": self.reply.name})

	def _queued(self):
		return [call for call in self.enqueue.call_args_list if call.args and call.args[0] == JOB]

	def _instance(self, doc, status, created):
		row = frappe.get_doc(
			{
				"doctype": "BPMN Process Instance",
				"process_model": MODEL,
				"status": status,
				"context_doctype": "AI Response Feedback",
				"context_docname": doc.name,
			}
		)
		row.flags.ignore_links = True
		row.insert(ignore_permissions=True)
		frappe.db.set_value("BPMN Process Instance", row.name, "creation", created, update_modified=False)
		self.addCleanup(frappe.db.delete, "BPMN Process Instance", {"name": row.name})

	def _version(self, doc, old, new):
		row = frappe.get_doc(
			{
				"doctype": "Version",
				"ref_doctype": "AI Response Feedback",
				"docname": doc.name,
				"data": frappe.as_json({"changed": [["rating", old, new]]}),
			}
		)
		row.insert(ignore_permissions=True)
		self.addCleanup(frappe.db.delete, "Version", {"name": row.name})

	def _run_job(self, doc):
		with patch(MODELS, return_value=[MODEL]), patch(START) as start:
			feedback_review.start_review(doc.name, "Administrator")
		return start

	def test_positive_changed_to_negative_starts_one_review(self):
		doc = self._rate("Positive")
		self._instance(doc, "Completed", add_to_date(now_datetime(), minutes=-5))
		self.assertFalse(self._queued())

		with patch(MODELS, return_value=[MODEL]):
			self._rate("Negative")
		self._version(doc, "Positive", "Negative")
		self.assertEqual(len(self._queued()), 1)
		self.assertEqual(self._queued()[0].kwargs["feedback"], doc.name)

		start = self._run_job(doc)
		start.assert_called_once()
		self.assertEqual(start.call_args.args[1], MODEL)

	def test_a_review_running_or_finished_blocks_a_second(self):
		for status in ("Queued", "Active", "Completed"):
			with self.subTest(status=status):
				self.enqueue.reset_mock()
				doc = self._rate("Positive")
				self._instance(doc, "Completed", add_to_date(now_datetime(), minutes=-5))
				with patch(MODELS, return_value=[MODEL]):
					self._rate("Negative")
					self._version(doc, "Positive", "Negative")
					self._instance(doc, status, add_to_date(now_datetime(), minutes=5))
					self.enqueue.reset_mock()
					self._rate("Negative", comment="Still wrong, more detail.")
				self.assertFalse(self._queued())
				self.assertFalse(self._run_job(doc).called)
				frappe.delete_doc("AI Response Feedback", doc.name, force=True, ignore_permissions=True)

	def test_a_record_created_negative_is_left_to_the_map_trigger(self):
		with patch(MODELS, return_value=[MODEL]):
			self._rate("Negative")
		self.assertFalse(self._queued())

	def test_a_negative_record_reviewed_at_creation_is_not_reviewed_again_on_save(self):
		doc = self._rate("Negative")
		self._instance(doc, "Completed", add_to_date(now_datetime(), minutes=5))
		with patch(MODELS, return_value=[MODEL]):
			self._rate("Negative", comment="Added detail after the review.")
		self.assertFalse(self._queued())
		self.assertFalse(self._run_job(doc).called)

	def test_rating_back_to_positive_before_the_review_is_due_starts_nothing(self):
		doc = self._rate("Positive")
		with patch(MODELS, return_value=[MODEL]):
			self._rate("Negative")
		self.assertEqual(len(self._queued()), 1)

		self._rate("Positive")
		self.assertFalse(self._run_job(doc).called)

	def test_the_review_reads_the_comment_as_it_is_when_it_runs(self):
		doc = self._rate("Positive")
		with patch(MODELS, return_value=[MODEL]):
			self._rate("Negative", comment="first comment")
		frappe.db.set_value("AI Response Feedback", doc.name, "comment", "latest comment")

		start = self._run_job(doc)
		self.assertEqual(start.call_args.args[0].comment, "latest comment")
