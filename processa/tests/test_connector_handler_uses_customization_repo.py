from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import connector_handler_uses_customization_repo as patch_module

NEW_IMPORT = "from processa.api.customization_repo import allowed_repo_owners, repo_for_app"

PRODUCTION_TEXT = """def open_pull_request(app):
	from processa.api.production_review import _allowed_repo_owners, _repo_for_app

	repo = _repo_for_app(app)
	if repo.split("/")[0] not in _allowed_repo_owners():
		return None
	return repo
"""

STAGING_TEXT = """def open_pull_request(app):
	from processa.api.production_review import _allowed_repo_owners, repo_for_app

	repo = repo_for_app(app)
	if repo.split("/")[0] not in _allowed_repo_owners():
		return None
	return repo
"""

NEW_TEXT = f"""def open_pull_request(app):
	{NEW_IMPORT}

	repo = repo_for_app(app)
	if repo.split("/")[0] not in allowed_repo_owners():
		return None
	return repo
"""


class TestConnectorHandlerUsesCustomizationRepo(FrappeTestCase):
	def assert_repointed(self, text: str):
		self.assertIn(NEW_IMPORT, text)
		self.assertNotIn("_repo_for_app", text)
		self.assertNotIn("_allowed_repo_owners", text)
		self.assertNotIn("production_review", text)

	def test_production_text_is_repointed(self):
		self.assert_repointed(patch_module.repoint_handler_script(PRODUCTION_TEXT))

	def test_staging_text_is_repointed(self):
		self.assert_repointed(patch_module.repoint_handler_script(STAGING_TEXT))

	def test_production_and_staging_give_the_same_text(self):
		self.assertEqual(
			patch_module.repoint_handler_script(PRODUCTION_TEXT),
			patch_module.repoint_handler_script(STAGING_TEXT),
		)
		self.assertEqual(patch_module.repoint_handler_script(PRODUCTION_TEXT), NEW_TEXT)

	def test_text_already_using_the_new_names_is_unchanged(self):
		self.assertEqual(patch_module.repoint_handler_script(NEW_TEXT), NEW_TEXT)

	def test_execute_saves_the_repointed_text(self):
		with (
			mock.patch.object(frappe.db, "exists", return_value=True),
			mock.patch.object(frappe.db, "get_value", return_value=PRODUCTION_TEXT),
			mock.patch.object(frappe.db, "set_value") as set_value,
		):
			patch_module.execute()

		set_value.assert_called_once_with(
			"Server Script", patch_module.SCRIPT_NAME, "script", NEW_TEXT, update_modified=False
		)

	def test_execute_does_not_save_text_already_using_the_new_names(self):
		with (
			mock.patch.object(frappe.db, "exists", return_value=True),
			mock.patch.object(frappe.db, "get_value", return_value=NEW_TEXT),
			mock.patch.object(frappe.db, "set_value") as set_value,
		):
			patch_module.execute()

		set_value.assert_not_called()

	def test_execute_does_nothing_when_the_script_is_missing(self):
		with (
			mock.patch.object(frappe.db, "exists", return_value=None),
			mock.patch.object(frappe.db, "get_value") as get_value,
			mock.patch.object(frappe.db, "set_value") as set_value,
		):
			patch_module.execute()

		get_value.assert_not_called()
		set_value.assert_not_called()
