# Copyright (c) 2026, one-fm and contributors
"""Error Logs hide request credentials, both when saved and when the patch cleans stored rows."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.ai_agent_security.screening.error_log import hide_credentials
from processa.patches.v1_0 import error_logs_hide_request_credentials

URL = "https://production.example.com/api/resource/Work Item"
API_TOKEN = "fakekey1234567:fakesecret12345"
BEARER = "fakeBearerToken0123456789abcdef"
BASIC = "ZmFrZXVzZXI6ZmFrZXBhc3M="
GITHUB_TOKEN = "ghs_" + "x" * 36


def fail_request(headers):
	try:
		raise ValueError("403 Client Error: Forbidden for url: " + URL)
	except ValueError:
		return frappe.log_error("Request failed")


def stored_error(error_log):
	return frappe.db.get_value("Error Log", error_log.name, "error")


class TestErrorLogCredentials(FrappeTestCase):
	def test_failed_request_hides_the_token_header_and_keeps_the_rest(self):
		error = stored_error(fail_request({"Authorization": "token " + API_TOKEN}))
		self.assertNotIn(API_TOKEN, error)
		self.assertIn("token ********", error)
		self.assertIn(URL, error)
		self.assertIn("403 Client Error", error)

	def test_failed_request_hides_a_bearer_header_given_as_a_pair(self):
		error = stored_error(fail_request([("User-Agent", "Mobile"), ("Authorization", "Bearer " + BEARER)]))
		self.assertNotIn(BEARER, error)
		self.assertIn("Bearer ********", error)
		self.assertIn("Mobile", error)

	def test_failed_request_hides_a_basic_header(self):
		error = stored_error(fail_request({"Authorization": "Basic " + BASIC}))
		self.assertNotIn(BASIC, error)

	def test_error_log_hides_a_github_token(self):
		error_log = frappe.log_error(
			"Push failed", "remote: https://x-access-token:" + GITHUB_TOKEN + "@github.com/x/y.git"
		)
		self.assertNotIn(GITHUB_TOKEN, stored_error(error_log))

	def test_text_without_credentials_is_unchanged(self):
		text = (
			'headers = {"Authorization": f"Bearer {token}"}\nurl = "'
			+ URL
			+ '"\ntoken = frappe.generate_hash()'
		)
		self.assertEqual(hide_credentials(text), text)

	def test_patch_hides_credentials_in_stored_error_logs(self):
		error_log = frappe.log_error("Request failed", "clean")
		frappe.db.set_value(
			"Error Log",
			error_log.name,
			"error",
			"{'Authorization': 'Bearer " + BEARER + "'}",
			update_modified=False,
		)
		modified = frappe.db.get_value("Error Log", error_log.name, "modified")
		error_logs_hide_request_credentials.execute()
		self.assertEqual(stored_error(error_log), "{'Authorization': 'Bearer ********'}")
		self.assertEqual(frappe.db.get_value("Error Log", error_log.name, "modified"), modified)
