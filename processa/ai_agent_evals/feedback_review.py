# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""Start the feedback review map when a record turns Negative after its first save."""

import frappe

from processa.processa_engine.triggers import _find_matching_models, _maybe_start_instance
from processa.utils.session import as_user

DOCTYPE = "AI Response Feedback"
NEGATIVE = "Negative"
REVIEW_STATES = ["Queued", "Active", "Completed"]


def queue_review_if_negative(doc) -> None:
	"""Queue a review for a saved Negative record; a new record is started by the map's own trigger.

	A rating change is always queued; the job checks again once the save is committed."""
	if doc.flags.in_insert or doc.rating != NEGATIVE:
		return
	if not doc.has_value_changed("rating") and _has_review(doc):
		return
	frappe.enqueue(
		"processa.ai_agent_evals.feedback_review.start_review",
		enqueue_after_commit=True,
		job_id=f"feedback-review-{doc.name}",
		deduplicate=True,
		feedback=doc.name,
		run_as_user=frappe.session.user,
	)


def start_review(feedback: str, run_as_user: str) -> None:
	"""Start the review map if the record is still Negative and has none, reading the record as it is now."""
	with as_user(run_as_user):
		doc = frappe.get_doc(DOCTYPE, feedback, for_update=True)
		if doc.rating != NEGATIVE or _has_review(doc):
			return
		for model_name in _find_matching_models(DOCTYPE, "After Insert"):
			_maybe_start_instance(doc, model_name)


def _has_review(doc) -> bool:
	"""True when a running or finished instance started while the record was rated Negative."""
	started = frappe.get_all(
		"BPMN Process Instance",
		filters={
			"process_model": ["in", _find_matching_models(DOCTYPE, "After Insert")],
			"context_doctype": DOCTYPE,
			"context_docname": doc.name,
			"status": ["in", REVIEW_STATES],
		},
		pluck="creation",
	)
	return any(_rating_at(doc, when) == NEGATIVE for when in started)


def _rating_at(doc, when) -> str:
	"""The rating the record held at a point in time, read back from its version history."""
	versions = frappe.get_all(
		"Version",
		filters={"ref_doctype": DOCTYPE, "docname": doc.name, "creation": [">", when]},
		pluck="data",
		order_by="creation asc",
	)
	for data in versions:
		for field, old, *_ in frappe.parse_json(data).get("changed") or []:
			if field == "rating":
				return old
	return doc.rating
