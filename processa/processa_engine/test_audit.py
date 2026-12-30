# Copyright (c) 2026, one-fm and contributors
from unittest.mock import MagicMock, patch

from frappe.tests.utils import FrappeTestCase

from processa.processa_engine import audit


class TestApplyDocstatusDirectly(FrappeTestCase):
	def apply(self, docstatus, hint):
		doc = MagicMock(docstatus=docstatus)
		with patch.object(audit, "_audit_and_notify"):
			audit._apply_docstatus_directly(doc, "", hint)
		return doc

	def test_submit_hint_saves_an_already_submitted_document(self):
		doc = self.apply(1, "1")
		doc.save.assert_called_once_with(ignore_permissions=True)
		doc.submit.assert_not_called()

	def test_submit_hint_submits_a_draft(self):
		doc = self.apply(0, "1")
		doc.submit.assert_called_once_with()
		doc.save.assert_not_called()

	def test_cancelled_document_is_left_alone(self):
		doc = self.apply(2, "1")
		doc.save.assert_not_called()
		doc.submit.assert_not_called()
