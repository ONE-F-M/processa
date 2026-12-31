# Copyright (c) 2026, one-fm and contributors
"""Map, email and connector templates call only approved functions."""

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.utils.templates import refused_calls, render_template


class TestApprovedTemplates(FrappeTestCase):
	def test_what_live_maps_use_still_renders(self):
		doc = frappe.get_doc("User", "Administrator")
		text = (
			"{{ frappe.db.get_value('User', doc.name, 'name') }}|{{ frappe.session.user }}|"
			"{{ doc.get('name') }}|{{ doc.name.lower() }}|{{ [doc.name] | join }}|"
			"{% for i in range(1) %}{{ loop.cycle('a') }}{% endfor %}|{{ frappe.utils.nowdate() }}"
		)
		self.assertEqual(
			render_template(text, {"doc": doc, "frappe": frappe}),
			f"Administrator|Administrator|Administrator|administrator|Administrator|a|{frappe.utils.nowdate()}",
		)

	def test_translation_and_record_links_render(self):
		text = "{{ _('Open') }} {{ frappe.utils.get_url_to_form('ToDo', 'x') }}"
		self.assertEqual(render_template(text), f"Open {frappe.utils.get_url_to_form('ToDo', 'x')}")

	def test_formatted_fields_and_display_utils_render(self):
		doc = frappe.get_doc("User", "Administrator")
		utils = frappe.utils
		text = (
			"{{ doc.get_formatted('creation') }}|{{ frappe.utils.get_url('/app') }}|"
			"{{ frappe.utils.format_date('2027-07-13') }}|{{ frappe.utils.formatdate('2027-07-13') }}|"
			"{{ frappe.utils.fmt_money(210) }}"
		)
		self.assertEqual(
			render_template(text, {"doc": doc}),
			f"{doc.get_formatted('creation')}|{utils.get_url('/app')}|{utils.format_date('2027-07-13')}|"
			f"{utils.formatdate('2027-07-13')}|{utils.fmt_money(210)}",
		)

	def test_everything_else_is_refused(self):
		doc = frappe.get_doc("User", "Administrator")
		for text in (
			"{{ frappe.get_doc('User', 'Administrator') }}",
			"{{ frappe.db.sql('select 1') }}",
			"{{ frappe.get_all('User') }}",
			"{{ frappe.db.set_value('User', 'Administrator', 'full_name', 'x') }}",
			"{{ frappe.utils.execute_in_shell('id') }}",
			"{{ doc.save() }}",
			"{{ doc.delete() }}",
			"{{ doc.get_password('api_secret') }}",
			"{% set f = doc.db_set %}{{ f('full_name', 'x') }}",
		):
			with self.subTest(text=text):
				self.assertRaises(Exception, render_template, text, {"doc": doc, "frappe": frappe})

	def test_a_preview_checks_read_permission(self):
		frappe.flags.template_preview = True
		self.addCleanup(frappe.flags.pop, "template_preview", None)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user("Guest")
		self.assertRaises(
			frappe.PermissionError,
			render_template,
			"{{ frappe.db.get_value('User', 'Administrator', 'name') }}",
		)

	def test_deploy_names_the_refused_call(self):
		self.assertEqual(refused_calls("{{ frappe.db.sql('x') }} {{ doc.save() }}"), ["frappe.db.sql", "doc.save"])
		self.assertEqual(refused_calls("{{ frappe.utils.now() }} {{ doc.get('a') }} {{ doc.a.lower() }}"), [])
		self.assertEqual(
			refused_calls(
				"{{ doc.get_formatted('a') }} {{ frappe.utils.get_url('/x') }} {{ frappe.utils.format_date(d) }}"
				" {{ frappe.utils.formatdate(d) }} {{ frappe.utils.fmt_money(1) }}"
			),
			[],
		)
		self.assertEqual(
			refused_calls("{{ frappe.get_all('User') }} {{ doc.db_set('a', 1) }}"),
			["frappe.get_all", "doc.db_set"],
		)
